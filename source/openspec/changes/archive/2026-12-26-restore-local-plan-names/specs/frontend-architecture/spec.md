## ADDED Requirements

### Requirement: Local account plan names

The dashboard MUST display `pro` as Pro 200, `promax` as Pro 500 and both `prolite` and `self_serve_business_prolite` as Business Premium. Display, search and sorting MUST use these names while API requests retain the stored identifiers.

#### Scenario: Business Premium accounts have different identifiers

- **WHEN** the account list contains both Business Premium identifiers
- **THEN** the plan filter offers Business Premium once and selecting it shows both groups
- **AND** account search accepts the displayed name and original plan identifiers

#### Scenario: A plan appears across dashboard views

- **WHEN** an account, account selection, import preview, request or chart shows its plan
- **THEN** the view shows the corresponding local name
- **AND** other plans use the existing default formatting
