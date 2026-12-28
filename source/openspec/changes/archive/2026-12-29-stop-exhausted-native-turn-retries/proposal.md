## Why

Codex repeats the entire HTTP request after a 502. A local turn marker can point at an account whose quota will not reset for days. Every retry selects the same unavailable account even when a new turn could use a different account.

## What changes

End the failed native turn with an actionable error when a fresh usage snapshot confirms exhaustion. Preserve the binding and all other authorization and retry decisions.
