## Why

Large image histories can exceed the proxy's 128 MiB ingress limit while still fitting the native upstream HTTP transport. A synthetic 256 MiB JSON request completed through the native upstream HTTP endpoint.

## What changes

Allow up to 256 MiB on the native Codex HTTP Responses operation for Codex clients. Keep the existing WebSocket, public API, and general ingress limits. Limit the number of requests that can buffer bodies beyond the original budget at once.
