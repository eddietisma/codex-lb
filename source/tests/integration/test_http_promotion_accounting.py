from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

import app.core.clients.proxy as core_proxy_module
from app.core.clients.proxy import ProxyResponseError
from app.core.types import JsonValue
from app.core.utils.sse import format_local_sse_event
from app.db.models import AccountStatus, ApiKeyUsageReservation
from app.db.session import SessionLocal
from app.dependencies import get_proxy_service_for_app
from app.modules.accounts.repository import AccountsRepository
from app.modules.proxy import api as proxy_api_module
from app.modules.proxy import service as proxy_module
from app.modules.proxy._service import observability, support
from app.modules.proxy._service.http_bridge import helpers, streaming
from app.modules.proxy.load_balancer import AccountSelection
from app.modules.usage.repository import UsageRepository
from tests.integration.test_http_responses_bridge import (
    _cleanup_http_bridge_sessions as cleanup_http_bridge_sessions,  # noqa: F401
)
from tests.integration.test_http_responses_bridge import (
    _collect_sse_events,
    _get_account,
    _import_account,
    _install_bridge_settings,
    _install_proxy_settings,
    _make_app_settings,
    _promotion_history,
)
from tests.integration.test_http_responses_bridge import (
    promotion_transport as promotion_transport,
)

pytestmark = pytest.mark.integration


async def _key(async_client, name, *, policy=None):
    settings = await async_client.put(
        "/api/settings",
        json={
            "stickyThreadsEnabled": False,
            "preferEarlierResetAccounts": False,
            "totpRequiredOnLogin": False,
            "apiKeyAuthEnabled": True,
        },
    )
    assert settings.status_code == 200, settings.text
    created = await async_client.post(
        "/api/api-keys/",
        json={
            "name": name,
            "transportPolicyOverride": policy,
            "limits": [{"limitType": "total_tokens", "limitWindow": "weekly", "maxValue": 100_000}],
        },
    )
    assert created.status_code == 200, created.text
    return created.json()


@pytest.mark.asyncio
async def test_promoted_chat_keys_isolate_connections_and_settle_usage(async_client, app_instance, promotion_transport):
    upstreams, _, _ = promotion_transport
    keys = [await _key(async_client, "first"), await _key(async_client, "second")]
    for key in [keys[0], keys[1], keys[0]]:
        response = await async_client.post(
            "/v1/chat/completions",
            json={
                "model": "gpt-5.4",
                "messages": _promotion_history(),
            },
            headers={"Authorization": f"Bearer {key['key']}"},
        )
        assert response.status_code == 200, response.text
        assert response.json()["usage"]["total_tokens"] == 26
    assert len(upstreams) == 2
    assert [len(upstream.sent_text) for upstream in upstreams] == [2, 1]
    service = get_proxy_service_for_app(app_instance)
    await service.drain_persistence_tasks(timeout_seconds=5)
    async with SessionLocal() as session:
        rows = (await session.execute(select(ApiKeyUsageReservation))).scalars().all()
        assert len(rows) == 3
        assert all(row.status != "reserved" and row.status != "settling" for row in rows)
        assert {row.api_key_id for row in rows} == {key["id"] for key in keys}


@pytest.mark.asyncio
async def test_per_key_http_override_suppresses_native_history_promotion(async_client, promotion_transport, caplog):
    upstreams, raw_calls, _ = promotion_transport
    key = await _key(async_client, "http-only", policy="always_http")
    response = await async_client.post(
        "/v1/responses",
        json={"model": "gpt-5.4", "input": _promotion_history()},
        headers={"Authorization": f"Bearer {key['key']}", "user-agent": "codex_exec/0.153.4"},
    )
    assert response.status_code == 200, response.text
    assert not upstreams
    assert raw_calls[-1]["upstream_transport"] == "http"


