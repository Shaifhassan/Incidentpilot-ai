from __future__ import annotations

import io

from tests.conftest import auth, configure_key, new_uuid, wait_for_status

LOG = (
    "2026-11-28T10:00:00Z INFO orders-api started\n"
    + "".join(f"2026-11-28T10:00:{i:02d}Z ERROR db pool: ORA-12541: TNS:no listener (attempt {i})\n" for i in range(1, 40))
    + "2026-11-28T10:01:00Z WARN password=SuperSecret123 used for jdbc:oracle:thin:app/secret@db:1521/ORCL\n"
)


def _pdf_bytes() -> bytes:
    # Minimal valid single-page PDF with text "ORA-12541 listener".
    content = b"BT /F1 12 Tf 72 720 Td (ORA-12541 listener down) Tj ET"
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n" % len(content) + content + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = []
    for i, obj in enumerate(objs, 1):
        offsets.append(out.tell())
        out.write(b"%d 0 obj\n" % i + obj + b"\nendobj\n")
    xref = out.tell()
    out.write(b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1))
    for off in offsets:
        out.write(b"%010d 00000 n \n" % off)
    out.write(b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref))
    return out.getvalue()


async def upload(client, name="../../etc/app.log", data=LOG.encode(), ctype="text/plain", sub="user-a", conv=None):
    files = {"file": (name, data, ctype)}
    form = {"conversation_id": conv} if conv else {}
    return await client.post("/api/v1/attachments", files=files, data=form, headers=auth(sub))


async def test_upload_extract_redact_download_delete(client, container):
    resp = await upload(client)
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["safe_filename"] == "app.log" and body["status"] == "processed"
    assert body["redaction_count"] >= 2 and body["line_count"] == 41
    stored = (await container.storage.get(f"attachments/{(await client.get('/api/v1/auth/me', headers=auth())).json()['id']}/{body['id']}/extracted.txt")).decode()
    assert "SuperSecret123" not in stored and "[REDACTED]" in stored
    download = await client.get(f"/api/v1/attachments/{body['id']}/download", headers=auth())
    assert download.status_code == 200 and download.content == LOG.encode()
    assert (await client.delete(f"/api/v1/attachments/{body['id']}", headers=auth())).status_code == 204
    assert (await client.get(f"/api/v1/attachments/{body['id']}", headers=auth())).status_code == 404


async def test_upload_validation(client):
    too_big = await upload(client, data=b"a" * (1024 * 1024 + 10))
    assert too_big.status_code == 413 and too_big.json()["error"]["code"] == "payload_too_large"
    bad_ext = await upload(client, name="malware.exe", data=b"MZ...")
    assert bad_ext.status_code == 415
    fake_pdf = await upload(client, name="report.pdf", data=b"not a pdf", ctype="application/pdf")
    assert fake_pdf.status_code == 422 and fake_pdf.json()["error"]["code"] == "unreadable_file"
    binary = await upload(client, name="x.txt", data=b"\x00\x01" * 500)
    assert binary.status_code == 422
    bad_ctype = await upload(client, name="x.txt", data=b"hello", ctype="image/png")
    assert bad_ctype.status_code == 415


async def test_pdf_json_csv_extraction(client):
    pdf = await upload(client, name="report.pdf", data=_pdf_bytes(), ctype="application/pdf")
    assert pdf.status_code == 201, pdf.text
    assert pdf.json()["extracted_chars"] > 10
    js = await upload(client, name="events.json", data=b'{"level":"error","msg":"OOMKilled"}', ctype="application/json")
    assert js.status_code == 201
    csv = await upload(client, name="metrics.csv", data=b"ts,disk\n1,99%\n", ctype="text/csv")
    assert csv.status_code == 201


