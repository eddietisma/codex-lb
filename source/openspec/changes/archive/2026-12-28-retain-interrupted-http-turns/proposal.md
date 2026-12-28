## Why

Codex can replace the user input after the server creates a response. Waiting for completion loses the owner when the client closes the stream first.

## What changes

Bind the turn before sending the first upstream creation event, with a completion fallback for streams that omit creation.
