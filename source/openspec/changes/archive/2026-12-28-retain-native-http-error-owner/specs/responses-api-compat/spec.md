## MODIFIED Requirements

### Requirement: Native HTTP fallback preserves the turn owner

When a native Codex stream bypasses the HTTP bridge, the proxy MUST bind a newly issued turn marker to the accepting account before delivering the first real upstream `response.created` or `response.completed` event. The binding MUST be scoped to the requesting API key. A direct HTTP continuation MUST use that account and MUST NOT forward the local marker upstream.

#### Scenario: An image-heavy tool result continues on the same account
- **GIVEN** multiple accounts can serve a native Codex request that exceeds the bridge budget
- **WHEN** the client echoes the returned marker with tool output and no previous response ID
- **THEN** the proxy must send the complete history to the bound account even if another account is preferred for a fresh request

#### Scenario: A different caller presents the marker
- **WHEN** a different API key echoes the marker with a continuation that requires an owner
- **THEN** the proxy must not reuse the original caller's binding or infer ownership from the marker format

#### Scenario: New input interrupts the stream
- **WHEN** the client disconnects after response creation and echoes the turn marker with updated input
- **THEN** the proxy must resolve the same account without requiring a completed response

#### Scenario: An upstream error precedes creation
- **WHEN** a real upstream error reaches the client before response creation, even without a response ID
- **THEN** the proxy MUST bind the returned marker to that account before forwarding the error
- **AND** the proxy MUST NOT bind the marker to an attempt it retries internally or to a locally generated failure