def _image_history(image_url, *, position=-1):
    history = _promotion_history()
    history[position] = {"role": "user", "content": [{"type": "input_image", "image_url": image_url}]}
    return history


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "first_outcome", ["completed", "interrupted", "error", "response.failed", "failover", "local", "compacted"]
)
async def test_native_large_http_replay_keeps_tool_result_on_turn_owner(
    async_client, app_instance, promotion_transport, monkeypatch, first_outcome
):
    upstreams, _, dashboard = promotion_transport
    dashboard.http_downstream_transport_policy = "always_websocket"
    monkeypatch.setattr(core_proxy_module, "MAX_SSE_EVENT_BYTES", 3 * 1024 * 1024)
    owner = await _get_account(await _import_account(async_client, "acc_owner", "owner@example.com"))
    other = await _get_account(await _import_account(async_client, "acc_other", "other@example.com"))
    keys = [await _key(async_client, name) for name in ("owner", "unrelated")]
    calls = []
    failover = first_outcome == "failover"
    early_error = first_outcome in {"error", "response.failed", "local"}

    async def select_account(self, *args, **kwargs):
        if failover and not calls:
            account = other
        elif calls and calls[-1] == owner.chatgpt_account_id:
            assert kwargs["fallback_on_preferred_account_unavailable"] is False
            assert kwargs["preferred_account_is_continuity_owner"] is True
            account = owner if kwargs["preferred_account_id"] == owner.id else other
        else:
            account = owner
        return AccountSelection(account=account, error_message=None, error_code=None)

    async def raw(payload, headers, access_token, account_id, **kwargs):
        assert kwargs["upstream_stream_transport_override"] == "http"
        assert "x-codex-turn-state" not in headers
        if first_outcome != "compacted" or not calls:
            assert image in json.dumps(payload.to_payload())
        calls.append(account_id)
        if len(calls) == 1 and (early_error or failover):
            code = "usage_limit_reached" if failover else "audio_processing_unavailable"
            error: dict[str, JsonValue] = {"code": code, "type": "server_error", "message": "Please try again."}
            frame: dict[str, JsonValue]
            if first_outcome == "error":
                frame = {"type": "error", "code": code, "message": error["message"]}
            else:
                frame = {"type": "response.failed", "response": {"status": "failed", "error": error}}
            yield format_local_sse_event(frame) if first_outcome == "local" else "data: " + json.dumps(frame) + "\n\n"
            return
        response = {"id": f"resp_http_{len(calls)}", "object": "response", "status": "in_progress", "output": []}
        yield "data: " + json.dumps({"type": "response.created", "response": response}) + "\n\n"
        if first_outcome == "interrupted" and len(calls) == 1:
            return
        response["status"] = "completed"
        yield "data: " + json.dumps({"type": "response.completed", "response": response}) + "\n\n"

    monkeypatch.setattr(proxy_module.ProxyService, "_select_account_with_budget", select_account)
    monkeypatch.setattr(proxy_module, "core_stream_responses", raw)
    path = "/backend-api/codex/responses"
    headers = {"user-agent": "codex_exec/0.180.0", "Authorization": f"Bearer {keys[0]['key']}"}
    image = "data:image/png;base64," + "AAAA" * 262144
    history = _image_history(image)
    if early_error:
        history.append({"type": "reasoning", "summary": [], "encrypted_content": "account-bound"})
    body = {"model": "gpt-5.4", "instructions": "test", "input": history, "stream": True}
    # A missing terminal aborts the native SSE body after the headers and
    # response.created are visible. Observe what reached the actual client.
    transport = ASGITransport(app=app_instance, raise_app_exceptions=first_outcome != "interrupted")
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        first = await client.post(path, headers=headers, json=body)
    assert first.status_code == 200, first.text
    if early_error:
        assert "audio_processing_unavailable" in first.text and "response.created" not in first.text
    else:
        assert "response.created" in first.text
        assert ("response.completed" in first.text) == (first_outcome != "interrupted")
    headers["x-codex-turn-state"] = first.headers["x-codex-turn-state"]
    if first_outcome == "compacted":
        history[:] = _promotion_history("Shorter history after compaction")
    if not early_error:
        history.extend(
            [
                {"type": "reasoning", "summary": [], "encrypted_content": "account-bound"},
                {"type": "function_call", "name": "inspect", "call_id": "call_1", "arguments": "{}"},
                {"type": "function_call_output", "call_id": "call_1", "output": "done"},
            ]
        )
    second = await async_client.post(path, headers=headers, json=body)
    if first_outcome == "local":
        assert second.status_code == 502 and second.json()["error"]["code"] == "previous_response_owner_unavailable"
        assert calls == [owner.chatgpt_account_id]
        return
    assert second.status_code == 200 and "response.completed" in second.text, second.text
    assert second.headers["x-codex-turn-state"] == first.headers["x-codex-turn-state"]
    headers["Authorization"] = f"Bearer {keys[1]['key']}"
    unrelated = await async_client.post(path, headers=headers, json=body)
    assert unrelated.status_code == 502, unrelated.text
    assert unrelated.json()["error"]["code"] == "previous_response_owner_unavailable"
    headers["Authorization"] = f"Bearer {keys[0]['key']}"
    await get_proxy_service_for_app(app_instance)._pin_file_account("file_other", other.id)
    history.append({"role": "user", "content": [{"type": "input_file", "file_id": "file_other"}]})
    conflict = await async_client.post(path, headers=headers, json=body)
    assert conflict.status_code == 502, conflict.text
    assert conflict.json()["error"]["code"] == "continuity_owner_conflict"
    assert calls == ([other.chatgpt_account_id] if failover else []) + [owner.chatgpt_account_id] * 2
    assert not upstreams


