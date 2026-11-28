from __future__ import annotations

import asyncio
import json
import uuid

from app.models import Conversation, Investigation, Message, User
from app.models.enums import AgentName, InvestigationStatus
from tests.conftest import auth, configure_key, wait_for_status
from tests.test_attachments_ownership import upload


def parse_sse(text: str) -> list[dict]:
    frames = []
    for block in text.split("\n\n"):
        fields = {}
        for line in block.splitlines():
            if line.startswith(":") or ":" not in line:
                continue
            key, value = line.split(":", 1)
            fields[key] = value.strip()
        if "data" in fields:
            frames.append({"id": int(fields["id"]), "event": fields["event"], "data": json.loads(fields["data"])})
    return frames


async def start(client, content="Checkout fails: ORA-12541 TNS:no listener since 10:00", attach=True, sub="user-a",
                options=None):
    await configure_key(client, sub)
    conv = (await client.post("/api/v1/conversations", headers=auth(sub))).json()
    ids = [(await upload(client, sub=sub, conv=conv["id"])).json()["id"]] if attach else []
    body = {"content": content, "attachment_ids": ids}
    if options:
        body["options"] = options
    resp = await client.post(f"/api/v1/conversations/{conv['id']}/messages", json=body, headers=auth(sub))
    return conv, resp


async def test_message_requires_openrouter_key(client):
    conv = (await client.post("/api/v1/conversations", headers=auth())).json()
    resp = await client.post(f"/api/v1/conversations/{conv['id']}/messages", json={"content": "help"}, headers=auth())
    assert resp.status_code == 409 and resp.json()["error"]["code"] == "openrouter_key_missing"


async def test_full_investigation_flow_with_sse(client, llm):
    conv, resp = await start(client)
    assert resp.status_code == 202, resp.text
    accepted = resp.json()
    assert accepted["status"] == "queued"
    inv_id = accepted["investigation_id"]
    assert accepted["events_url"] == f"/api/v1/investigations/{inv_id}/events"

    final = await wait_for_status(client, inv_id)
    assert final["status"] == "completed" and final["severity"] == "high" and final["has_result"]
    assert final["iteration_count"] == 1 and final["duration_seconds"] is not None

    result = (await client.get(accepted["result_url"], headers=auth())).json()
    assert result["investigation_id"] == inv_id
    assert result["evidence"][0]["id"] == "A1" and result["evidence"][0]["source_type"] == "attachment"
    assert result["remediation_steps"][0]["requires_human_approval"] is True
    assert result["markdown"].startswith("# ")
    # attachment digest given to agents is redacted
    assert "SuperSecret123" not in llm.prompts[AgentName.incident_analyzer][0]
    assert "[app.log:L" in llm.prompts[AgentName.incident_analyzer][0]

    history = (await client.get(f"/api/v1/investigations/{inv_id}/event-history", headers=auth())).json()
    types = [e["event_type"] for e in history["items"]]
    assert types[0] == "investigation.started" and types[-1] == "investigation.completed"
    for required in ("attachment.processing", "attachment.processed", "agent.started", "agent.completed",
                     "research.started", "research.query.generated", "retrieval.completed",
                     "reranking.completed", "evaluation.completed"):
        assert required in types, required
    seqs = [e["sequence"] for e in history["items"]]
    assert seqs == list(range(1, len(seqs) + 1))
    serialized = json.dumps(history)
    assert "sk-or-" not in serialized and "SuperSecret123" not in serialized and "system" not in [
        e.get("agent") for e in history["items"]]

    stream = await client.get(f"/api/v1/investigations/{inv_id}/events", headers=auth())
    assert stream.status_code == 200 and stream.headers["content-type"].startswith("text/event-stream")
    frames = parse_sse(stream.text)
    assert [f["id"] for f in frames] == seqs and frames[-1]["event"] == "investigation.completed"
    assert stream.text.startswith("retry: ")

    replay = await client.get(f"/api/v1/investigations/{inv_id}/events", headers={**auth(), "Last-Event-ID": "5"})
    assert [f["id"] for f in parse_sse(replay.text)][0] == 6
    token_auth = await client.get(f"/api/v1/investigations/{inv_id}/events",
                                  params={"access_token": auth()["Authorization"][7:], "after_sequence": len(seqs) - 1})
    assert len(parse_sse(token_auth.text)) == 1

    messages = (await client.get(f"/api/v1/conversations/{conv['id']}/messages", headers=auth())).json()
    assert [m["role"] for m in messages["items"]] == ["user", "assistant"]
    assert messages["items"][1]["investigation_id"] == inv_id and messages["items"][0]["attachment_ids"]

    listed = (await client.get("/api/v1/investigations", params={"conversation_id": conv["id"], "status": "completed"},
                               headers=auth())).json()
    assert listed["total"] == 1

    # follow-up uses bounded prior context, not the raw log
    follow = await client.post(f"/api/v1/conversations/{conv['id']}/messages",
                               json={"content": "What does step 2 do?"}, headers=auth())
    assert follow.status_code == 202
    await wait_for_status(client, follow.json()["investigation_id"])
    analyzer_prompt = llm.prompts[AgentName.incident_analyzer][1]
    assert "[previous investigation] Oracle listener down" in analyzer_prompt
    assert "ORA-12541 (attempt 7)" not in analyzer_prompt


