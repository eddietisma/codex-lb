from __future__ import annotations

import gzip
import json
import zlib
from collections.abc import AsyncIterator

import pytest
import zstandard as zstd
from httpx import ASGITransport, AsyncByteStream, AsyncClient

import app.core.middleware.request_body_limit as request_body_limit_module
import app.modules.proxy.service as proxy_module
from tests.integration.test_http_responses_bridge import _import_account

pytestmark = pytest.mark.integration


class _ChunkedBody(AsyncByteStream):
    def __init__(self, *chunks: bytes) -> None:
        self._chunks = chunks

    async def __aiter__(self) -> AsyncIterator[bytes]:
        for chunk in self._chunks:
            yield chunk


@pytest.mark.asyncio
async def test_zstd_request_decompression(async_client, monkeypatch):
    payload = {
        "stickyThreadsEnabled": True,
        "preferEarlierResetAccounts": False,
    }
    body = json.dumps(payload).encode("utf-8")

    compressed = zstd.ZstdCompressor().compress(body)
    monkeypatch.setattr(request_body_limit_module, "MAX_DECOMPRESSED_BODY_BYTES", max(len(body), len(compressed)) + 8)

    response = await async_client.put(
        "/api/settings",
        content=compressed,
        headers={"Content-Encoding": "zstd", "Content-Type": "application/json"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["stickyThreadsEnabled"] is True
    assert data["preferEarlierResetAccounts"] is False


@pytest.mark.asyncio
async def test_zstd_request_decompression_rejects_large_payload(async_client, monkeypatch):
    payload = {
        "stickyThreadsEnabled": True,
        "preferEarlierResetAccounts": False,
        "padding": "A" * 512,
    }
    body = json.dumps(payload).encode("utf-8")

    monkeypatch.setattr(request_body_limit_module, "MAX_DECOMPRESSED_BODY_BYTES", 128)

    compressed = zstd.ZstdCompressor().compress(body)
    response = await async_client.put(
        "/api/settings",
        content=compressed,
        headers={"Content-Encoding": "zstd", "Content-Type": "application/json"},
    )
    assert response.status_code == 413
    payload = response.json()
    assert payload["error"]["code"] == "payload_too_large"


@pytest.mark.asyncio
async def test_uncompressed_chunked_typed_body_is_bounded(async_client, monkeypatch):
    monkeypatch.setattr(request_body_limit_module, "MAX_DECOMPRESSED_BODY_BYTES", 128)
    body = json.dumps(
        {
            "stickyThreadsEnabled": True,
            "preferEarlierResetAccounts": False,
            "padding": "A" * 512,
        }
    ).encode("utf-8")

    response = await async_client.put(
        "/api/settings",
        content=_ChunkedBody(body[:64], body[64:]),
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 413
    assert response.json()["error"] == {
        "code": "payload_too_large",
        "message": "Request body exceeds the maximum allowed size",
    }


@pytest.mark.asyncio
async def test_proxy_raw_overflow_uses_openai_envelope_before_auth(async_client, monkeypatch):
    monkeypatch.setattr(request_body_limit_module, "MAX_DECOMPRESSED_BODY_BYTES", 32)

    response = await async_client.post(
        "/v1/chat/completions",
        content=b"x" * 33,
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 413
    assert response.json()["error"] == {
        "message": "Request body exceeds the maximum allowed size",
        "type": "invalid_request_error",
        "code": "payload_too_large",
    }
    assert response.headers["x-app-version"]
    assert response.headers["x-request-id"]


@pytest.mark.asyncio
async def test_proxy_malformed_compression_uses_openai_envelope(async_client, monkeypatch):
    monkeypatch.setattr(request_body_limit_module, "MAX_DECOMPRESSED_BODY_BYTES", 128)

    response = await async_client.post(
        "/v1/chat/completions",
        content=b"not-zstd",
        headers={"Content-Encoding": "zstd", "Content-Type": "application/json"},
    )

    assert response.status_code == 400
    assert response.json()["error"] == {
        "message": "Request body is compressed but could not be decompressed",
        "type": "invalid_request_error",
        "code": "invalid_request_error",
    }


@pytest.mark.asyncio
async def test_trailing_slash_responses_route_bounds_chunked_body_without_redirect(async_client, monkeypatch):
    monkeypatch.setattr(request_body_limit_module, "MAX_DECOMPRESSED_BODY_BYTES", 8)
    monkeypatch.setattr(request_body_limit_module, "MAX_DECOMPRESSED_RESPONSES_BODY_BYTES", 32)

    response = await async_client.post(
        "/v1/responses/",
        content=_ChunkedBody(b"x" * 16, b"x" * 17),
        headers={"Content-Type": "application/json"},
        follow_redirects=False,
    )

    assert response.status_code == 413
    assert response.headers.get("location") is None
    assert response.json()["error"]["code"] == "payload_too_large"


@pytest.mark.asyncio
@pytest.mark.parametrize("path", ["/backend-api/codex/responses", "/backend-api/codex/v1/responses/"])
@pytest.mark.parametrize("body_kind", ["declared", "chunked", "compressed"])
async def test_native_codex_oversized_http_fallback_is_terminal(async_client, monkeypatch, path, body_kind):
    monkeypatch.setattr(request_body_limit_module, "MAX_DECOMPRESSED_BODY_BYTES", 32)
    monkeypatch.setattr(request_body_limit_module, "MAX_DECOMPRESSED_RESPONSES_BODY_BYTES", 256)
    monkeypatch.setattr(request_body_limit_module, "MAX_DECOMPRESSED_NATIVE_RESPONSES_BODY_BYTES", 512)
    headers = {"Content-Type": "application/json", "User-Agent": "codex_exec/0.179.0"}
    body = json.dumps({"model": "gpt-5.4", "input": "A" * 1024}).encode()
    content = body
    if body_kind == "chunked":
        content = _ChunkedBody(body[:256], body[256:])
    elif body_kind == "compressed":
        content = zstd.ZstdCompressor().compress(body)
        assert len(content) < 512
        headers["Content-Encoding"] = "zstd"

    response = await async_client.post(path, content=content, headers=headers, follow_redirects=False)

    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "payload_too_large"
    assert error["type"] == "invalid_request_error"
    assert "512 bytes" in error["message"]
    assert "Compact the conversation" in error["message"]


@pytest.mark.asyncio
@pytest.mark.parametrize("encoding", ["declared", "chunked", "gzip", "deflate", "zstd", "gzip, zstd"])
async def test_verified_native_replay_can_exceed_ingress_limit(async_client, monkeypatch, encoding):
    await _import_account(async_client, "acc_replay", "replay@example.com")
    key = await async_client.post("/api/api-keys/", json={"name": "replay"})
    assert key.status_code == 200, key.text
    headers = {
        "Authorization": f"Bearer {key.json()['key']}",
        "Content-Type": "application/json",
        "User-Agent": "codex_exec/0.180.0",
    }
    monkeypatch.setattr(request_body_limit_module, "MAX_DECOMPRESSED_BODY_BYTES", 32)
    monkeypatch.setattr(request_body_limit_module, "MAX_DECOMPRESSED_RESPONSES_BODY_BYTES", 256)
    monkeypatch.setattr(request_body_limit_module, "MAX_DECOMPRESSED_NATIVE_RESPONSES_BODY_BYTES", 512)
    history = "image history " * 8192
    body = json.dumps({"model": "gpt-5.4", "input": history, "instructions": "test", "stream": True}).encode()
    if encoding not in {"declared", "chunked"}:
        headers["Content-Encoding"] = encoding
        compress = {"zstd": zstd.ZstdCompressor().compress, "gzip": gzip.compress, "deflate": zlib.compress}
        for layer in encoding.split(", "):
            body = compress[layer](body)
        assert len(body) < 512

    def content():
        return _ChunkedBody(body[:256], body[256:1024], body[1024:]) if encoding == "chunked" else body

    dispatched = []

    async def stream(payload, *args, **kwargs):
        dispatched.append(history in json.dumps(payload.to_payload()))
        yield 'data: {"type":"response.completed","response":{"id":"resp_full","status":"completed","output":[]}}\n\n'

    monkeypatch.setattr(proxy_module, "core_stream_responses", stream)
    path = "/backend-api/codex/responses"
    bad = await async_client.post(
        path, headers={**headers, "Authorization": "Bearer sk-clb-invalid"}, content=content()
    )
    assert bad.status_code == 400 and bad.json()["error"]["code"] == "payload_too_large"
    sdk = await async_client.post(path, headers={**headers, "User-Agent": "OpenAI/Python"}, content=content())
    assert sdk.status_code == 413
    public = await async_client.post("/v1/responses", headers=headers, content=content())
    assert public.status_code == 413
    response = await async_client.post(path, headers=headers, content=content())
    assert response.status_code == 200 and "response.completed" in response.text, response.text
    assert dispatched == [True]


@pytest.mark.asyncio
async def test_aliased_responses_budget_preserves_real_proxy_authorization(app_instance, monkeypatch):
    monkeypatch.setattr(request_body_limit_module, "MAX_DECOMPRESSED_BODY_BYTES", 8)
    monkeypatch.setattr(request_body_limit_module, "MAX_DECOMPRESSED_RESPONSES_BODY_BYTES", 256)
    body = json.dumps(
        {
            "model": "gpt-5.1",
            "input": "valid body that is larger than the general ingress budget",
        }
    ).encode("utf-8")
    assert 8 < len(body) <= 256

    async with app_instance.router.lifespan_context(app_instance):
        transport = ASGITransport(app=app_instance, client=("203.0.113.11", 50001))
        async with AsyncClient(transport=transport, base_url="http://lb.example") as remote_client:
            response = await remote_client.post(
                "/backend-api/codex/v1/responses/",
                content=_ChunkedBody(body[:16], body[16:]),
                headers={"Content-Type": "application/json"},
            )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_api_key"
