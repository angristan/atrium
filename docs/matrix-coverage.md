# Matrix v1.20 Desktop coverage

**Atrium does not yet meet the Desktop profile.** Voice calls and structured mentions are missing, and room upgrades stop at storing the tombstone. The [Client-Server API feature table](https://spec.matrix.org/v1.20/client-server-api/#summary) marks the modules a desktop client must implement as **Required**. **Optional** modules may be omitted; when implemented, their own requirements still apply. In particular, MatrixRTC is optional and distinct from required Voice over IP.

The profile applies to the [desktop client](../README.md#desktop-client-comparison). The [SDK](../sdk/matrix/README.md#sdk-comparison) column shows what other Blood clients can reuse. Each row describes the paths found in source. **Gap** means no dedicated implementation was found. Generic JSON access alone does not count. The last column pairs representative tests with work still to do. The [Synapse scenario](development.md#test-against-synapse) verifies a subset against a real homeserver. It uses Atrium on both ends. Cross-client interoperability and full conformance remain unverified.

## Required for Desktop

| Module | SDK | Atrium | Test evidence and next check |
| --- | --- | --- | --- |
| [Content Repository](https://spec.matrix.org/v1.20/client-server-api/#content-repository) | Uploads, authenticated downloads and thumbnails with legacy fallback | Sends attachments, retries failed sends and opens downloaded files | [Media fallback][integration], [retry after upload][dispatch], [encrypted upload and download][synapse]. Check size limits and authorization failures against a homeserver. |
| [Direct Messaging](https://spec.matrix.org/v1.20/client-server-api/#direct-messaging) | `is_direct` on creation and `m.direct` on sync | Creates encrypted DMs and updates `m.direct` | [DM classification][store]. Handle `is_direct` on incoming invites and test the invitee’s `m.direct` update. |
| [Ignoring Users](https://spec.matrix.org/v1.20/client-server-api/#ignoring-users) | Applies `m.ignored_user_list` to timelines, typing and local search | Suppresses notifications and lets users unignore in settings | [Unignore and notification suppression][app]. Add an Ignore action and check that state events still apply. |
| [Instant Messaging](https://spec.matrix.org/v1.20/client-server-api/#instant-messaging) | Message codecs, HTML formatting, local echo and history | Composes messages, renders timelines and retries failed sends | [Formatting][format], [local echo][store], [durable outbox][journal], [transaction replay][synapse]. Check plain-body fallback for unknown message types. |
| [Presence](https://spec.matrix.org/v1.20/client-server-api/#presence) | Propagates `/sync` presence to members | Shows DM status dots | [Presence propagation][store]. Check `currently_active` and last-active handling; manual status updates are missing. |
| [Receipts](https://spec.matrix.org/v1.20/client-server-api/#receipts) | Public, private and threaded receipts | Tracks focus and scroll position; offers private receipts | [Private receipt separation][store], [background reads][reliability]. Check main and thread positions across devices. |
| [Room History Visibility](https://spec.matrix.org/v1.20/client-server-api/#room-history-visibility) | Generic room state; no dedicated `m.room.history_visibility` handling | No visibility indication | **Gap.** Test the four visibility values and unknown values. Consider a `world_readable` notice; the server enforces access. |
| [Room Upgrades](https://spec.matrix.org/v1.20/client-server-api/#room-upgrades) | Stores `m.room.tombstone` body and replacement ID | No upgrade banner or navigation to the replacement | [Tombstone and backfill][store]. Resolve the predecessor and test navigation in both directions. |
| [Typing Notifications](https://spec.matrix.org/v1.20/client-server-api/#typing-notifications) | Sends typing updates and replaces the ephemeral user list | Shows typing in the composer; sending and display have separate settings | [Typing preservation][store], [typing animation cadence][app]. Check refresh and stop on room switch. |
| [User and Room Mentions](https://spec.matrix.org/v1.20/client-server-api/#user-and-room-mentions) | Parses `matrix.to` links; no structured `m.mentions` handling | No outgoing user or room mention metadata | [Link parsing only][format]. Test `user_ids` and `room` on send, reply and edit, including removal of mentions. |
| [Voice over IP](https://spec.matrix.org/v1.20/client-server-api/#voice-over-ip) | No `m.call.*` signalling flow | No calling UI | **Gap.** Test invite, answer, candidates and hangup with a second client, including expiry and competing answers. |

## Optional for Desktop

### Implemented paths and partial support

| Module | SDK | Atrium | Test evidence and next check |
| --- | --- | --- | --- |
| [Client Config](https://spec.matrix.org/v1.20/client-server-api/#client-config) | Global and room account data | Syncs selected data such as ignored users; desktop preferences stay local | [Account data writes][api]. Check conflicting updates from two sessions. |
| [End-to-End Encryption](https://spec.matrix.org/v1.20/client-server-api/#end-to-end-encryption) | Olm and Megolm v1, encrypted media and room keys | Encrypted messaging, backup import and own-device cross-signing; emoji preview cannot verify a peer | [Offline restoration, rotation and leave][synapse], [late keys][dispatch], [self-signing][recovery]. Test interactive device verification before claiming it. See the [security warning](../README.md). |
| [Event Annotations and reactions](https://spec.matrix.org/v1.20/client-server-api/#event-annotations-and-reactions) | Aggregates `m.annotation` and redactions | Toggles Unicode and custom reactions | [Reaction removal][app]. Check duplicate annotations across pages. |
| [Event Context](https://spec.matrix.org/v1.20/client-server-api/#event-context) | Fetches `/context` and merges detached events | Opens uncached search hits | [Stale context responses][reliability]. Check inaccessible targets. |
| [Event Replacements](https://spec.matrix.org/v1.20/client-server-api/#event-replacements) | Sends and validates `m.replace` | Edits messages and displays updated text | [Invalid edits and redactions][store]. Check edited replies with mentions. |
| [Image Packs](https://spec.matrix.org/v1.20/client-server-api/#image-packs) | MSC2545 `im.ponies.*` codecs and registry | Custom emoji picker and Emoji Studio | [MSC2545 loopback][integration]. Add stable `m.room.image_pack` and `m.image_pack.rooms` fixtures alongside legacy names. |
| [Push Notifications](https://spec.matrix.org/v1.20/client-server-api/#push-notifications) | Reads sync notification counts; no push-rule engine or pusher API | Local macOS alerts while syncing | [Local alerts only][app]. Test rule evaluation separately from OS delivery. |
| [Read and Unread Markers](https://spec.matrix.org/v1.20/client-server-api/#read-and-unread-markers) | Reads `m.fully_read` and `m.marked_unread`; writes fully-read markers | Retries failed marker writes; no dedicated mark-unread write | [Marker retry][outbox], [marker sync][store]. Check setting and clearing unread on a second device. |
| [Recently used emoji](https://spec.matrix.org/v1.20/client-server-api/#recently-used-emoji) | Tracks recent shortcodes locally | Ranks picker entries by usage | [Registry recents only][store]. Add `m.recent_emoji` sync and preserve unfamiliar entries. |
| [Rich replies](https://spec.matrix.org/v1.20/client-server-api/#rich-replies) | Encodes reply relations and strips fallbacks | Shows cached or fetched quotes | [Reply fallback][format], [quote resolution][recovery]. Check mention behavior when replying. |
| [Room Tagging](https://spec.matrix.org/v1.20/client-server-api/#room-tagging) | Reads and writes tags and ordering | Favorites and Low Priority | [Tag order][store], [room tags][app]. Check custom tag preservation. |
| [Secrets](https://spec.matrix.org/v1.20/client-server-api/#secrets) | Exposes account data; recovery logic lives in the app | Unlocks secret storage for backup and self-signing keys | [SSSS decryption][recovery]. Check secret sharing between verified devices separately. |
| [Send-to-Device Messaging](https://spec.matrix.org/v1.20/client-server-api/#send-to-device-messaging) | Sends device messages and decodes sync payloads | Distributes room keys and requests missing keys | [Key transport][integration], [key request payload][recovery]. [Offline key delivery][synapse] uses one server. Test a federated room. |
| [Server Side Search](https://spec.matrix.org/v1.20/client-server-api/#server-side-search) | Searches room events via `/search` | Merges local hits with a server page of up to 30 results | [Hybrid search][app]. Follow `next_batch` in the app and test overlapping pages. |
| [Spaces](https://spec.matrix.org/v1.20/client-server-api/#spaces) | Reads hierarchy and organizes Space children | Space rail and room filtering | [Hierarchy][store], [sidebar rendering][sidebar]. Check nested Spaces and pagination. |
| [SSO Client Login/Authentication](https://spec.matrix.org/v1.20/client-server-api/#sso-client-loginauthentication) | Exchanges a login token | Accepts a pasted token; no browser redirect flow | [Token exchange only][api]. Test browser handoff and callback validation. |
| [Sticker Messages](https://spec.matrix.org/v1.20/client-server-api/#sticker-messages) | Encodes and parses `m.sticker` | Picks and sends stickers | [Sticker payload][api], [picker action][composer]. Check fallback text with another client. |
| [Threading](https://spec.matrix.org/v1.20/client-server-api/#threading) | Thread relations, summaries and receipts | Thread drawer, catch-up filters and paginated replies | [Page recovery][history], [focus and retries][reliability]. Check mixed threaded and unthreaded receipts. |

### Gaps

Each row below needs a dedicated test. The last column suggests a first case.

| Module | SDK gap | App gap | First test |
| --- | --- | --- | --- |
| [Delayed Events](https://spec.matrix.org/v1.20/client-server-api/#delayed-events) | Schedule and update delayed events | Schedule or cancel a send | Cancel before delivery. |
| [Device Management](https://spec.matrix.org/v1.20/client-server-api/#device-management) | List, rename and delete devices | Manage other sessions | Rename a second device and refresh the list. |
| [Guest Access](https://spec.matrix.org/v1.20/client-server-api/#guest-access) | Guest registration and access rules | Guest session | Handle a room revoking guest access. |
| [Invite permission](https://spec.matrix.org/v1.20/client-server-api/#invite-permission) | `m.invite_permission_config` | Invite privacy controls | Round-trip the default action. |
| [Moderation Policy Lists](https://spec.matrix.org/v1.20/client-server-api/#moderation-policy-lists) | Decode policy rules | Subscribe to and inspect lists | Decode a user rule and a server rule. |
| [Mutual Rooms](https://spec.matrix.org/v1.20/client-server-api/#mutual-rooms) | Paginate `/mutual_rooms` | Show rooms shared with a user | Follow `next_batch` to the final page. |
| [OpenID](https://spec.matrix.org/v1.20/client-server-api/#openid) | Request an OpenID token | Authorize an external service | Handle a denied request. |
| [Policy Servers](https://spec.matrix.org/v1.20/client-server-api/#policy-servers) | Discover and configure `m.room.policy` | Choose a policy server | Handle missing discovery metadata. |
| [Real-Time Communication (MatrixRTC)](https://spec.matrix.org/v1.20/client-server-api/#matrixrtc) | RTC membership and session state | Join or leave a real-time session | Expire a stale membership. |
| [Reference Relations](https://spec.matrix.org/v1.20/client-server-api/#reference-relations) | Interpret `m.reference` | Surface referenced events | Resolve a missing target after pagination. |
| [Reporting Content](https://spec.matrix.org/v1.20/client-server-api/#reporting-content) | Report endpoints | Report abuse | Submit a report and show a failure. |
| [Room Previews](https://spec.matrix.org/v1.20/client-server-api/#room-previews) | Follow a room before joining | Preview a public timeline | Handle a non-world-readable room. |
| [Server Access Control Lists (ACLs)](https://spec.matrix.org/v1.20/client-server-api/#server-access-control-lists-acls-for-rooms) | Interpret `m.room.server_acl` | Edit room ACLs | Round-trip allow and deny patterns. |
| [Server Administration](https://spec.matrix.org/v1.20/client-server-api/#server-administration) | Admin endpoints | Administrative controls | Handle a non-admin response. |
| [Server Notices](https://spec.matrix.org/v1.20/client-server-api/#server-notices) | Recognize `m.server_notice` and active pins | Distinguish notices from ordinary pins | Clear a notice when unpinned. |
| [Sticky Events](https://spec.matrix.org/v1.20/client-server-api/#sticky-events) | Send `sticky_duration_ms` and track expiry | Show active sticky events | Expire an event after a sync gap. |
| [Third-party Invites](https://spec.matrix.org/v1.20/client-server-api/#third-party-invites) | Invite by third-party identifier | Invite by email | Distinguish an email invite from a Matrix ID invite. |
| [Third-party Networks](https://spec.matrix.org/v1.20/client-server-api/#third-party-networks) | Discover bridged protocols | Find bridged users and rooms | Handle an empty protocol list. |

## Checking a row

Trace requests through [the API](../sdk/matrix/api.blood), [event decoding](../sdk/matrix/event_codec.blood) and [the store](../sdk/matrix/store.blood). Check which operations [the worker](../app/worker.blood) sends and [the reducer](../app/reducer.blood) exposes. For example, to check receipt handling from the workspace root:

```sh
./scripts/test.sh sdk/matrix/store_tests.blood -k 'm.read.private'
./scripts/test.sh app/dispatch_tests.blood -k 'failed main read marker'
```

When changing a row, link the test that exercises the new behavior and keep any remaining gap visible. The [integration tests][integration] use a loopback homeserver. The separate [Synapse test][synapse] ran with Blood 0.0.28 and Synapse 1.165.0 on Linux. For a live check, record the client revision and homeserver version together.

[journal]: ../app/journal_tests.blood
[synapse]: ../app/synapse.blood
[integration]: ../sdk/matrix/integration_tests.blood
[dispatch]: ../app/dispatch_tests.blood
[store]: ../sdk/matrix/store_tests.blood
[app]: ../app/atrium_tests.blood
[format]: ../sdk/matrix/format_tests.blood
[outbox]: ../app/outbox_tests.blood
[reliability]: ../app/reliability_tests.blood
[api]: ../sdk/matrix/api_tests.blood
[recovery]: ../app/recovery_tests.blood
[sidebar]: ../app/sidebar_tests.blood
[composer]: ../app/composer_editor_tests.blood
[history]: ../app/history_tests.blood