async def test_live_sse_stream_while_running(client, container, settings):
    from tests.fakes import ScriptedLLM

    # Each agent call takes longer than the heartbeat interval, so the stream must idle with heartbeats.
    container.llm_factory = lambda *a: ScriptedLLM(delay=settings.sse_heartbeat_seconds + 0.2)
    _, resp = await start(client, attach=False)
    inv_id = resp.json()["investigation_id"]
    stream = await client.get(f"/api/v1/investigations/{inv_id}/events", headers=auth())
    frames = parse_sse(stream.text)
    assert frames[0]["event"] == "investigation.started"  # connected before completion: live, not replay-only
    assert frames[-1]["event"] == "investigation.completed"
    assert [f["id"] for f in frames] == list(range(1, len(frames) + 1))
    assert stream.text.count(": heartbeat") >= 1


async def test_result_not_ready_and_cancel(client, container):
    from tests.fakes import ScriptedLLM

    container.llm_factory = lambda *a: ScriptedLLM(delay=0.5)
    _, resp = await start(client, attach=False)
    inv_id = resp.json()["investigation_id"]
    await wait_for_status(client, inv_id, statuses=("running",))
    not_ready = await client.get(f"/api/v1/investigations/{inv_id}/result", headers=auth())
    assert not_ready.status_code == 409 and not_ready.json()["error"]["code"] == "result_not_ready"
    cancel = await client.post(f"/api/v1/investigations/{inv_id}/cancel", headers=auth())
    assert cancel.status_code == 200
    final = await wait_for_status(client, inv_id)
    assert final["status"] == "cancelled" and final["cancel_requested"]
    events = (await client.get(f"/api/v1/investigations/{inv_id}/event-history", headers=auth())).json()["items"]
    assert events[-1]["event_type"] == "investigation.cancelled"
    again = await client.post(f"/api/v1/investigations/{inv_id}/cancel", headers=auth())
    assert again.status_code == 409


async def test_cancel_queued_investigation(client, container):
    from tests.fakes import ScriptedLLM

    gate = asyncio.Event()

    class GatedLLM(ScriptedLLM):
        async def generate(self, *args, **kwargs):
            await gate.wait()  # hold the only worker slot until the test releases it
            return await super().generate(*args, **kwargs)

    container.llm_factory = lambda *a: GatedLLM()
    container.jobs._semaphores["investigation"] = asyncio.Semaphore(1)
    _, first = await start(client, attach=False)
    await wait_for_status(client, first.json()["investigation_id"], statuses=("running",))
    conv2 = (await client.post("/api/v1/conversations", headers=auth())).json()
    second = await client.post(f"/api/v1/conversations/{conv2['id']}/messages", json={"content": "second"},
                               headers=auth())
    second_id = second.json()["investigation_id"]
    assert (await client.get(f"/api/v1/investigations/{second_id}", headers=auth())).json()["status"] == "queued"
    cancel = await client.post(f"/api/v1/investigations/{second_id}/cancel", headers=auth())
    assert cancel.json()["status"] == "cancelled"
    gate.set()
    assert (await wait_for_status(client, second_id))["status"] == "cancelled"
    assert (await wait_for_status(client, first.json()["investigation_id"]))["status"] == "completed"
    events = (await client.get(f"/api/v1/investigations/{second_id}/event-history", headers=auth())).json()["items"]
    assert [e["event_type"] for e in events] == ["investigation.cancelled"]  # never started


