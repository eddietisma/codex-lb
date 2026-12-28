from __future__ import annotations

import logging

from anyio import CapacityLimiter, WouldBlock
from fastapi import FastAPI
from starlette._utils import get_route_path
from starlette.datastructures import Headers
from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.auth.dependencies import validate_required_proxy_api_key_authorization
from app.core.clients.proxy import _is_native_codex_request
from app.core.errors import SCIM_CONTENT_TYPE, dashboard_error, openai_error, scim_error
from app.core.exceptions import ProxyAuthError
from app.core.ingress_limits import (
    CODEX_RESPONSES_SIZE_RECOVERY_GUIDANCE,
    MAX_CONCURRENT_LARGE_NATIVE_RESPONSES_BODIES,
    MAX_DECOMPRESSED_BODY_BYTES,
    MAX_DECOMPRESSED_NATIVE_RESPONSES_BODY_BYTES,
    MAX_DECOMPRESSED_RESPONSES_BODY_BYTES,
)
from app.core.middleware.multipart_content_encoding import (
    is_route_owned_multipart_operation,
    multipart_content_encoding_gate_was_applied,
)
from app.core.runtime_logging import log_error_response

REQUEST_BODY_TOO_LARGE_MESSAGE = "Request body exceeds the maximum allowed size"

_RESPONSES_INGRESS_PATHS = frozenset(
    {
        "/backend-api/codex/responses",
        "/v1/responses",
    }
)
_NATIVE_RESPONSES_PATH = "/backend-api/codex/responses"
_OPENAI_INGRESS_PATH_PREFIXES = (
    "/api/codex",
    "/backend-api",
    "/internal/bridge",
    "/v1",
)
_REQUEST_BODY_TOO_LARGE_STATE = "_codex_lb_request_body_too_large"
_LARGE_NATIVE_BODY_STATE = "_codex_lb_large_native_body"

logger = logging.getLogger(__name__)


class _RequestBodyTooLarge(Exception):
    pass


class LargeNativeResponsesBodyBusy(HTTPException):
    def __init__(self) -> None:
        super().__init__(503, "All large CodexLB replay slots are busy. Retry shortly.")


class LargeNativeResponsesBodyAdmission:
    def __init__(self, limiter: CapacityLimiter, base_limit: int) -> None:
        self._limiter = limiter
        self.base_limit = base_limit
        self.acquired = False
        self._verified: bool | None = None

    async def has_verified_key(self, headers: Headers) -> bool:
        # A native user agent alone cannot authorize an uncapped allocation.
        # Endpoint authorization still runs independently after body parsing.
        if self._verified is None:
            values = headers.getlist("authorization")
            if len(values) != 1:
                return False
            try:
                await validate_required_proxy_api_key_authorization(values[0])
            except ProxyAuthError:
                self._verified = False
            else:
                self._verified = True
        return self._verified

    def require(self, size: int) -> None:
        if size <= self.base_limit or self.acquired:
            return
        try:
            self._limiter.acquire_on_behalf_of_nowait(self)
        except WouldBlock:
            raise LargeNativeResponsesBodyBusy() from None
        self.acquired = True

    def release(self) -> None:
        if self.acquired:
            self._limiter.release_on_behalf_of(self)


def large_native_responses_body_admission(scope: Scope) -> LargeNativeResponsesBodyAdmission | None:
    return scope.get("state", {}).get(_LARGE_NATIVE_BODY_STATE)


def request_body_limit_for_scope(scope: Scope) -> int:
    if large_native_responses_body_admission(scope) is not None:
        return MAX_DECOMPRESSED_NATIVE_RESPONSES_BODY_BYTES
    return request_body_limit_for_path(get_route_path(scope))


def request_body_limit_for_path(path: str) -> int:
    if path.rstrip("/") in _RESPONSES_INGRESS_PATHS:
        return max(MAX_DECOMPRESSED_BODY_BYTES, MAX_DECOMPRESSED_RESPONSES_BODY_BYTES)
    return MAX_DECOMPRESSED_BODY_BYTES


def _path_belongs_to(path: str, prefix: str) -> bool:
    return path == prefix or path.startswith(f"{prefix}/")


def _uses_openai_ingress_errors(path: str) -> bool:
    return any(_path_belongs_to(path, prefix) for prefix in _OPENAI_INGRESS_PATH_PREFIXES)


def _uses_scim_ingress_errors(path: str) -> bool:
    """``/scim`` answers RFC 7644's envelope even before routing.

    The ingress guard runs ahead of the router, so a refusal here would
    otherwise be the dashboard's shape on a surface no dashboard client reads.
    """

    return _path_belongs_to(path, "/scim")


