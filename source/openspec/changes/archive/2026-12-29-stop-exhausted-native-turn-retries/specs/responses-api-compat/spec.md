## ADDED Requirements

### Requirement: Native HTTP turns stop retrying an exhausted owner

When selection fails for a proxy-issued native HTTP turn marker and a fresh usage snapshot confirms its account has exhausted a current quota window, the service MUST end that turn with a non-retryable error and guidance to send a new message in the same conversation. It MUST NOT move the marker to another account, forward the failed request, or report pool-wide exhaustion from one account.

#### Scenario: An account exhausts its quota between tool calls

- **WHEN** a full native HTTP resend echoes the same local marker without a separate stored response or file owner
- **AND** the required account is rate-limited with a fresh full window and a future reset
- **THEN** the service rejects the continuation with HTTP 400 before dispatch or an equivalent terminal error if streaming has started
- **AND** a new turn without the marker can use the normal account selector

#### Scenario: Unavailability has no current quota evidence

- **WHEN** the owner is paused, usage data is missing or stale, or the reset has passed
- **THEN** the existing owner failure behavior remains unchanged
