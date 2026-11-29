from __future__ import annotations

from sqlalchemy import select

from app.models import UserSettings
from app.models.enums import AgentName
from app.providers.model_manager import ModelManager, translate_provider_error
from app.providers.openrouter import ModelInfo
from tests.conftest import VALID_OR_KEY, auth


async def test_key_lifecycle_is_encrypted_and_never_returned(client, container):
    resp = await client.put("/api/v1/settings/openrouter-key", json={"api_key": VALID_OR_KEY}, headers=auth())
    assert resp.status_code == 200
    body = resp.json()
    assert body["openrouter_key"]["configured"] is True
    assert body["openrouter_key"]["hint"] == "…7890"
    assert VALID_OR_KEY not in resp.text
    async with container.db.session() as s:
        row = (await s.scalars(select(UserSettings))).one()
        assert row.encrypted_openrouter_key and VALID_OR_KEY not in row.encrypted_openrouter_key
        assert container.secret_box.decrypt(row.encrypted_openrouter_key) == VALID_OR_KEY
    settings = await client.get("/api/v1/settings", headers=auth())
    assert VALID_OR_KEY not in settings.text

    test = await client.post("/api/v1/settings/openrouter-key/test", headers=auth())
    assert test.json()["valid"] is True and test.json()["limit_remaining"] == 8.5

    deleted = await client.delete("/api/v1/settings/openrouter-key", headers=auth())
    assert deleted.json()["openrouter_key"]["configured"] is False
    missing = await client.post("/api/v1/settings/openrouter-key/test", headers=auth())
    assert missing.status_code == 409 and missing.json()["error"]["code"] == "openrouter_key_missing"


async def test_invalid_key_rejected(client):
    resp = await client.put("/api/v1/settings/openrouter-key", json={"api_key": "sk-or-v1-wrongwrongwrong"},
                            headers=auth())
    assert resp.status_code == 400 and resp.json()["error"]["code"] == "invalid_openrouter_key"
    adhoc = await client.post("/api/v1/settings/openrouter-key/test", json={"api_key": "sk-or-v1-wrongwrong"},
                              headers=auth())
    assert adhoc.json()["valid"] is False


async def test_settings_patch_and_model_validation(client):
    resp = await client.patch("/api/v1/settings", json={"default_model": "anthropic/claude-sonnet-4.5",
                                                        "temperature": 0.3, "preferences": {"theme": "dark"}},
                              headers=auth())
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["default_model"] == "anthropic/claude-sonnet-4.5" and body["default_model_is_user_set"]
    assert body["temperature"] == 0.3 and body["preferences"] == {"theme": "dark"}
    bad = await client.patch("/api/v1/settings", json={"default_model": "nope/not-a-model"}, headers=auth())
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "model_not_found"
    image = await client.patch("/api/v1/settings", json={"default_model": "image/gen-only"}, headers=auth())
    assert image.json()["error"]["code"] == "model_incompatible"
    reset = await client.patch("/api/v1/settings", json={"default_model": ""}, headers=auth())
    assert reset.json()["default_model_is_user_set"] is False


async def test_agent_overrides_inherit_default(client):
    await client.patch("/api/v1/settings", json={"default_model": "openai/gpt-4o-mini"}, headers=auth())
    resp = await client.put("/api/v1/settings/agents", json={"agents": {
        "root_cause_investigator": {"model": "anthropic/claude-sonnet-4.5", "temperature": 0.0},
        "report_builder": {"model": "meta/tiny-free"},
    }}, headers=auth())
    assert resp.status_code == 200, resp.text
    agents = {a["agent"]: a for a in resp.json()["agents"]}
    assert agents["root_cause_investigator"]["effective_model"] == "anthropic/claude-sonnet-4.5"
    assert agents["root_cause_investigator"]["effective_temperature"] == 0.0
    assert agents["incident_analyzer"]["effective_model"] == "openai/gpt-4o-mini"
    assert agents["incident_analyzer"]["inherits_default"] is True
    assert agents["root_cause_investigator"]["recommended_tier"] == "strong"
    assert agents["research_planner"]["recommended_tier"] == "light"
    warnings = resp.json()["warnings"]
    assert "report_builder" in warnings  # no structured outputs + small context
    bad = await client.put("/api/v1/settings/agents", json={"agents": {"evaluation_agent": {"model": "x/y"}}},
                           headers=auth())
    assert bad.status_code == 422
    unknown_agent = await client.put("/api/v1/settings/agents", json={"agents": {"hacker": {}}}, headers=auth())
    assert unknown_agent.status_code == 422


