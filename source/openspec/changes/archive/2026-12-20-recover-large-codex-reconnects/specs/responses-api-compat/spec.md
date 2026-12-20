## ADDED Requirements

### Requirement: Native Codex advertises a WebSocket send budget

The native Responses WebSocket handshake MUST advertise the smaller of the downstream protocol limit and the upstream WebSocket create budget using `x-codex-websocket-max-message-bytes`. The proxy MUST omit this hint for requests requiring a WebSocket-only capability header.

#### Scenario: An image-heavy resend exceeds the advertised size
- **WHEN** a Codex client that honors the handshake hint sends a complete history above the advertised budget
- **THEN** the client can switch to HTTP before sending the oversized WebSocket message
- **AND** eligible HTTP requests within local ingress limits retain their image input on the upstream HTTP transport

### Requirement: Native Codex reconnect preserves image history

The native Responses WebSocket MUST NOT use historical slimming on Codex requests that embed inline images, including images in tool output. It MAY send a verified continuation suffix. If the upstream rejects the anchor before response creation and the complete replay cannot fit, the proxy MUST return a terminal size error with recovery guidance.

#### Scenario: Oversized fresh replay after reconnect
- **GIVEN** a native Codex client resends an image history larger than the upstream WebSocket create budget
- **WHEN** a verified continuation anchor can carry the history
- **THEN** the proxy may submit the verified suffix without omitting conversation content
- **AND** if the anchor is rejected and the full replay is too large, the client receives an invalid-request size error

### Requirement: Native Codex HTTP size rejections are terminal

For a native Codex HTTP Responses stream, an upstream HTTP 413 MUST be account-neutral and MUST be surfaced as a terminal invalid request with recovery guidance.

#### Scenario: Upstream rejects the fallback body
- **WHEN** the upstream responds with HTTP 413 before the downstream response is committed
- **THEN** the native Codex client receives HTTP 400 with `error.code = payload_too_large`

#### Scenario: HTTP headers were already committed
- **WHEN** the upstream 413 reaches the proxy after the downstream response is committed
- **THEN** the native Codex client receives a terminal `response.failed` SSE event with `error.code = invalid_prompt`
