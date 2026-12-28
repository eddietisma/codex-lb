## MODIFIED Requirements

### Requirement: Native helper command dispatch is bounded

Python MUST bound native helper command dispatch, including lock acquisition and stdin drain, to two seconds except for large HTTP writes. The shared write lock wait MUST remain bounded to two seconds. A timeout after writing starts MUST retire the affected helper generation. No dispatch timeout may authorize replay. Cancellation MUST release the local registration within a bounded interval even when the helper cannot accept or acknowledge cancellation.

#### Scenario: The helper stops reading commands

- **GIVEN** a native helper is stalled while accepting a writable command
- **WHEN** a native stream is cancelled
- **THEN** both the blocked command dispatch and the cancellation wait are bounded
- **AND** Python releases the cancelled stream registration

#### Scenario: A large HTTP replay needs more time to cross the pipe

- **WHEN** an HTTP command has more than 128 MiB of base64 body data and acquires the write lock
- **THEN** its serialization and drain deadline scales at 32 MiB of encoded data per second up to 60 seconds
- **AND** the additional time does not apply to cancellation or WebSocket commands
