# Experimental Simplified Sliding Sync

`matrix.api.open_sliding_sync(session, conn_id)` opens a connection for a single
device. Use a separate device for experiments. Atrium's desktop worker still
uses classic sync. Running both protocols against one device can acknowledge
inbox messages before the other consumer has processed them.

## Polling

```blood
let conn = matrix.api.open_sliding_sync(session, "inbox")?
let request = matrix.api.SlidingRequest {
    ranges: [matrix.api.SlidingRange { first: 0, last: 19 }]
    config: matrix.api.SlidingRoomConfig {
        timeline_limit: 5
        required_state: [matrix.api.SlidingStateKey { event_type: "m.room.name" }]
    }
    timeout_ms: 20_000
}
let outcome = conn.poll(request) { move page =>
    save_page(move page)?
    true
}?
```

Supply `save_page` and handle its errors. Use a single serial poller per
homeserver, account, device and connection ID. Opening checks authenticated
`GET /_matrix/client/versions` and verifies the user and device with `whoami`.
The connection keeps its credentials and cursors in memory. Open a new
connection for a new session or rotated credentials.

- `.Accepted`: the next request uses the returned `pos`. The first poll
  uses timeout zero. On a [worker catch-up timeout](https://github.com/element-hq/synapse/blob/v1.165.0/synapse/handlers/sliding_sync/__init__.py#L171-L179),
  Synapse can return the same position with empty rooms and extensions and
  no lists. The callback receives `empty_update: true`. Keep your current
  selection and room data. Both cursors stay unchanged. Avoid busy loops.
- `.Rejected` or a callback failure: neither cursor advances. Make storage
  idempotent because retries can repeat events.
- `.Expired`: HTTP 400 `M_UNKNOWN_POS`. Discard the old list and partial room
  cache, then call `conn.restart()` to request an initial page. The separate
  to-device cursor survives this reset.
- Other failures propagate as SDK or callback errors. Back off on transient
  transport errors and honor `retry_after_ms` on HTTP 429. Unsupported servers
  return `MatrixError.Unsupported` during discovery when the flag is absent or
  false. No automatic fallback or retry runs.

Each request replaces the selection. Supply sorted, disjoint, inclusive ranges
for the `main` list, explicit `SlidingSubscription` entries, or both. Each
subscription has its own room configuration. Replace each returned `SYNC`
range with its room IDs, clearing any unused tail. `count` covers the list
beyond the requested windows. Rooms outside a window can still be subscribed.

A `SlidingRoom` contains a timeline and **partial** state, even when `initial`
is true. Preserve unrelated state across deltas. A missing room does not imply
a leave. Use `limited`, `prev_batch`, `num_live` and `expanded_timeline` to
decide when to reconcile history. `raw_json` preserves stripped invite state
and metadata. Never pass a page to `MatrixStore.apply_sync` or reuse a sliding
position as a classic `next_batch`.

All extensions default off. `extensions_json` retains the complete extension
object, including unknown fields, account data, receipts, typing, E2EE device
lists, key counts and to-device events. This API leaves decryption and storage
to the caller.
Persist device messages before accepting: the next enabled request sends
`device_next` as `to_device.since`. [Synapse deletes acknowledged messages](https://github.com/element-hq/synapse/blob/v1.165.0/synapse/handlers/sliding_sync/extensions.py#L353-L382)
from the server. Treat raw pages and positions as private.

Enable `account_data` and `e2ee` on the first poll and keep them enabled if
you depend on them. [Synapse uses the previous sync position](https://github.com/element-hq/synapse/blob/v1.165.0/synapse/handlers/sliding_sync/extensions.py#L419-L491)
for global account data and device-list changes. Enabling either extension
late can miss updates while it was off. Reconcile those records separately.

Synapse 1.165.0 [expects one list operation](https://github.com/element-hq/synapse/blob/v1.165.0/synapse/handlers/sliding_sync/extensions.py#L296-L320)
when `account_data`, `receipts` or `typing` selects a list. With any of these
enabled, request one range or use subscriptions alone. `e2ee` and `to_device`
can accompany multiple ranges.

## Wire compatibility and limits

[MSC4186](https://github.com/matrix-org/matrix-spec-proposals/blob/main/proposals/4186-simplified-sliding-sync.md#unstable-prefix)
describes the unstable prefix and lists changes in the newer proposal.
This implementation targets [Synapse 1.165.0's servlet](https://github.com/element-hq/synapse/blob/v1.165.0/synapse/rest/client/sync.py#L854-L995):
`POST /_matrix/client/unstable/org.matrix.simplified_msc3575/sync`, with
`timeout` and opaque `pos` in the query, `ranges` and `[type, state_key]`
pairs in the body, and `ops` in list results. It requires the
[per-user feature flag](https://github.com/element-hq/synapse/blob/v1.165.0/rust/src/handlers/versions.rs)
`org.matrix.simplified_msc3575`. It never probes the proposed `/v4/sync` or
the legacy sliding sync proxy.

[Synapse's request model](https://github.com/element-hq/synapse/blob/v1.165.0/synapse/types/rest/client/__init__.py#L131-L469)
requires `required_state` and `timeline_limit` (maximum 1000). The SDK limits
each selection to one list, 100 ranges spanning at most 1000 requested slots,
100 subscriptions and 100 selectors per config. It caps connection IDs at
64 bytes, polls at 60 seconds and responses at 16 MiB. Filters, persistent
resume and automatic history reconciliation are outside this API.

Before decoding events, the SDK counts `timeline` and `required_state`
entries across all rooms. **The combined budget is 4096 events per page.**
The SDK rejects an oversized page without advancing either cursor. Reduce
window sizes, subscriptions, timeline limits or wildcard state requests and
retry. State selectors can match many events, so the timeline limit applies
only to the timeline. For a room in both the returned window and an explicit
subscription, [Synapse takes the higher limit](https://github.com/element-hq/synapse/blob/v1.165.0/synapse/types/handlers/sliding_sync.py#L615-L631).
An expanded timeline still uses the current limit. `num_live` can be zero
when the timeline is omitted and cannot exceed its delivered event count.

Run `./scripts/test.sh sdk/sliding_tests.blood` for deterministic coverage.
In a disposable loopback-only Linux namespace with the prerequisites from
[development](development.md), run `python3 -PB scripts/test-synapse.py --sliding`.
This builds a standalone fixture, checks an initial window and requested room
state, then verifies a subscription-only update and a timeline expansion
with one live event.
