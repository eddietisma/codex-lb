## ADDED Requirements

### Requirement: Compact input preserves bounded hosted screenshots

Compact preparation and wire validation MUST allow up to 1 MiB of inline data URL bytes for `computer_screenshot` outputs of top-level `computer_call_output` items. The remaining serialized input MUST fit the ordinary budget. Preparation MUST preserve the screenshot and its call when the input fits both budgets.

#### Scenario: An inline hosted screenshot exceeds the ordinary text budget

- **WHEN** a compact request contains a hosted screenshot that exceeds the ordinary text budget by itself
- **AND** cumulative screenshot bytes and remaining serialized input fit their separate budgets
- **THEN** the service forwards the original screenshot and surrounding input without eliding the bytes

#### Scenario: An inline hosted screenshot exceeds its separate limit

- **WHEN** the remaining required compact input cannot fit the screenshot allowance
- **THEN** the service rejects the input with `responses_compact_input_too_large`