@pytest.mark.asyncio
@pytest.mark.parametrize("cause", ["quota", "committed", "paused", "stale", "reset", "partial", "missing"])
async def test_native_http_turn_owner_quota_stops_retries(async_client, monkeypatch, cause):
    _install_bridge_settings(monkeypatch, enabled=True)
    monkeypatch.setattr(core_proxy_module, "MAX_SSE_EVENT_BYTES", 3 * 1024 * 1024)
    owner = await _import_account(async_client, "acc_pinned", "pinned@example.com")
    key = await _key(async_client, "turn-quota")
    calls = []

    async def stream(payload, headers, access_token, account_id, **kwargs):
        calls.append(account_id)
        assert "x-codex-turn-state" not in headers
        yield 'data: {"type":"response.completed","response":{"id":"resp_first","status":"completed","output":[]}}\n\n'

    monkeypatch.setattr(proxy_module, "core_stream_responses", stream)
    path = "/backend-api/codex/responses"
    headers = {"user-agent": "codex_exec/0.180.0", "Authorization": f"Bearer {key['key']}"}
    history = _image_history("data:image/png;base64," + "AAAA" * 262144)
    body = {"model": "gpt-5.4", "instructions": "test", "input": history, "stream": True}
    first = await async_client.post(path, headers=headers, json=body)
    assert first.status_code == 200 and "response.completed" in first.text, first.text
    await _import_account(async_client, "acc_backup", "backup@example.com")
    now = datetime.now(tz=timezone.utc)
    future = int(now.timestamp()) + 604800
    async with SessionLocal() as session:
        await AccountsRepository(session).update_status(
            owner,
            AccountStatus.PAUSED if cause == "paused" else AccountStatus.RATE_LIMITED,
            reset_at=future,
            blocked_at=int(now.timestamp()),
        )
        if cause != "missing":
            await UsageRepository(session).add_entry(
                account_id=owner,
                window="secondary",
                window_minutes=10080,
                used_percent=90 if cause == "partial" else 100,
                recorded_at=(now - timedelta(days=1) if cause == "stale" else now).replace(tzinfo=None),
                reset_at=int(now.timestamp()) - 1 if cause == "reset" else future,
            )
    history.append({"type": "reasoning", "summary": [], "encrypted_content": "account-bound"})
    marker = first.headers["x-codex-turn-state"]
    if cause == "committed":
        monkeypatch.setattr(proxy_api_module, "_HTTP_BRIDGE_STARTUP_ERROR_PROBE_SECONDS", 0.0)
        monkeypatch.setattr(proxy_api_module, "_CAPACITY_STARTUP_SIGNAL_DISCOVERY_SECONDS", 0.0)
    response = await async_client.post(path, headers={**headers, "x-codex-turn-state": marker}, json=body)
    assert calls == ["acc_pinned"]
    if cause == "committed":
        assert response.status_code == 200 and "response.failed" in response.text
        assert "invalid_prompt" in response.text and "new message" in response.text
        return
    if cause != "quota":
        assert response.status_code == 502 and response.json()["error"]["code"] == "previous_response_owner_unavailable"
        return
    assert response.status_code == 400, response.text
    assert response.json()["error"]["code"] == "invalid_prompt"
    assert "new message" in response.json()["error"]["message"]
    history.append({"role": "user", "content": "continue"})
    fresh = await async_client.post(path, headers=headers, json=body)
    assert fresh.status_code == 200 and "response.completed" in fresh.text
    assert fresh.headers["x-codex-turn-state"] != marker
    assert calls == ["acc_pinned", "acc_backup"]