async def test_ownership_isolation(client, container):
    await configure_key(client, "user-a")
    conv = (await client.post("/api/v1/conversations", json={"title": "A's incident"}, headers=auth("user-a"))).json()
    att = (await upload(client, sub="user-a", conv=conv["id"])).json()
    accepted = (await client.post(f"/api/v1/conversations/{conv['id']}/messages",
                                  json={"content": "orders down", "attachment_ids": [att["id"]]},
                                  headers=auth("user-a"))).json()
    await wait_for_status(client, accepted["investigation_id"])
    hook = (await client.post("/api/v1/webhooks", json={"name": "n8n", "url": "https://hooks.example.com/x"},
                              headers=auth("user-a"))).json()

    b = auth("user-b", email="b@example.com")
    inv = accepted["investigation_id"]
    for method, url in [
        ("get", f"/api/v1/conversations/{conv['id']}"), ("patch", f"/api/v1/conversations/{conv['id']}"),
        ("delete", f"/api/v1/conversations/{conv['id']}"), ("get", f"/api/v1/conversations/{conv['id']}/messages"),
        ("get", f"/api/v1/attachments/{att['id']}"), ("get", f"/api/v1/attachments/{att['id']}/download"),
        ("delete", f"/api/v1/attachments/{att['id']}"), ("get", f"/api/v1/investigations/{inv}"),
        ("get", f"/api/v1/investigations/{inv}/result"), ("get", f"/api/v1/investigations/{inv}/event-history"),
        ("get", f"/api/v1/investigations/{inv}/events"), ("post", f"/api/v1/investigations/{inv}/cancel"),
        ("patch", f"/api/v1/webhooks/{hook['id']}"), ("delete", f"/api/v1/webhooks/{hook['id']}"),
        ("post", f"/api/v1/webhooks/{hook['id']}/test"), ("get", f"/api/v1/webhooks/{hook['id']}/deliveries"),
        ("post", f"/api/v1/investigations/{inv}/webhooks/{hook['id']}/send"),
    ]:
        kwargs = {"json": {"title": "x"}} if method == "patch" else {}
        resp = await getattr(client, method)(url, headers=b, **kwargs)
        assert resp.status_code == 404, (method, url, resp.status_code)

    # user B cannot attach user A's file to their own conversation
    await configure_key(client, "user-b")
    conv_b = (await client.post("/api/v1/conversations", headers=b)).json()
    steal = await client.post(f"/api/v1/conversations/{conv_b['id']}/messages",
                              json={"content": "x", "attachment_ids": [att["id"]]}, headers=b)
    assert steal.status_code == 404
    assert (await client.get("/api/v1/conversations", headers=b)).json()["total"] == 1
    assert (await client.get("/api/v1/investigations", headers=b)).json()["total"] == 0
    assert (await client.get("/api/v1/webhooks", headers=b)).json()["total"] == 0
    assert (await client.get(f"/api/v1/conversations/{new_uuid()}", headers=b)).status_code == 404


async def test_conversation_crud_and_cascade(client, container):
    await configure_key(client)
    created = await client.post("/api/v1/conversations", headers=auth())
    assert created.status_code == 201 and created.json()["title"] == "New investigation"
    conv = created.json()["id"]
    att = (await upload(client, conv=conv)).json()
    accepted = (await client.post(f"/api/v1/conversations/{conv}/messages",
                                  json={"content": "Nginx returns 502 for /api\nmore details",
                                        "attachment_ids": [att["id"]]}, headers=auth())).json()
    await wait_for_status(client, accepted["investigation_id"])
    detail = (await client.get(f"/api/v1/conversations/{conv}", headers=auth())).json()
    assert detail["title"] == "Nginx returns 502 for /api"  # auto-title from first line
    assert detail["message_count"] == 2 and detail["last_investigation_status"] == "completed"
    roles = [m["role"] for m in detail["recent_messages"]]
    assert roles == ["user", "assistant"]
    renamed = await client.patch(f"/api/v1/conversations/{conv}", json={"title": "Renamed"}, headers=auth())
    assert renamed.json()["title"] == "Renamed"
    page = (await client.get("/api/v1/conversations", params={"limit": 1}, headers=auth())).json()
    assert page["total"] == 1 and page["limit"] == 1
    assert (await client.delete(f"/api/v1/conversations/{conv}", headers=auth())).status_code == 204
    assert (await client.get(f"/api/v1/investigations/{accepted['investigation_id']}", headers=auth())).status_code == 404
    assert (await client.get(f"/api/v1/attachments/{att['id']}", headers=auth())).status_code == 404