def request_ingress_error_response(
    request: Request,
    *,
    status_code: int,
    code: str,
    message: str,
) -> JSONResponse:
    path = get_route_path(request.scope)
    if (
        status_code == 413
        and code == "payload_too_large"
        and path.rstrip("/") == _NATIVE_RESPONSES_PATH
        and _is_native_codex_request(request.headers)
    ):
        # Codex retries 413 as a stream failure, resending the identical body.
        status_code = 400
        limit = request_body_limit_for_scope(request.scope)
        message = (
            f"This conversation exceeds the CodexLB request limit of {limit} bytes. "
            f"{CODEX_RESPONSES_SIZE_RECOVERY_GUIDANCE}"
        )
    uses_openai_errors = _uses_openai_ingress_errors(path)
    uses_scim_errors = _uses_scim_ingress_errors(path)
    response_code = "invalid_request_error" if uses_openai_errors and code == "invalid_request" else code
    category = "dashboard_error_response"
    if uses_openai_errors:
        category = "openai_error_response"
    elif uses_scim_errors:
        category = "scim_error_response"
    log_error_response(
        logger,
        request,
        status_code,
        response_code,
        message,
        category=category,
    )
    if uses_scim_errors:
        return JSONResponse(
            status_code=status_code,
            content=scim_error(status_code, message),
            media_type=SCIM_CONTENT_TYPE,
        )
    if uses_openai_errors:
        return JSONResponse(
            status_code=status_code,
            content=openai_error(
                response_code,
                message,
                error_type="server_error" if status_code >= 500 else "invalid_request_error",
            ),
        )
    return JSONResponse(
        status_code=status_code,
        content=dashboard_error(response_code, message),
    )


def request_body_limit_was_exceeded(request: Request) -> bool:
    return getattr(request.state, _REQUEST_BODY_TOO_LARGE_STATE, False) is True


def large_native_responses_busy_response(request: Request, exc: LargeNativeResponsesBodyBusy) -> JSONResponse:
    return request_ingress_error_response(request, status_code=503, code="proxy_overloaded", message=exc.detail)


def _mark_request_body_limit_exceeded(scope: Scope) -> None:
    state = scope.setdefault("state", {})
    state[_REQUEST_BODY_TOO_LARGE_STATE] = True


def _is_unencoded_multipart(headers: Headers) -> bool:
    content_type = headers.get("content-type", "")
    media_type = content_type.partition(";")[0].strip().lower()
    return media_type == "multipart/form-data" and headers.get("content-encoding") is None


def _declared_content_length(headers: Headers) -> int | None:
    value = headers.get("content-length")
    if value is None:
        return None
    try:
        parsed = int(value)
    except ValueError:
        return None
    return parsed if parsed >= 0 else None


class RequestBodyLimitMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app
        self._large_native_body_slots = CapacityLimiter(MAX_CONCURRENT_LARGE_NATIVE_RESPONSES_BODIES)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = Headers(scope=scope)
        route_owned_multipart = is_route_owned_multipart_operation(scope) and _is_unencoded_multipart(headers)
        if multipart_content_encoding_gate_was_applied(scope) or route_owned_multipart:
            await self.app(scope, receive, send)
            return

        path = get_route_path(scope)
        limit = request_body_limit_for_path(path)
        large_body = None
        if (
            scope["method"] == "POST"
            and path.rstrip("/") == _NATIVE_RESPONSES_PATH
            and _is_native_codex_request(headers)
        ):
            large_body = LargeNativeResponsesBodyAdmission(self._large_native_body_slots, limit)
            scope.setdefault("state", {})[_LARGE_NATIVE_BODY_STATE] = large_body
            limit = request_body_limit_for_scope(scope)
        declared_length = _declared_content_length(headers)

        async def verified_native_replay() -> bool:
            return large_body is not None and await large_body.has_verified_key(headers)

        if declared_length is not None and declared_length > limit and not await verified_native_replay():
            response = request_ingress_error_response(
                Request(scope),
                status_code=413,
                code="payload_too_large",
                message=REQUEST_BODY_TOO_LARGE_MESSAGE,
            )
            await response(scope, receive, send)
            return

        received = 0
        response_started = False

        async def limited_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit and not await verified_native_replay():
                    _mark_request_body_limit_exceeded(scope)
                    raise _RequestBodyTooLarge
                if large_body is not None:
                    large_body.require(received)
            return message

        async def tracked_send(message: Message) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            if large_body is not None and declared_length is not None:
                large_body.require(declared_length)
            await self.app(scope, limited_receive, tracked_send)
        except _RequestBodyTooLarge:
            if response_started:
                raise
            response = request_ingress_error_response(
                Request(scope),
                status_code=413,
                code="payload_too_large",
                message=REQUEST_BODY_TOO_LARGE_MESSAGE,
            )
            await response(scope, receive, send)
        except LargeNativeResponsesBodyBusy as exc:
            if response_started:
                raise
            response = large_native_responses_busy_response(Request(scope), exc)
            await response(scope, receive, send)
        finally:
            if large_body is not None:
                large_body.release()


def add_request_body_limit_middleware(app: FastAPI) -> None:
    app.add_middleware(RequestBodyLimitMiddleware)
