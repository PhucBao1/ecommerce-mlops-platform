"""/v1/users/me — identity-and-auth mục 4.4; US-0.4 (danh tính chỉ từ JWT)."""

from identity_testkit import bearer, make_token


def test_us_0_4_ac1_no_token_401(client):
    r = client.get("/v1/users/me")
    assert r.status_code == 401
    assert r.json()["code"] == "UNAUTHENTICATED"


def test_us_0_4_ac3_wrong_audience_401(client):
    """Token cấp cho service khác (aud=cart-order) không dùng được ở identity."""
    r = client.get("/v1/users/me", headers=bearer(make_token(aud="cart-order")))
    assert r.status_code == 401


def test_first_call_creates_profile_from_token(client):
    r = client.get("/v1/users/me", headers=bearer(make_token(sub="u-new")))
    assert r.status_code == 200
    body = r.json()
    assert body["user_id"] == "u-new"
    assert body["email"] == "u-new@example.test"  # từ token, không lưu ở identity_db
    assert body["username"] == "user-u-new"
    assert body["roles"] == ["buyer"]  # bỏ vai trò kỹ thuật của Keycloak
    assert body["locale"] == "vi"
    assert body["display_name"] is None
    # gọi lại không tạo trùng, không lỗi
    assert client.get("/v1/users/me", headers=bearer(make_token(sub="u-new"))).json()["created_at"] == body["created_at"]


def test_patch_updates_only_sent_fields(client):
    h = bearer(make_token(sub="u-2"))
    r = client.patch("/v1/users/me", json={"display_name": "Bảo", "phone": "+84901234567"}, headers=h)
    assert r.status_code == 200
    assert (r.json()["display_name"], r.json()["phone"]) == ("Bảo", "+84901234567")

    r = client.patch("/v1/users/me", json={"locale": "en"}, headers=h)
    assert r.json()["display_name"] == "Bảo"  # không gửi → giữ nguyên
    assert r.json()["locale"] == "en"
    assert r.json()["updated_at"] >= r.json()["created_at"]

    r = client.patch("/v1/users/me", json={"phone": None}, headers=h)
    assert r.json()["phone"] is None  # gửi null → xoá


def test_us_1_5_ac2_personalization_can_be_turned_off(client):
    h = bearer(make_token(sub="u-consent"))
    assert client.get("/v1/users/me", headers=h).json()["personalization"] is True
    assert client.patch("/v1/users/me", json={"personalization": False}, headers=h).json()["personalization"] is False
    assert client.patch("/v1/users/me", json={"personalization": None}, headers=h).json()["personalization"] is False


def test_us_0_4_ac2_user_id_in_body_rejected(client):
    """Không nhận danh tính trong body: trường lạ (user_id) → 422, không đổi hồ sơ người khác."""
    client.get("/v1/users/me", headers=bearer(make_token(sub="victim")))
    r = client.patch(
        "/v1/users/me", json={"user_id": "victim", "display_name": "hacked"},
        headers=bearer(make_token(sub="attacker")),
    )
    assert r.status_code == 422
    victim = client.get("/v1/users/me", headers=bearer(make_token(sub="victim"))).json()
    assert victim["display_name"] is None


def test_users_isolated_by_sub(client):
    client.patch("/v1/users/me", json={"display_name": "A"}, headers=bearer(make_token(sub="a")))
    client.patch("/v1/users/me", json={"display_name": "B"}, headers=bearer(make_token(sub="b")))
    assert client.get("/v1/users/me", headers=bearer(make_token(sub="a"))).json()["display_name"] == "A"


def test_agent_token_forbidden(client):
    """Hồ sơ là dữ liệu cá nhân — token agent (token exchange) không đọc/sửa được."""
    agent = make_token(sub="u-3", azp="agent-buyer", scope="cart:write")
    r = client.get("/v1/users/me", headers=bearer(agent))
    assert r.status_code == 403
    assert r.json()["code"] == "USER_TOKEN_REQUIRED"
    assert client.patch("/v1/users/me", json={"display_name": "x"}, headers=bearer(agent)).status_code == 403


def test_invalid_patch_values_422(client):
    h = bearer(make_token(sub="u-4"))
    assert client.patch("/v1/users/me", json={"phone": "abc"}, headers=h).status_code == 422
    assert client.patch("/v1/users/me", json={"locale": "fr"}, headers=h).status_code == 422
    assert client.patch("/v1/users/me", json={"display_name": ""}, headers=h).status_code == 422
    assert client.patch("/v1/users/me", json={"display_name": "x" * 101}, headers=h).status_code == 422


def test_health_ready_metrics(client):
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/ready").json() == {"status": "ready"}
    client.get("/v1/users/me", headers=bearer(make_token(sub="u-5")))
    metrics = client.get("/metrics").text
    assert "http_requests_total" in metrics
    assert "u-5" not in metrics  # không lộ định danh qua nhãn metric


def test_openapi_is_committed(client):
    from ecom_common.testing import assert_openapi_committed

    assert_openapi_committed(client.app, "identity")
