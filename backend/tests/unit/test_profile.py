"""Self-service profile endpoints: view, rename, change password."""
import pytest

USERS = "/api/v1/users"


async def _register(client, email="me@co.com", password="Pass1234!"):
    resp = await client.post(
        "/api/v1/auth/register",
        json={"organization_name": "ProfileOrg", "user_email": email, "password": password,
              "first_name": "Ada", "last_name": "Lovelace"},
    )
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


@pytest.mark.asyncio
async def test_view_and_update_own_profile(async_client):
    h = await _register(async_client)
    me = (await async_client.get(f"{USERS}/me", headers=h)).json()
    assert me["first_name"] == "Ada" and me["created_at"]

    resp = await async_client.patch(f"{USERS}/me", json={"first_name": "  Grace ", "last_name": "Hopper"}, headers=h)
    assert resp.status_code == 200, resp.text
    assert resp.json()["first_name"] == "Grace" and resp.json()["last_name"] == "Hopper"

    # Email and admin flag are not self-editable
    resp = await async_client.patch(f"{USERS}/me", json={"email": "x@co.com", "is_superuser": False}, headers=h)
    assert resp.status_code == 200
    assert resp.json()["email"] == "me@co.com" and resp.json()["is_superuser"] is True


@pytest.mark.asyncio
async def test_change_password(async_client):
    h = await _register(async_client, email="pw@co.com")

    bad = await async_client.post(f"{USERS}/me/password", json={"current_password": "wrong", "new_password": "NewPass123!"}, headers=h)
    assert bad.status_code == 400

    short = await async_client.post(f"{USERS}/me/password", json={"current_password": "Pass1234!", "new_password": "short"}, headers=h)
    assert short.status_code == 422

    ok = await async_client.post(f"{USERS}/me/password", json={"current_password": "Pass1234!", "new_password": "NewPass123!"}, headers=h)
    assert ok.status_code == 204

    old = await async_client.post("/api/v1/auth/login", json={"email": "pw@co.com", "password": "Pass1234!"})
    new = await async_client.post("/api/v1/auth/login", json={"email": "pw@co.com", "password": "NewPass123!"})
    assert old.status_code == 401 and new.status_code == 200
