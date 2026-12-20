## Why

Codex can replay a complete image-heavy history after a WebSocket reconnect. A protocol close followed by a retryable HTTP 413 can cause the client to resend the same bytes repeatedly. Historical slimming can also turn a replay into a different conversation.

## What changes

- Advertise the bounded WebSocket send size to native Codex clients so they can use the existing lossless HTTP path for larger requests.
- Return terminal, actionable size errors to native Codex when HTTP ingress cannot accept the request or a WebSocket anchor is gone and the original image history cannot fit.
- Keep existing body, frame, ownership, and admission limits.
