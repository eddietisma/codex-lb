## ADDED Requirements

### Requirement: Confirm quota exhaustion on generic WebSocket owner loss

The proxy MUST verify a rate-limited or quota-exceeded owner before treating a generic continuity-owner selection failure as quota exhaustion. All existing full-history and ownership checks MUST still apply.

#### Scenario: An exhausted owner blocks a verified fresh resend

- **WHEN** selection returns a generic continuity-owner failure before dispatch
- **AND** fresh owner status confirms quota exhaustion and the proxy retained an account-neutral resend
- **THEN** the proxy may release its injected anchor and select a replacement

#### Scenario: Owner status is unknown

- **WHEN** fresh authorization cannot establish quota exhaustion after a generic owner failure
- **THEN** the proxy keeps the owner requirement
