## Why

Image-heavy Codex histories can reach the fixed Responses byte limit before the model context limit. A recovered thread accumulated 221 more images before hitting the same request limit.

## What changes

Allow a deployment to advertise a lower per-model automatic compaction threshold in the native Codex catalog. Preserve the advertised context window, transport limits, and conversation history.