@pytest.mark.asyncio
async def test_promoted_oversized_payload_bypass_is_counted_and_pins_http(
    async_client, promotion_transport, monkeypatch
):
    upstreams, raw_calls, _ = promotion_transport
    routing_counter = Mock()
    monkeypatch.setattr(observability, "http_bridge_routing_total", routing_counter)
    # The payload bypass compares against the fixed upstream frame budget
    # (MAX_SSE_EVENT_BYTES - 2 MiB headroom, floored at 1 MiB): shrink it so
    # a 1 MiB + 1 history trips the bypass.
    monkeypatch.setattr(core_proxy_module, "MAX_SSE_EVENT_BYTES", 3 * 1024 * 1024)
    history = _promotion_history("x" * (1024 * 1024 + 1))
    response = await async_client.post("/v1/responses", json={"model": "gpt-5.4", "input": history})
    assert response.status_code == 200, response.text
    assert not upstreams
    assert raw_calls[-1]["upstream_transport"] == "http"
    routing_counter.labels.assert_any_call(stage="admission", reason="smart_history")
    routing_counter.labels.assert_any_call(stage="bypass", reason="payload_size")


@pytest.mark.asyncio
async def test_promoted_image_bypass_is_counted_without_pinning_http(async_client, promotion_transport, monkeypatch):
    # Regression for #2363: the image bypass frees bridge pending slots, and it
    # must keep doing that, but an inline ``data:`` image below the frame budget
    # must no longer drag the request onto the upstream HTTP transport. Since
    # allow-bounded-inline-images-on-bridge the blanket bypass is the documented
    # explicit-false ROLLBACK path (the default admits inline images onto the
    # bridge), so pin it here to keep exercising the bypass observability.
    upstreams, raw_calls, dashboard = promotion_transport
    _install_proxy_settings(
        monkeypatch,
        app_settings=_make_app_settings(enabled=True, inline_images_enabled=False),
        dashboard_settings=dashboard,
    )
    routing_counter = Mock()
    monkeypatch.setattr(observability, "http_bridge_routing_total", routing_counter)
    history = _image_history("data:image/png;base64,aGVsbG8=")
    response = await async_client.post("/v1/responses", json={"model": "gpt-5.4", "input": history})
    assert response.status_code == 200, response.text
    assert not upstreams
    assert raw_calls[-1]["upstream_transport"] == "auto"
    routing_counter.labels.assert_any_call(stage="admission", reason="smart_history")
    routing_counter.labels.assert_any_call(stage="bypass", reason="image")


