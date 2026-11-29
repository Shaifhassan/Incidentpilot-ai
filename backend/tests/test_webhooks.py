from __future__ import annotations

import hashlib
import hmac
import json

import pytest

from app.services.webhook_security import UnsafeDestinationError, is_public_ip, resolve_destination
from tests.conftest import auth, public_resolver, wait_for_status
from tests.test_investigations_api import start


@pytest.mark.parametrize("url", [
    "http://localhost/hook", "http://127.0.0.1/hook", "http://10.0.0.1/x", "http://192.168.1.10/x",
    "http://169.254.169.254/latest/meta-data", "http://[::1]/x", "http://metadata.google.internal/x",
    "https://svc.internal/x", "https://user:pass@hooks.example.com/x", "ftp://hooks.example.com/x",
    "https://rebind.example.com/x", "http://100.64.0.1/x", "http://[::ffff:10.0.0.1]/x", "http://0.0.0.0/x",
    "https://unresolvable.example.net/x",
])
async def test_ssrf_destinations_rejected(url):
    with pytest.raises(UnsafeDestinationError):
        await resolve_destination(url, allow_http=True, allow_private=False, resolver=public_resolver)


async def test_destination_pinning():
    dest = await resolve_destination("https://hooks.example.com:8443/n8n?x=1", allow_http=True, allow_private=False,
                                     resolver=public_resolver)
    assert dest.url == "https://93.184.216.34:8443/n8n?x=1"
    assert dest.host_header == "hooks.example.com:8443" and dest.sni_hostname == "hooks.example.com"
    v6 = await resolve_destination("https://n8n.example.org/h", allow_http=True, allow_private=False,
                                   resolver=public_resolver)
    assert v6.url.startswith("https://[2606:2800:")
    assert not is_public_ip("fd00::1") and is_public_ip("8.8.8.8")
    with pytest.raises(UnsafeDestinationError):
        await resolve_destination("http://hooks.example.com/x", allow_http=False, allow_private=False,
                                  resolver=public_resolver)


async def test_webhook_crud_and_validation(client):
    bad = await client.post("/api/v1/webhooks", json={"name": "x", "url": "http://127.0.0.1:5678/webhook"},
                            headers=auth())
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "unsafe_webhook_destination"
    created = await client.post("/api/v1/webhooks", json={"name": "n8n", "url": "https://hooks.example.com/hook",
                                                          "signing_secret": "supersecretvalue"}, headers=auth())
    assert created.status_code == 201
    hook = created.json()
    assert hook["has_signing_secret"] and "supersecretvalue" not in created.text
    disabled = await client.patch(f"/api/v1/webhooks/{hook['id']}", json={"enabled": False}, headers=auth())
    assert disabled.json()["enabled"] is False
    no_secret = await client.patch(f"/api/v1/webhooks/{hook['id']}", json={"signing_secret": ""}, headers=auth())
    assert no_secret.json()["has_signing_secret"] is False
    bad_patch = await client.patch(f"/api/v1/webhooks/{hook['id']}", json={"url": "http://10.1.1.1/x"}, headers=auth())
    assert bad_patch.status_code == 422
    assert (await client.get("/api/v1/webhooks", headers=auth())).json()["total"] == 1
    assert (await client.delete(f"/api/v1/webhooks/{hook['id']}", headers=auth())).status_code == 204


async def test_test_delivery_signed_and_pinned(client, webhook_recorder):
    hook = (await client.post("/api/v1/webhooks", json={"name": "n8n", "url": "https://hooks.example.com/hook",
                                                        "signing_secret": "supersecretvalue"}, headers=auth())).json()
    resp = await client.post(f"/api/v1/webhooks/{hook['id']}/test", headers=auth())
    assert resp.status_code == 200 and resp.json()["status"] == "success"
    req = webhook_recorder.requests[-1]
    assert req.url.host == "93.184.216.34" and req.headers["host"] == "hooks.example.com"
    assert req.extensions.get("sni_hostname") == "hooks.example.com"
    ts = req.headers["x-incidentpilot-timestamp"]
    expected = "sha256=" + hmac.new(b"supersecretvalue", ts.encode() + b"." + req.content, hashlib.sha256).hexdigest()
    assert req.headers["x-incidentpilot-signature"] == expected
    payload = json.loads(req.content)
    assert payload["event_type"] == "webhook.test" and payload["event_id"] == req.headers["x-incidentpilot-event-id"]


