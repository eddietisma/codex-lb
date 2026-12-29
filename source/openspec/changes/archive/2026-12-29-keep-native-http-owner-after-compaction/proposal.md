## Why

After compaction, a native Codex replay can fit within the HTTP bridge budget. The bridge cannot resolve a turn marker issued by direct HTTP, so it rejects the replay even when the owner remains available.

## What changes

Keep requests carrying a registered direct HTTP turn marker on direct HTTP. Use the existing owner and conflict checks.