@pytest.mark.asyncio
@pytest.mark.parametrize("path", ["/v1/responses", "/backend-api/codex/responses"])
async def test_same_inline_png_bypasses_current_turn_and_is_bridged_on_replay(
    async_client, promotion_transport, monkeypatch, path
):
    upstreams, raw_calls, dashboard = promotion_transport
    # Under allow-bounded-inline-images-on-bridge (default ON), bounded inline
    # images ride the bridge; pin inline_images_enabled=False to verify the
    # turn-aware bypass rollback contract (#2503).
    _install_proxy_settings(
        monkeypatch,
        app_settings=_make_app_settings(enabled=True, inline_images_enabled=False),
        dashboard_settings=dashboard,
    )
    raw_stream = proxy_module.core_stream_responses
    direct_inputs = []

    async def capture_direct(payload, *args, **kwargs):
        direct_inputs.append(payload.input)
        async for event in raw_stream(payload, *args, **kwargs):
            yield event

    monkeypatch.setattr(proxy_module, "core_stream_responses", capture_direct)
    # Valid 64×64 RGB PNG with a solid red fill.
    image_url = (
        "data:image/png;base64,"
        "iVBORw0KGgoAAAANSUhEUgAAAEAAAABACAIAAAAlC+aJAAAAb0lEQVR4nO3PAQkAAAyEwO9feoshgnABdLep8QUNyPEFDcjxBQ3I8QUN"
        "yPEFDcjxBQ3I8QUNyPEFDcjxBQ3I8QUNyPEFDcjxBQ3I8QUNyPEFDcjxBQ3I8QUNyPEFDcjxBQ3I8QUNyPEFDcjxBQ3IPanc8OLDQitx"
        "AAAAAElFTkSuQmCC"
    )
    history = _image_history(image_url)
    body = {"model": "gpt-5.4", "stream": True, "input": history}

    current = await _collect_sse_events(async_client, path, json_body=body)
    assert current[-1]["type"] == "response.completed"
    assert current[-1]["response"]["id"] == "resp_raw"
    assert len(raw_calls) == 1
    assert raw_calls[0]["upstream_transport"] == "auto"
    assert direct_inputs[0][-1] == history[-1]
    assert upstreams == []

    replay_input = [*history, {"role": "assistant", "content": "OK"}, {"role": "user", "content": "Next"}]
    replay = await _collect_sse_events(async_client, path, json_body={**body, "input": replay_input})
    assert replay[-1]["type"] == "response.completed"
    assert replay[-1]["response"]["id"].startswith("resp_promoted_")
    assert len(raw_calls) == 1
    assert len(upstreams) == 1
    assert len(upstreams[0].sent_text) == 1
    frame = json.loads(upstreams[0].sent_text[0])
    assert frame["type"] == "response.create"
    assert frame["input"][len(history) - 1] == history[-1]


@pytest.mark.asyncio
async def test_historical_image_does_not_pin_later_turns_to_http(async_client, promotion_transport):
    # The reported production shape: Codex keeps earlier screenshots in the
    # input, so before #2363 one historical image pinned every later turn of the
    # thread to the degraded upstream HTTP path. Under the default-on
    # inline-image contract the valid inline image now rides the bridge
    # websocket itself - the strongest form of "not pinned to HTTP".
    upstreams, raw_calls, _ = promotion_transport
    history = _image_history("data:image/png;base64,aGVsbG8=", position=0)
    response = await async_client.post("/v1/responses", json={"model": "gpt-5.4", "input": history})
    assert response.status_code == 200, response.text
    assert len(upstreams) == 1
    assert upstreams[0].sent_text, "the inline-image turn must be served by the bridge websocket"
    assert json.loads(upstreams[0].sent_text[0])["input"][0] == history[0]
    assert raw_calls == []


