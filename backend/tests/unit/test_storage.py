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

