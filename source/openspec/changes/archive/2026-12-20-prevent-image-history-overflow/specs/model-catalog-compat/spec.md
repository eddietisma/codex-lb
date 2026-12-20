## ADDED Requirements

### Requirement: Operators can lower native Codex automatic compaction thresholds

The native Codex catalog MUST apply a configured per-model automatic compaction threshold. The threshold MUST fit the advertised context window and MUST NOT increase a positive upstream threshold. The setting MUST leave context-window metadata and request byte limits intact.

#### Scenario: An image-heavy model has a lower compaction threshold
- **GIVEN** a model advertises an 872000-token context window with no automatic compaction threshold
- **WHEN** an operator sets its automatic compaction threshold to 350000
- **THEN** the native catalog advertises the 350000-token threshold and the 872000-token context window
- **AND** the OpenAI-compatible catalog retains its existing metadata
