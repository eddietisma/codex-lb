## Why

When an oversized Codex history bypasses the bridge, the proxy returns a turn marker without registering its owner. The next tool result can fail with `previous_response_owner_unavailable` even though the previous response completed.

## What changes

Record the account that completed the native HTTP fallback under the API key and proxy-issued marker. Reuse that binding on subsequent HTTP requests and keep existing owner conflict checks.
