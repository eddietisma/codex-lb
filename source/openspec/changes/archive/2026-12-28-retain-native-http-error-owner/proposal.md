## Why

The client can receive a turn marker while the proxy waits for the first upstream event. If the first event is an error without a response ID, retries echo a marker with no owner.

## What changes

Register the account for a real upstream error before relaying it. Exclude local failures and attempts discarded during failover.
