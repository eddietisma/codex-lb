## Why

Serializing a 260 MiB history for the native helper and draining its pipe exhausted the two-second dispatch deadline before the upstream received any data. The timeout also retired the helper serving other requests.

## What changes

Give large HTTP bodies a bounded write deadline based on their encoded size. Keep the two-second lock wait, cancellation deadline and no-replay rule.
