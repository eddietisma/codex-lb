## MODIFIED Requirements

### Requirement: Time-series comparison chart

The dashboard MUST chart average generated tokens per second over time, with a model and reasoning selector and one line per account type. Its description MUST state that reasoning tokens and thinking time are included and each point represents a time-bucket average. It MUST use the overview time range, refresh behavior, and graph palette. The `pro`, `prolite`, and `promax` labels MUST be `Pro 200`, `Business Premium`, and `Pro 500`, respectively. The chart MUST NOT expose account identities.

#### Scenario: Account types are compared for one model and effort

- **GIVEN** Pro 200, Business Premium, and Pro 500 requests exist for medium and ultra effort
- **WHEN** medium is selected
- **THEN** the chart shows the medium time series for each account type
