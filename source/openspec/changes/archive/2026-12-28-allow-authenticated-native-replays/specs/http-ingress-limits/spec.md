## MODIFIED Requirements

### Requirement: Ingress admission preserves endpoint authorization

The HTTP ingress guard MUST NOT replace, bypass, or relocate endpoint authorization. Only the native Codex replay exception may verify a proxy API key during admission. Requests that reach dependency resolution MUST continue through the endpoint's existing authorization path. Ingress rejection or syntactically invalid typed bodies can still fail before router-level authorization.

#### Scenario: Admitted unauthenticated request still reaches proxy authorization

- **WHEN** a syntactically valid under-limit request without required credentials targets an API-key-protected proxy route
- **THEN** the ingress guard allows normal routing to continue
- **AND** the existing proxy authorization rejects the request with its established authentication response

#### Scenario: Declared oversized generic-guarded request fails before authorization

- **WHEN** a guarded request outside a route-owned admission exception declares a body larger than its ingress budget
- **THEN** the service returns the deterministic ingress 413 without invoking router-level authorization

## ADDED Requirements

### Requirement: Verified native Codex HTTP replay admission

For native Codex POST requests to `/backend-api/codex/responses` with a verified proxy API key, the service MUST omit the local byte cap on declared, streamed and decoded request bodies. Native requests without a verified key MUST retain the 256 MiB ceiling. Both cases MUST share the two large replay slots above 128 MiB. Public Responses and WebSocket limits MUST remain unchanged.

#### Scenario: Native history exceeds 256 MiB

- **WHEN** a verified native replay exceeds 256 MiB on the wire or during decoding
- **THEN** the service admits the complete request if a large replay slot is available
- **AND** the endpoint must still enforce authorization

#### Scenario: A caller supplies only a native user agent

- **WHEN** a native request exceeds 256 MiB without a valid proxy key
- **THEN** the proxy returns the terminal native size error