@pytest.mark.asyncio
async def test_replayed_history_inline_image_stays_on_http_bridge(async_client, promotion_transport, monkeypatch):
    upstreams, raw_calls, _ = promotion_transport
    routing_counter = Mock()
    monkeypatch.setattr(observability, "http_bridge_routing_total", routing_counter)
    history = [
        {"role": "user", "content": "take a screenshot"},
        {"type": "function_call", "name": "screenshot", "call_id": "call_shot", "arguments": "{}"},
        {
            "type": "function_call_output",
            "call_id": "call_shot",
            "output": [{"type": "input_image", "image_url": "data:image/png;base64,aGVsbG8="}],
        },
        {"role": "assistant", "content": "screenshot received"},
        {"role": "user", "content": "continue"},
    ]
    response = await async_client.post("/v1/responses", json={"model": "gpt-5.4", "input": history})
    assert response.status_code == 200, response.text
    assert not raw_calls
    assert len(upstreams) == 1
    sent = json.loads(upstreams[0].sent_text[0])
    assert sent["type"] == "response.create"
    assert sent["input"][2] == history[2]
    assert not any(
        call.kwargs == {"stage": "bypass", "reason": "image"} for call in routing_counter.labels.call_args_list
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("tool_output", [False, True])
async def test_current_turn_image_still_bypasses_http_bridge(
    async_client, promotion_transport, monkeypatch, tool_output
):
    upstreams, raw_calls, dashboard = promotion_transport
    _install_proxy_settings(
        monkeypatch,
        app_settings=_make_app_settings(enabled=True, inline_images_enabled=False),
        dashboard_settings=dashboard,
    )
    history = _image_history("data:image/png;base64,aGVsbG8=")
    if tool_output:
        history[-1:] = [
            {"type": "function_call", "name": "screenshot", "call_id": "call_shot", "arguments": "{}"},
            {"type": "function_call_output", "call_id": "call_shot", "output": history[-1]["content"]},
        ]
    response = await async_client.post("/v1/responses", json={"model": "gpt-5.4", "input": history})
    assert response.status_code == 200, response.text
    assert not upstreams
    assert raw_calls


@pytest.mark.asyncio
@pytest.mark.parametrize("historical", [False, True])
async def test_external_image_url_bypasses_http_bridge_even_in_history(async_client, promotion_transport, historical):
    upstreams, raw_calls, _ = promotion_transport
    image = {"type": "input_image", "image_url": "HtTpS://example.com/shot.png"}
    history = _promotion_history()
    output = {"type": "function_call_output", "call_id": "call_shot", "output": [{"nested": [image]}]}
    if historical:
        history.insert(1, output)
    else:
        history[-1] = output
    response = await async_client.post("/v1/responses", json={"model": "gpt-5.4", "input": history})
    assert response.status_code == 200, response.text
    assert not upstreams
    assert raw_calls[-1]["upstream_transport"] == "http"


@pytest.mark.asyncio
async def test_image_generation_tool_still_bypasses_http_bridge(async_client, promotion_transport):
    upstreams, raw_calls, _ = promotion_transport
    response = await async_client.post(
        "/v1/responses",
        json={
            "model": "gpt-5.4",
            "input": _promotion_history(),
            "tools": [{"type": "image_generation"}],
        },
    )
    assert response.status_code == 200, response.text
    assert not upstreams
    assert raw_calls


@pytest.mark.asyncio
@pytest.mark.parametrize("position", [0, -1], ids=["replayed", "current"])
async def test_oversized_image_request_still_pins_http(async_client, promotion_transport, monkeypatch, position):
    upstreams, raw_calls, dashboard = promotion_transport
    routing_counter = Mock()
    monkeypatch.setattr(observability, "http_bridge_routing_total", routing_counter)
    monkeypatch.setattr(core_proxy_module, "MAX_SSE_EVENT_BYTES", 3 * 1024 * 1024)
    # Pin the websocket explicitly so the size clause of the narrowed predicate
    # is the only thing that can still produce "http" here: an explicit pin
    # short-circuits _resolve_stream_transport before its own frame-budget gate,
    # which would otherwise satisfy this assertion on its own. This is also the
    # configuration the residual pin exists for, since that short-circuit is what
    # would turn an oversized image payload into a local 400 payload_too_large.
    dashboard.upstream_stream_transport = "websocket"
    history = _image_history("data:image/png;base64," + "A" * (1024 * 1024 + 1), position=position)
    response = await async_client.post("/v1/responses", json={"model": "gpt-5.4", "input": history})
    assert response.status_code == 200, response.text
    assert not upstreams
    assert len(raw_calls) == 1
    assert raw_calls[0]["upstream_transport"] == "http"
    # The size gate runs first and already disables the bridge, so only
    # ``payload_size`` is counted; the image gate is skipped, as it is today for
    # every oversized image request.
    bypass_reasons = [
        call.kwargs["reason"] for call in routing_counter.labels.call_args_list if call.kwargs["stage"] == "bypass"
    ]
    assert bypass_reasons == ["payload_size"]


@pytest.mark.asyncio
async def test_external_image_url_request_still_pins_http(async_client, promotion_transport):
    # An external URL survives when ``_inline_content_images`` cannot fetch it,
    # and the upstream websocket does not accept one, so this shape keeps the pin.
    upstreams, raw_calls, _ = promotion_transport
    history = _image_history("https://example.com/shot.png")
    response = await async_client.post("/v1/responses", json={"model": "gpt-5.4", "input": history})
    assert response.status_code == 200, response.text
    assert not upstreams
    assert raw_calls[-1]["upstream_transport"] == "http"


@pytest.mark.asyncio
async def test_external_image_url_inside_a_tool_output_still_pins_http(async_client, promotion_transport):
    # A ``function_call_output`` output array is a routine Codex tool-result
    # shape, and the URL inliner never walks into it, so an external URL there
    # is still external at the upstream. It has to keep the pin even though it
    # is deeper than the shapes ``_count_external_image_urls`` visits.
    upstreams, raw_calls, _ = promotion_transport
    history = _promotion_history()
    history[-1] = {
        "type": "function_call_output",
        "call_id": "call_shot",
        "output": [{"type": "input_image", "image_url": "https://example.com/shot.png"}],
    }
    response = await async_client.post("/v1/responses", json={"model": "gpt-5.4", "input": history})
    assert response.status_code == 200, response.text
    assert not upstreams
    assert raw_calls[-1]["upstream_transport"] == "http"


@pytest.mark.asyncio
async def test_external_image_url_pins_http_under_an_explicit_websocket_override(async_client, promotion_transport):
    # The residual pin is deliberately evaluated ahead of an explicit websocket
    # override: the override short-circuits the transport resolver, so without
    # the pin the upstream WebSocket would be handed a URL it does not accept.
    upstreams, raw_calls, dashboard = promotion_transport
    dashboard.upstream_stream_transport = "websocket"
    history = _image_history("https://example.com/shot.png")
    response = await async_client.post("/v1/responses", json={"model": "gpt-5.4", "input": history})
    assert response.status_code == 200, response.text
    assert not upstreams
    assert raw_calls[-1]["upstream_transport"] == "http"


@pytest.mark.asyncio
@pytest.mark.parametrize("scheme", ["https", "HTTPS", "HtTp"])
async def test_external_image_url_scheme_match_is_case_insensitive(async_client, promotion_transport, scheme):
    # URL schemes are case-insensitive, and this is the fail-safe direction:
    # missing one sends a raw external URL to a websocket that accepts only
    # ``data:``.
    upstreams, raw_calls, _ = promotion_transport
    history = _image_history(f"{scheme}://example.com/shot.png")
    response = await async_client.post("/v1/responses", json={"model": "gpt-5.4", "input": history})
    assert response.status_code == 200, response.text
    assert not upstreams
    assert raw_calls[-1]["upstream_transport"] == "http"


@pytest.mark.asyncio
async def test_inline_image_inside_a_tool_output_does_not_pin_http(async_client, promotion_transport):
    # The counterpart that makes the clause above narrow rather than a
    # reinstatement of the old blanket pin: an inline image nested just as
    # deeply is carried by the websocket unchanged, so it must not pin. Under
    # the default-on inline-image contract the tool-output-nested image is
    # admitted onto the bridge websocket (no raw path, no HTTP pin).
    upstreams, raw_calls, _ = promotion_transport
    history = _promotion_history()
    history[-1] = {
        "type": "function_call_output",
        "call_id": "call_shot",
        "output": [{"type": "input_image", "image_url": "data:image/png;base64,aGVsbG8="}],
    }
    response = await async_client.post("/v1/responses", json={"model": "gpt-5.4", "input": history})
    assert response.status_code == 200, response.text
    assert len(upstreams) == 1
    assert len(upstreams[0].sent_text) == 1
    frame = json.loads(upstreams[0].sent_text[0])
    assert frame["type"] == "response.create"
    assert frame["input"][-1] == history[-1]
    assert raw_calls == []


@pytest.mark.asyncio
async def test_promotion_counts_reuse_separately_from_admission(async_client, promotion_transport, monkeypatch):
    routing_counter, connection_counter = Mock(), Mock()
    monkeypatch.setattr(observability, "http_bridge_routing_total", routing_counter)
    monkeypatch.setattr(helpers, "http_bridge_connections_total", connection_counter)
    for _ in range(2):
        response = await async_client.post("/v1/responses", json={"model": "gpt-5.4", "input": _promotion_history()})
        assert response.status_code == 200, response.text
    assert routing_counter.labels.call_count == 2
    connection_counter.labels.assert_any_call(event="create")
    connection_counter.labels.assert_any_call(event="reuse")


@pytest.mark.asyncio
@pytest.mark.parametrize("gate", ["disabled", "image_generation", "recent_failure"])
async def test_http_bridge_outage_counts_only_the_gate_that_disables_bridge(
    async_client, promotion_transport, monkeypatch, gate
):
    upstreams, raw_calls, _ = promotion_transport
    routing_counter = Mock()
    monkeypatch.setattr(observability, "http_bridge_routing_total", routing_counter)
    # Model an outage observed after API admission, at the service bypass gates.
    monkeypatch.setattr(streaming, "upstream_websocket_transport_recently_failed", lambda: True)
    body = {"model": "gpt-5.4", "input": _promotion_history()}
    if gate == "disabled":
        app_settings = _make_app_settings(enabled=False)
        monkeypatch.setattr(proxy_module, "get_settings", lambda: app_settings)
    elif gate == "image_generation":
        body["tools"] = [{"type": "image_generation"}]

    response = await async_client.post("/v1/responses", json=body)

    assert response.status_code == 200, response.text
    assert not upstreams
    assert raw_calls[-1]["upstream_transport"] == "http"
    bypass_reasons = [
        call.kwargs["reason"] for call in routing_counter.labels.call_args_list if call.kwargs["stage"] == "bypass"
    ]
    expected = {"disabled": [], "image_generation": ["image"], "recent_failure": ["recent_ws_failure"]}
    assert bypass_reasons == expected[gate]


@pytest.mark.asyncio
@pytest.mark.parametrize("cursor", [False, True])
async def test_chat_bridge_predispatch_error_releases_limited_key(
    async_client, app_instance, promotion_transport, monkeypatch, cursor
):
    key = await _key(async_client, "failed")

    async def reject(*args, **kwargs):
        raise ProxyResponseError(
            400,
            {
                "error": {
                    "code": "context_length_exceeded" if cursor else "invalid_request_error",
                    "type": "invalid_request_error",
                    "message": "rejected before dispatch",
                }
            },
        )

    monkeypatch.setattr(proxy_module, "connect_responses_websocket", reject)
    response = await async_client.post(
        "/v1/chat/completions",
        json={
            "model": "gpt-5.4",
            "messages": _promotion_history(),
        },
        headers={"Authorization": f"Bearer {key['key']}", "User-Agent": "Cursor" if cursor else "test"},
    )
    assert response.status_code == (200 if cursor else 400), response.text
    if not cursor:
        assert response.json()["error"]["code"] == "invalid_request_error"
    await get_proxy_service_for_app(app_instance).drain_persistence_tasks(timeout_seconds=5)
    async with SessionLocal() as session:
        rows = (await session.execute(select(ApiKeyUsageReservation))).scalars().all()
        assert len(rows) == 1
        assert rows[0].status == "released"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("handoff", "expected_status"),
    [("dispatched", "reserved"), ("rejected", "released"), ("settlement_owned", "reserved")],
)
async def test_chat_bridge_error_respects_reservation_handoff(
    async_client, app_instance, promotion_transport, monkeypatch, handoff, expected_status
):
    key = await _key(async_client, "forwarded")

    async def forwarded_error(*args, **kwargs):
        support._signal_propagated_responses_owner_forward_dispatched()
        if handoff == "rejected":
            support._signal_propagated_responses_owner_forward_rejected()
        elif handoff == "settlement_owned":
            support._signal_propagated_responses_service_cleanup_ready()
        raise ProxyResponseError(502, {"error": {"code": "upstream_unavailable", "message": "owner connection closed"}})
        yield  # pragma: no cover -- preserve async iterator contract

    monkeypatch.setattr(get_proxy_service_for_app(app_instance), "stream_http_responses", forwarded_error)
    response = await async_client.post(
        "/v1/chat/completions",
        json={"model": "gpt-5.4", "messages": _promotion_history()},
        headers={"Authorization": f"Bearer {key['key']}"},
    )
    assert response.status_code == 502, response.text
    await get_proxy_service_for_app(app_instance).drain_persistence_tasks(timeout_seconds=5)
    async with SessionLocal() as session:
        rows = (await session.execute(select(ApiKeyUsageReservation))).scalars().all()
        assert len(rows) == 1
        # Ambiguous dispatch and accepted ownership remain the remote service's
        # responsibility; only definitive rejection permits origin release.
        assert rows[0].status == expected_status