async def test_retries_redirects_and_history(client, webhook_recorder):
    hook = (await client.post("/api/v1/webhooks", json={"name": "h", "url": "https://hooks.example.com/hook"},
                              headers=auth())).json()
    webhook_recorder.statuses = [503, 200]
    retried = (await client.post(f"/api/v1/webhooks/{hook['id']}/test", headers=auth())).json()
    assert retried["status"] == "success" and retried["attempts"] == 2
    ids = {d["event_id"] for d in retried["deliveries"]}
    assert len(ids) == 1  # same event id across retries for receiver-side dedup

    webhook_recorder.statuses = [302]
    redirect = (await client.post(f"/api/v1/webhooks/{hook['id']}/test", headers=auth())).json()
    assert redirect["status"] == "failed" and redirect["attempts"] == 1
    assert "Redirect" in redirect["deliveries"][0]["error_message"]
    assert len(webhook_recorder.requests) == 3  # redirect target never requested

    webhook_recorder.statuses = [400]
    client_error = (await client.post(f"/api/v1/webhooks/{hook['id']}/test", headers=auth())).json()
    assert client_error["attempts"] == 1 and client_error["http_status"] == 400

    history = (await client.get(f"/api/v1/webhooks/{hook['id']}/deliveries", headers=auth())).json()
    assert history["total"] == 4


async def test_send_investigation_report(client, webhook_recorder):
    hook = (await client.post("/api/v1/webhooks", json={"name": "h", "url": "https://hooks.example.com/hook"},
                              headers=auth())).json()
    _, resp = await start(client)
    inv_id = resp.json()["investigation_id"]
    await wait_for_status(client, inv_id)
    sent = await client.post(f"/api/v1/investigations/{inv_id}/webhooks/{hook['id']}/send", headers=auth())
    assert sent.status_code == 200 and sent.json()["status"] == "success"
    payload = json.loads(webhook_recorder.requests[-1].content)
    for key in ("event_type", "event_id", "investigation_id", "title", "severity", "summary", "probable_root_cause",
                "remediation", "verification", "citations", "timestamp"):
        assert key in payload
    assert payload["event_type"] == "investigation.report" and payload["investigation_id"] == inv_id
    raw = webhook_recorder.requests[-1].content.decode()
    assert "SuperSecret123" not in raw and "sk-or-" not in raw and "evidence" not in payload  # no raw attachments
    deliveries = (await client.get(f"/api/v1/webhooks/{hook['id']}/deliveries", headers=auth())).json()
    assert deliveries["items"][0]["investigation_id"] == inv_id

    await client.patch(f"/api/v1/webhooks/{hook['id']}", json={"enabled": False}, headers=auth())
    disabled = await client.post(f"/api/v1/investigations/{inv_id}/webhooks/{hook['id']}/send", headers=auth())
    assert disabled.status_code == 409 and disabled.json()["error"]["code"] == "webhook_disabled"


async def test_slack_webhook_keeps_url_write_only_and_formats_deliveries(client, webhook_recorder):
    url = "https://hooks.slack.com/services/TTEST/BTEST/fake-token"
    body = {"name": "On-call", "kind": "slack", "url": url}
    created = await client.post("/api/v1/webhooks", json=body, headers=auth())
    assert created.status_code == 201
    hook = created.json()
    assert hook["kind"] == "slack" and hook["url"] == "https://hooks.slack.com"
    assert not hook["has_signing_secret"]
    path = f"/api/v1/webhooks/{hook['id']}"
    invalid = await client.patch(path, json={"url": "https://hooks.example.com/hook"}, headers=auth())
    assert invalid.status_code == 422
    rotated = url.replace("fake-token", "replacement-token")
    updated = await client.patch(path, json={"url": rotated}, headers=auth())
    assert updated.status_code == 200 and "replacement-token" not in updated.text
    listed = await client.get("/api/v1/webhooks", headers=auth())
    assert listed.json()["items"][0]["url"] == hook["url"]

    tested = await client.post(f"{path}/test", headers=auth())
    assert tested.json()["status"] == "success"
    req = webhook_recorder.requests[-1]
    assert req.url.host == "93.184.216.34" and req.url.path.endswith("/replacement-token")
    assert req.headers["host"] == req.extensions["sni_hostname"] == "hooks.slack.com"
    assert "x-incidentpilot-signature" not in req.headers
    assert json.loads(req.content)["text"] == "This is a test delivery from IncidentPilot AI."

    _, resp = await start(client)
    inv_id = resp.json()["investigation_id"]
    await wait_for_status(client, inv_id)
    sent = await client.post(f"/api/v1/investigations/{inv_id}/webhooks/{hook['id']}/send", headers=auth())
    assert sent.json()["status"] == "success"
    message = json.loads(webhook_recorder.requests[-1].content)
    assert inv_id in message["text"] and "Severity:" in message["text"]
    assert message["mrkdwn"] is False and message["unfurl_links"] is False
