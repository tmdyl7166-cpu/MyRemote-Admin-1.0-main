"""敏感信息过滤：密钥、令牌、URL 内嵌凭据、长哈希均不得入库/回显。"""

from server.services import redaction


def test_secret_keys_are_masked():
    payload = {
        "password": "P@ssw0rd!",
        "api_key": "sk-abcdef1234567890",
        "nested": {"token": "abc.def.ghi", "safe": "hello"},
        "items": [{"private_key": "0xdeadbeef"}],
    }
    cleaned, hits = redaction.sanitize_payload(payload)
    assert cleaned["password"] == redaction.PLACEHOLDER
    assert cleaned["api_key"] == redaction.PLACEHOLDER
    assert cleaned["nested"]["token"] == redaction.PLACEHOLDER
    assert cleaned["nested"]["safe"] == "hello"
    assert cleaned["items"][0]["private_key"] == redaction.PLACEHOLDER
    assert hits >= 4
    assert "P@ssw0rd!" not in str(cleaned)


def test_bearer_and_credentials_in_url_masked():
    text = "curl -H 'Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.payload.sig' http://user:secretpw@127.0.0.1:8000/x"
    cleaned = redaction.sanitize_text(text)
    assert "eyJhbGciOiJIUzI1NiJ9" not in cleaned
    assert "secretpw" not in cleaned
    assert redaction.PLACEHOLDER in cleaned


def test_long_hex_and_aws_key_masked():
    cleaned = redaction.sanitize_text("hash 0123456789abcdef0123456789abcdef key AKIAIOSFODNN7EXAMPLE")
    assert "0123456789abcdef0123456789abcdef" not in cleaned
    assert "AKIAIOSFODNN7EXAMPLE" not in cleaned


def test_normal_text_untouched():
    text = "pytest: 140 passed in 113.60s, backend/services/runners/web_security.py"
    assert redaction.sanitize_text(text) == text


def test_nested_depth_limited():
    deep = current = {}
    for _ in range(20):
        current["next"] = {}
        current = current["next"]
    current["password"] = "leak"
    cleaned, _ = redaction.sanitize_payload(deep)
    assert "leak" not in str(cleaned)


def test_api_masks_secrets_before_storage(client):
    resp = client.post(
        "/api/events",
        json={
            "category": "api",
            "type": "api_call",
            "title": "调用 /api/v1/auth/login",
            "message": "Authorization: Bearer abcdefghijklmnop",
            "payload": {"password": "hunter2", "username": "admin", "url": "http://admin:pw12345@host/x"},
        },
    ).json()
    event = resp["event"]
    assert "hunter2" not in str(event)
    assert "abcdefghijklmnop" not in str(event)
    assert "pw12345" not in str(event)
    assert event["payload"]["username"] == "admin"

    raw = client.get("/api/events").text
    assert "hunter2" not in raw
    assert "abcdefghijklmnop" not in raw
