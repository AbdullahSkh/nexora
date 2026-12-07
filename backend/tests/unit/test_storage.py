"""Integration tests for MinIO / S3 Object Storage in Documents module."""
import io
import pytest

REGISTER_URL = "/api/v1/auth/register"
DOCS_BASE = "/api/v1/documents"


async def _register_and_token(client, email="s3user@co.com", org="S3Corp", password="Pass123!"):
    resp = await client.post(
        REGISTER_URL,
        json={
            "organization_name": org,
            "user_email": email,
            "password": password,
            "first_name": "S3",
            "last_name": "User",
        },
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def auth(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_document_s3_upload_and_download(async_client):
    token = await _register_and_token(async_client, email="storage1@co.com", org="StorageOrg1")

    # 1. Upload a file via multipart form-data
    test_file_content = b"Confidential Startup Financial Projections 2027"
    files = {
        "file": ("q3_projections.txt", io.BytesIO(test_file_content), "text/plain")
    }
    data = {
        "title": "Q3 Projections",
        "content": "Full financial summary attached as text."
    }

    upload_resp = await async_client.post(
        f"{DOCS_BASE}/upload",
        data=data,
        files=files,
        headers=auth(token),
    )
    assert upload_resp.status_code == 201, upload_resp.text
    doc_data = upload_resp.json()

    doc_id = doc_data["id"]
    assert doc_data["title"] == "Q3 Projections"
    assert doc_data["file_name"] == "q3_projections.txt"
    assert doc_data["file_size"] == len(test_file_content)
    assert doc_data["mime_type"] == "text/plain"
    assert doc_data["file_key"] is not None

    # 2. Download the file and verify content
    dl_resp = await async_client.get(
        f"{DOCS_BASE}/{doc_id}/download",
        headers=auth(token),
    )
    assert dl_resp.status_code == 200
    assert dl_resp.content == test_file_content
    assert "attachment" in dl_resp.headers.get("content-disposition", "")
    assert "q3_projections.txt" in dl_resp.headers.get("content-disposition", "")

    # 3. Presigned URL generation
    ps_resp = await async_client.get(
        f"{DOCS_BASE}/{doc_id}/presigned-url",
        headers=auth(token),
    )
    assert ps_resp.status_code == 200
    ps_data = ps_resp.json()
    assert "url" in ps_data
    assert ps_data["file_name"] == "q3_projections.txt"

    # 4. Upload a new version of the file
    v2_content = b"Revised Q3 Financial Projections with MinIO Caching"
    v2_files = {
        "file": ("q3_projections_v2.txt", io.BytesIO(v2_content), "text/plain")
    }
    v2_data = {"change_summary": "Updated figures with Q3 audit numbers"}

    v2_resp = await async_client.post(
        f"{DOCS_BASE}/{doc_id}/upload-version",
        data=v2_data,
        files=v2_files,
        headers=auth(token),
    )
    assert v2_resp.status_code == 200
    updated_doc = v2_resp.json()
    assert updated_doc["file_name"] == "q3_projections_v2.txt"
    assert updated_doc["file_size"] == len(v2_content)

    # 5. List versions
    versions_resp = await async_client.get(
        f"{DOCS_BASE}/{doc_id}/versions",
        headers=auth(token),
    )
    assert versions_resp.status_code == 200
    versions = versions_resp.json()
    assert len(versions) == 2
    assert versions[0]["version_number"] == 2
    assert versions[0]["file_name"] == "q3_projections_v2.txt"
    assert versions[1]["version_number"] == 1
    assert versions[1]["file_name"] == "q3_projections.txt"

    # 6. Delete document
    del_resp = await async_client.delete(f"{DOCS_BASE}/{doc_id}", headers=auth(token))
    assert del_resp.status_code == 204



# ---------------------------------------------------------------------------
# Regression tests: tenant isolation and storage-key safety
# ---------------------------------------------------------------------------


async def _upload(client, token, name, body):
    resp = await client.post(
        f"{DOCS_BASE}/upload",
        files={"file": (name, io.BytesIO(body), "text/plain")},
        headers=auth(token),
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


@pytest.mark.asyncio
async def test_client_cannot_set_file_key_to_read_other_org_file(async_client):
    owner = await _register_and_token(async_client, email="owner@co.com", org="OwnerOrg")
    attacker = await _register_and_token(async_client, email="attacker@co.com", org="AttackerOrg")
    secret = await _upload(async_client, owner, "secret.txt", b"OWNER SECRET")

    # file_key is not a client-writable field: it is ignored on create...
    created = await async_client.post(
        f"{DOCS_BASE}/",
        json={"title": "steal", "file_key": secret["file_key"]},
        headers=auth(attacker),
    )
    assert created.status_code == 201
    assert created.json()["file_key"] is None
    dl = await async_client.get(f"{DOCS_BASE}/{created.json()['id']}/download", headers=auth(attacker))
    assert dl.status_code == 404

    # ...and on update.
    patched = await async_client.patch(
        f"{DOCS_BASE}/{created.json()['id']}",
        json={"file_key": secret["file_key"]},
        headers=auth(attacker),
    )
    assert patched.status_code == 200
    assert patched.json()["file_key"] is None


@pytest.mark.asyncio
async def test_raw_storage_route_is_gone(async_client):
    token = await _register_and_token(async_client, email="raw@co.com", org="RawOrg")
    doc = await _upload(async_client, token, "a.txt", b"x")
    for path in (doc["file_key"], "..%2F..%2Frequirements.txt"):
        resp = await async_client.get(f"{DOCS_BASE}/raw/{path}", headers=auth(token))
        assert resp.status_code in (404, 405, 422), (path, resp.status_code)
        assert b"fastapi" not in resp.content


@pytest.mark.asyncio
async def test_other_org_cannot_download(async_client):
    owner = await _register_and_token(async_client, email="o2@co.com", org="OwnerOrg2")
    other = await _register_and_token(async_client, email="x2@co.com", org="OtherOrg2")
    doc = await _upload(async_client, owner, "private.txt", b"PRIVATE")
    resp = await async_client.get(f"{DOCS_BASE}/{doc['id']}/download", headers=auth(other))
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_same_filename_versions_keep_their_own_content(async_client):
    token = await _register_and_token(async_client, email="ver@co.com", org="VerOrg")
    doc = await _upload(async_client, token, "plan.txt", b"V1")
    for body in (b"V2", b"V3"):
        resp = await async_client.post(
            f"{DOCS_BASE}/{doc['id']}/upload-version",
            files={"file": ("plan.txt", io.BytesIO(body), "text/plain")},
            headers=auth(token),
        )
        assert resp.status_code == 200
    versions = (await async_client.get(f"{DOCS_BASE}/{doc['id']}/versions", headers=auth(token))).json()
    assert len({v["file_key"] for v in versions}) == 3
    for v in versions:
        dl = await async_client.get(
            f"{DOCS_BASE}/{doc['id']}/download", params={"version_id": v["id"]}, headers=auth(token)
        )
        assert dl.content == f"V{v['version_number']}".encode()


@pytest.mark.asyncio
async def test_presigned_url_falls_back_to_authenticated_download_route(async_client):
    token = await _register_and_token(async_client, email="ps@co.com", org="PsOrg")
    doc = await _upload(async_client, token, "a.txt", b"x")
    resp = await async_client.get(f"{DOCS_BASE}/{doc['id']}/presigned-url", headers=auth(token))
    assert resp.json()["url"] == f"/api/v1/documents/{doc['id']}/download"


@pytest.mark.asyncio
async def test_upload_size_limit(async_client, monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "MAX_UPLOAD_SIZE_MB", 1)
    token = await _register_and_token(async_client, email="big@co.com", org="BigOrg")
    resp = await async_client.post(
        f"{DOCS_BASE}/upload",
        files={"file": ("big.bin", io.BytesIO(b"0" * (1024 * 1024 + 1)), "application/octet-stream")},
        headers=auth(token),
    )
    assert resp.status_code == 413


@pytest.mark.asyncio
async def test_download_header_handles_non_ascii_filename(async_client):
    token = await _register_and_token(async_client, email="hdr@co.com", org="HdrOrg")
    doc = await _upload(async_client, token, "résumé.txt", b"x")
    dl = await async_client.get(f"{DOCS_BASE}/{doc['id']}/download", headers=auth(token))
    assert dl.status_code == 200
    cd = dl.headers["content-disposition"]
    assert 'filename="r_sum_.txt"' in cd
    assert "filename*=UTF-8''r%C3%A9sum%C3%A9.txt" in cd


def test_content_disposition_resists_header_injection():
    from app.documents.router import _content_disposition

    cd = _content_disposition('evil"\r\nSet-Cookie: x=1.txt')
    assert "\r" not in cd and "\n" not in cd
    assert cd.startswith('attachment; filename="evil_')
    assert cd.count('"') == 2


def test_local_path_cannot_escape_storage_dir(isolated_storage):
    with pytest.raises(ValueError):
        isolated_storage._local_path("../../etc/passwd")