async def test_provider_failure_marks_failed(client, container):
    from tests.fakes import ScriptedLLM

    container.llm_factory = lambda *a: ScriptedLLM(fail_agent=AgentName.root_cause_investigator)
    _, resp = await start(client, attach=False)
    final = await wait_for_status(client, resp.json()["investigation_id"])
    assert final["status"] == "failed" and final["error_code"] == "provider_rate_limited"
    assert "rate limit" in final["error_message"]
    events = (await client.get(f"/api/v1/investigations/{final['id']}/event-history", headers=auth())).json()["items"]
    assert events[-1]["event_type"] == "investigation.failed"
    assert events[-1]["metadata"] == {"error_code": "provider_rate_limited"}


async def test_unexpected_error_is_not_leaked(client, container):
    class Boom:
        async def generate(self, *a, **k):
            raise RuntimeError("internal stack detail /secret/path")

    container.llm_factory = lambda *a: Boom()
    _, resp = await start(client, attach=False)
    final = await wait_for_status(client, resp.json()["investigation_id"])
    assert final["error_code"] == "internal_error" and "/secret/path" not in json.dumps(final)


async def test_timeout_and_per_message_retry_option(client, container, settings):
    from tests.fakes import ScriptedLLM

    llm = ScriptedLLM(["insufficient"])
    container.llm_factory = lambda *a: llm
    _, resp = await start(client, attach=False, options={"max_research_retries": 1})
    final = await wait_for_status(client, resp.json()["investigation_id"])
    assert final["iteration_count"] == 2 and llm.calls[AgentName.evaluation_agent] == 2

    container.llm_factory = lambda *a: ScriptedLLM(delay=1.0)
    settings.investigation_timeout_seconds = 0.3
    _, slow = await start(client, attach=False)
    timed_out = await wait_for_status(client, slow.json()["investigation_id"])
    assert timed_out["status"] == "failed" and timed_out["error_code"] == "timeout"


async def test_interrupted_jobs_are_marked_on_restart(container):
    async with container.db.session() as s:
        user = User(external_id="restart-user")
        s.add(user)
        await s.flush()
        conv = Conversation(user_id=user.id, title="t")
        s.add(conv)
        await s.flush()
        msg = Message(conversation_id=conv.id, role="user", content="x", attachment_ids=[])
        s.add(msg)
        await s.flush()
        inv = Investigation(conversation_id=conv.id, user_id=user.id, input_message_id=msg.id,
                            status=InvestigationStatus.running.value, options={})
        s.add(inv)
        await s.flush()
        inv_id = inv.id
    assert await container.investigations.recover_interrupted() == 1
    async with container.db.session() as s:
        row = await s.get(Investigation, inv_id)
        assert row.status == "failed" and row.error_code == "interrupted"


async def test_validation_errors(client):
    await configure_key(client)
    conv = (await client.post("/api/v1/conversations", headers=auth())).json()
    empty = await client.post(f"/api/v1/conversations/{conv['id']}/messages", json={"content": ""}, headers=auth())
    assert empty.status_code == 422 and empty.json()["error"]["code"] == "validation_failed"
    missing_att = await client.post(f"/api/v1/conversations/{conv['id']}/messages",
                                    json={"content": "x", "attachment_ids": [str(uuid.uuid4())]}, headers=auth())
    assert missing_att.status_code == 404
    bad_retries = await client.post(f"/api/v1/conversations/{conv['id']}/messages",
                                    json={"content": "x", "options": {"max_research_retries": 99}}, headers=auth())
    assert bad_retries.status_code == 422


async def test_sse_waits_for_terminal_event_after_terminal_status(container):
    """Status is committed before the terminal event; the stream must still deliver that event."""
    from app.events.sse import stream_events

    async with container.db.session() as s:
        user = User(external_id="sse-race")
        s.add(user)
        await s.flush()
        conv = Conversation(user_id=user.id, title="t")
        s.add(conv)
        await s.flush()
        inv = Investigation(conversation_id=conv.id, user_id=user.id, status="completed", options={})
        s.add(inv)
        await s.flush()
        inv_id = inv.id
    await container.events.emit(inv_id, "investigation.started", "started")

    async def late_terminal_event():
        await asyncio.sleep(0.6)
        await container.events.emit(inv_id, "investigation.completed", "done")

    task = asyncio.create_task(late_terminal_event())
    frames = [f async for f in stream_events(container.db, container.bus, inv_id, 0, heartbeat_seconds=0.2,
                                             retry_ms=1000)]
    await task
    assert any("event: investigation.completed" in f for f in frames)
    assert not any(f.startswith(": heartbeat") for f in frames[2:])
