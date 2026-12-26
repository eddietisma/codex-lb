## Why

Compact preparation counts hosted computer screenshot base64 as text. A single screenshot can exceed the text budget even when its call, surrounding text, and screenshot fit a bounded HTTP request.

## What Changes

- Account for hosted screenshot data URLs separately when a compact input would otherwise exceed the text budget.
- Preserve the screenshot, its call, and surrounding input when both budgets are met.
- Keep the existing size error for inputs that exceed the budgets.

## Capabilities

### Modified Capabilities

- `responses-api-compat`: Apply a separate bounded allowance for hosted screenshots during compact preparation.

## Impact

The allowance applies to compact input preparation and final wire validation. It does not change standard response or WebSocket limits.
