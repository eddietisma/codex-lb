## Why

The upstream selector now reports a generic owner-unavailable result when a required WebSocket owner is out of quota. The fork needs fresh evidence of exhaustion before it can move a verified full-history resend.

## What Changes

Check current owner status for that selector result. Retain the existing restrictions on client anchors, file ownership, completed output and incomplete history.

## Impact

Only pre-dispatch WebSocket selection for a proxy-added anchor can release the owner this way.
