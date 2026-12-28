## Why

Codex resends the full history over HTTP when it no longer fits a WebSocket frame. Inline images can push the replay past 256 MiB even when the conversation fits the model context.

## What changes

Remove the local body ceiling for native HTTP Responses replays with a verified proxy key. Keep the two large request slots, all other route limits, endpoint authorization and upstream error handling.
