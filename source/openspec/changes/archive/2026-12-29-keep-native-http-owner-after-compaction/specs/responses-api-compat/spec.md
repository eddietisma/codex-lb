## ADDED Requirements

### Requirement: Compaction preserves native direct HTTP continuity

When a native Codex HTTP request echoes a direct HTTP turn marker registered under the same API key, the proxy MUST continue through direct HTTP even if the request fits the bridge budget. It MUST preserve the bound account and apply the existing owner conflict checks.

#### Scenario: History shrinks after compaction

- **GIVEN** a native turn has a registered direct HTTP marker
- **WHEN** the client echoes that marker with a smaller body
- **THEN** the proxy must send the continuation through direct HTTP to the registered account
- **AND** a marker with no binding for the caller must retain the existing bridge admission behavior
