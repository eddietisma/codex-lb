"""Fixed HTTP ingress body budgets (issue #1340 / PRINCIPLES.md P2).

Shared by the request-body guard and the CLI. The base Responses budget also
sets the default downstream WebSocket ceiling.
"""

from __future__ import annotations

from typing import Final

CODEX_WEBSOCKET_MAX_MESSAGE_BYTES_HEADER: Final[bytes] = b"x-codex-websocket-max-message-bytes"
CODEX_RESPONSES_SIZE_RECOVERY_GUIDANCE: Final[str] = (
    "Compact the conversation or continue in a new thread with fewer images."
)

# General raw and decompressed request-body budget for every guarded HTTP path.
MAX_DECOMPRESSED_BODY_BYTES: Final[int] = 32 * 1024 * 1024
# Base Responses ingress for both the public and native routes.
MAX_DECOMPRESSED_RESPONSES_BODY_BYTES: Final[int] = 128 * 1024 * 1024
# Native HTTP replays without a verified proxy key retain this ceiling.
# All large replays share the slots, including verified requests without a cap.
MAX_DECOMPRESSED_NATIVE_RESPONSES_BODY_BYTES: Final[int] = 256 * 1024 * 1024
MAX_CONCURRENT_LARGE_NATIVE_RESPONSES_BODIES: Final[int] = 2