async def test_model_catalog(client):
    resp = await client.get("/api/v1/models", headers=auth())
    ids = [m["id"] for m in resp.json()["items"]]
    assert "openai/gpt-4o-mini" in ids and "image/gen-only" not in ids
    gpt = next(m for m in resp.json()["items"] if m["id"] == "openai/gpt-4o-mini")
    assert gpt["supports_structured_outputs"] and gpt["context_length"] == 128000
    structured = await client.get("/api/v1/models", params={"structured_output": True}, headers=auth())
    assert "meta/tiny-free" not in [m["id"] for m in structured.json()["items"]]
    free = await client.get("/api/v1/models", params={"free": True}, headers=auth())
    assert [m["id"] for m in free.json()["items"]] == ["meta/tiny-free"]


def test_model_manager_resolution_and_methods(settings):
    mm = ModelManager(settings, client=None)  # type: ignore[arg-type]
    cfg = {"defaults": {"temperature": 0.5}, "agents": {"evaluation_agent": {"model": "x/strong", "max_output_tokens": 999}}}
    analyzer = mm.resolve(AgentName.incident_analyzer, "x/default", cfg)
    assert analyzer.model == "x/default" and analyzer.temperature == 0.5 and analyzer.source == "default"
    evaluator = mm.resolve(AgentName.evaluation_agent, "x/default", cfg)
    assert evaluator.model == "x/strong" and evaluator.max_output_tokens == 999 and evaluator.source == "override"
    assert mm.resolve(AgentName.report_builder, None, None).model == settings.effective_default_model
    assert ModelManager.method_for(ModelInfo(id="a", name="a", supported_parameters=["structured_outputs"])) == "json_schema"
    assert ModelManager.method_for(ModelInfo(id="a", name="a", supported_parameters=["tools"])) == "function_calling"
    assert ModelManager.method_for(ModelInfo(id="a", name="a", supported_parameters=["response_format"])) == "json_mode"
    assert ModelManager.method_for(ModelInfo(id="a", name="a")) is None


def test_provider_error_translation_is_safe():
    import httpx
    import openai

    req = httpx.Request("POST", "https://openrouter.ai/api/v1/chat/completions")

    def status_error(cls, code):
        return cls("boom sk-or-v1-secret", response=httpx.Response(code, request=req), body=None)

    assert translate_provider_error(status_error(openai.RateLimitError, 429)).code == "provider_rate_limited"
    assert translate_provider_error(status_error(openai.AuthenticationError, 401)).code == "provider_auth_failed"
    quota = translate_provider_error(status_error(openai.APIStatusError, 402))
    assert quota.code == "provider_insufficient_credits" and "sk-or" not in quota.message
    assert translate_provider_error(openai.APITimeoutError(request=req)).code == "provider_timeout"


TAVILY_KEY = "tvly-dev-abcdefghijklmnop1234"


async def test_tavily_key_is_per_user_encrypted_and_never_returned(client, container):
    resp = await client.put("/api/v1/settings/tavily-key", json={"api_key": TAVILY_KEY}, headers=auth("user-a"))
    assert resp.status_code == 200
    assert resp.json()["tavily_key"] == {"configured": True, "hint": "…1234", "validated_at": resp.json()["tavily_key"]["validated_at"]}
    assert TAVILY_KEY not in resp.text
    async with container.db.session() as s:
        rows = (await s.scalars(select(UserSettings))).all()
        assert len(rows) == 1 and TAVILY_KEY not in rows[0].encrypted_tavily_key
        assert container.secret_box.decrypt(rows[0].encrypted_tavily_key) == TAVILY_KEY
    # Another user does not inherit it.
    other = await client.get("/api/v1/settings", headers=auth("user-b"))
    assert other.json()["tavily_key"]["configured"] is False
    assert (await client.post("/api/v1/settings/tavily-key/test", headers=auth("user-a"))).json()["valid"] is True
    deleted = await client.delete("/api/v1/settings/tavily-key", headers=auth("user-a"))
    assert deleted.json()["tavily_key"]["configured"] is False
    missing = await client.post("/api/v1/settings/tavily-key/test", headers=auth("user-a"))
    assert missing.status_code == 409 and missing.json()["error"]["code"] == "tavily_key_missing"


def test_web_research_needs_the_users_own_key():
    from types import SimpleNamespace

    import httpx

    from app.config import Settings
    from app.container import Container
    from app.tools.tavily import TavilyClient

    c = SimpleNamespace(settings=Settings(_env_file=None), tavily_http=httpx.AsyncClient(), _tavily_override=None)
    assert Container.tavily_for(c, None) is None  # no server-wide fallback key
    client = Container.tavily_for(c, TAVILY_KEY)
    assert isinstance(client, TavilyClient) and client.configured
