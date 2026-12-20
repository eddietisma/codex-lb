## ADDED Requirements

### Requirement: Terminal size rejection for native Codex HTTP

The native Responses HTTP route MUST return HTTP 400 with `payload_too_large` and recovery guidance when a native Codex request exceeds its raw or decompressed limit. Other requests MUST retain their existing HTTP status and size limits.

#### Scenario: HTTP fallback exceeds admission limits
- **WHEN** a native Codex HTTP Responses request exceeds the applicable byte limit
- **THEN** the service rejects it before route execution with HTTP 400
