## ADDED Requirements

### Requirement: Native Codex admits bounded large HTTP replays

The native Codex HTTP Responses POST MUST accept up to 256 MiB for native Codex clients. The limit MUST apply independently to the raw body and each decoded representation. At most two requests per process MAY exceed the original 128 MiB budget concurrently. Other ingress and upstream frame limits MUST retain their existing budgets.

#### Scenario: An image-heavy replay fits the native HTTP budget
- **WHEN** a native Codex HTTP request exceeds 128 MiB and fits within 256 MiB with a free large-request slot
- **THEN** it passes ingress without data removal

#### Scenario: Large replay admission is exhausted
- **WHEN** two native requests already hold large-request slots
- **THEN** a third request that requires a slot receives HTTP 503 with a structured error
- **AND** requests within the original Responses budget retain their original admission path
