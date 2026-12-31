# Matrix v1.20 Desktop coverage

**Atrium does not yet meet the Desktop profile.** One-to-one voice calling is experimental on Linux. See the remaining checks below. The [Client-Server API feature table](https://spec.matrix.org/v1.20/client-server-api/#summary) marks the modules a desktop client must implement as **Required**. **Optional** modules may be omitted; when implemented, their own requirements still apply. In particular, MatrixRTC is optional and distinct from required Voice over IP.

The profile applies to the [desktop client](../README.md). The [SDK](../sdk/README.md#sdk-comparison) column shows what other Blood clients can reuse. Each row describes the paths found in source. **Gap** means no dedicated implementation was found. Generic JSON access alone does not count. The last column pairs representative tests with work still to do. The [Synapse scenarios](development.md#test-against-synapse) cover two-server federation and a separate Python peer, including encrypted exchanges with vodozemac. They cover a subset of the profile.

## Required for Desktop

| Module | SDK | Atrium | Test evidence and next check |
| --- | --- | --- | --- |
| [Content Repository](https://spec.matrix.org/v1.20/client-server-api/#content-repository) | Uploads, authenticated downloads and thumbnails with legacy fallback | Sends attachments, retries failed sends and opens downloaded files | [Media fallback][integration], [retry after upload][dispatch], [encrypted upload and download][synapse]. Check size limits and authorization failures against a homeserver. |
| [Direct Messaging](https://spec.matrix.org/v1.20/client-server-api/#direct-messaging) | Records the direct inviter and merges room IDs into `m.direct` | Creates encrypted DMs and updates `m.direct` after accepting an invitation | [Invite handling](../app/direct_worker_tests.blood), [legacy caches](../sdk/direct_store_tests.blood), [Synapse account data][synapse]. Check simultaneous changes from another device. |
| [Ignoring Users](https://spec.matrix.org/v1.20/client-server-api/#ignoring-users) | Reads and updates `m.ignored_user_list`; filters messages, typing and local search | Confirms Ignore from the member list; supports Unignore in settings | [Account updates](../sdk/inbox_api_tests.blood), [reply previews](../app/ignored_quote_tests.blood), [server search](../app/ignored_search_tests.blood), [alerts][app]. Check state events and changes from another device. |
| [Instant Messaging](https://spec.matrix.org/v1.20/client-server-api/#instant-messaging) | Message codecs, HTML formatting, local echo and history | Composes messages, renders timelines and retries failed sends | [Formatting][format], [local echo][store], [durable outbox][journal], [transaction replay][synapse]. Check plain-body fallback for unknown message types. |
| [Presence](https://spec.matrix.org/v1.20/client-server-api/#presence) | Gets and sets status; applies sync presence and ages activity timestamps | Starts offline each session. Publishing requires choosing a status and saving it. | [Activity timestamps](../sdk/presence_tests.blood), [opt-in and rejection](../app/presence_worker_tests.blood). Check federation and servers with presence disabled. |
| [Receipts](https://spec.matrix.org/v1.20/client-server-api/#receipts) | Public, private and threaded receipts with separate read positions | Tracks focus, scroll and thread reads, including local-only mode | [Scope migration and server ordering](../sdk/thread_store_tests.blood), [local-only reads](../app/thread_worker_tests.blood). Check multiple devices with different privacy settings. |
| [Room History Visibility](https://spec.matrix.org/v1.20/client-server-api/#room-history-visibility) | Reads the four audience values and writes `m.room.history_visibility` | Shows the audience and confirms changes against current state | [Defaults and unknown values](../sdk/room_policy_codec_tests.blood), [uncertain writes](../app/room_policy_worker_tests.blood). Test a real server changing the audience concurrently. |
| [Room Upgrades](https://spec.matrix.org/v1.20/client-server-api/#room-upgrades) | Checks reciprocal predecessor and tombstone state, reads capabilities and requests upgrades | Reviews upgrades, blocks sends to replaced rooms and confirms joining a replacement | [Navigation](../app/room_policy_tests.blood), [upgrade consent](../app/room_admin_tests.blood), [redactions](../sdk/tombstone_tests.blood). Test alias transfer across federated servers. |
| [Typing Notifications](https://spec.matrix.org/v1.20/client-server-api/#typing-notifications) | Sends typing updates and replaces the ephemeral user list | Shows typing in the composer; sending and display have separate settings | [Typing preservation][store], [typing animation cadence][app]. Check refresh and stop on room switch. |
| [User and Room Mentions](https://spec.matrix.org/v1.20/client-server-api/#user-and-room-mentions) | Encodes `m.mentions`, handles edit additions and checks room notification power | Selected mentions in both composers, reply notifications and late key handling | [Mention selection](../app/mentions_tests.blood), [decryption order](../app/delayed_notifications_tests.blood), [peer exchange](../app/interop.blood). Check display-name collisions across clients. |
| [Voice over IP](https://spec.matrix.org/v1.20/client-server-api/#voice-over-ip) | [`m.call.*` signalling](../sdk/calls_tests.blood) and TURN discovery | [Opt-in one-to-one Linux calls](development.md#optional-linux-voice-calls) | [Synthetic Opus loopback](../app/voice_tests.blood) and [worker fixtures](../app/call_worker_tests.blood). Verify devices, TURN and interoperation with a second client, including expiry and competing answers. |

## Optional for Desktop

### Implemented paths and partial support

| Module | SDK | Atrium | Test evidence and next check |
| --- | --- | --- | --- |
| [Client Config](https://spec.matrix.org/v1.20/client-server-api/#client-config) | Global and room account data | Syncs selected data such as ignored users; desktop preferences stay local | [Account data writes][api]. Check conflicting updates from two sessions. |
| [Delayed Events](https://spec.matrix.org/v1.20/client-server-api/#delayed-events) | Checks limits, schedules plain text, retrieves a delay and requests early delivery or cancellation | Send later for new text in unencrypted rooms | [HTTP requests](../sdk/delayed_tests.blood), [cancellation](../app/schedule_worker_tests.blood), [restart](../app/schedule_lifecycle_tests.blood). Test a homeserver with stable delayed events. |
| [Device Management](https://spec.matrix.org/v1.20/client-server-api/#device-management) | Lists, reads, renames and deletes other devices | Manages sessions in Security settings; supports a password challenge | [Device requests](../sdk/devices_tests.blood), [worker checks](../app/device_worker_tests.blood), [Synapse revocation](../app/synapse.blood). Check additional authentication methods. |
| [End-to-End Encryption](https://spec.matrix.org/v1.20/client-server-api/#end-to-end-encryption) | Olm and Megolm v1, encrypted media, room keys and SAS verification | Encrypted messaging, backup import, own-device signing and interactive comparison of two devices on one account | [Restoration and rotation][synapse], [late keys][dispatch], [self-signing](../sdk/recovery_tests.blood), [SAS over Synapse](../app/compare_synapse.blood). Check SAS with another client. See the [security warning](../README.md). |
| [Event Annotations and reactions](https://spec.matrix.org/v1.20/client-server-api/#event-annotations-and-reactions) | Aggregates `m.annotation` and redactions | Toggles Unicode and custom reactions | [Reaction removal][app]. Check duplicate annotations across pages. |
| [Event Context](https://spec.matrix.org/v1.20/client-server-api/#event-context) | Fetches `/context` and merges detached events | Opens uncached search hits | [Stale context responses][reliability]. Check inaccessible targets. |
| [Event Replacements](https://spec.matrix.org/v1.20/client-server-api/#event-replacements) | Sends `m.replace`, handles bundled edits and removes redacted replacements | Edits messages and refreshes notification previews | [Redactions across gaps and restart](../sdk/redaction_history_tests.blood), [edited mentions](../app/mentions_tests.blood). Check edits from other desktop clients. |
| [Image Packs](https://spec.matrix.org/v1.20/client-server-api/#image-packs) | `m.room.image_pack`, `m.image_pack.rooms` and legacy `im.ponies.*` | Scoped subscriptions, picker and Emoji Studio | [Room and Space packs](../sdk/image_registry_tests.blood), [legacy loopback][integration], [selection changes](../app/emoji_sync_tests.blood). Check shared packs with another client. |
| [Invite permission](https://spec.matrix.org/v1.20/client-server-api/#invite-permission) | Reads and edits `m.invite_permission_config` while preserving extensions | Block or restore invitations in Notifications & Privacy | [Conflicting saves and sync echoes](../app/invite_permission_tests.blood). Verify server enforcement with two accounts. |
| [Moderation Policy Lists](https://spec.matrix.org/v1.20/client-server-api/#moderation-policy-lists) | Fetches and matches user, room and server recommendations | No subscription or enforcement UI | [Rule matching](../sdk/moderation_policy_tests.blood). Test changes to a subscribed list before acting on it. |
| [Mutual Rooms](https://spec.matrix.org/v1.20/client-server-api/#mutual-rooms) | Fetches `/mutual_rooms` pages using `next_batch` | Opens shared rooms from member actions and rechecks membership | [Pagination and departures](../app/mutual_rooms_tests.blood). Check a live server with a private list. |
| [Push Notifications](https://spec.matrix.org/v1.20/client-server-api/#push-notifications) | Evaluates ordered push rules; reads and writes rules and pushers | Applies highlights, mute and sound preferences to local alerts during sync | [Rule decisions](../sdk/push_rules_tests.blood), [pusher requests](../sdk/push_api_tests.blood), [local alerts](../app/push_tests.blood). A remote push gateway remains untested. |
| [Read and Unread Markers](https://spec.matrix.org/v1.20/client-server-api/#read-and-unread-markers) | Reads and writes `m.fully_read` and `m.marked_unread` | Marks rooms read or unread from Inbox; retries failed read markers | [Marker retry][outbox], [pending unread changes](../app/inbox_tests.blood). Check both directions on a second device. |
| [Recently used emoji](https://spec.matrix.org/v1.20/client-server-api/#recently-used-emoji) | Reads and updates `m.recent_emoji` account data | Counts confirmed emoji use and skips encrypted message text | [Preserving extensions](../sdk/emoji_api_tests.blood), [confirmation and replay](../app/emoji_sync_tests.blood). Check concurrent changes from two devices. |
| [Reference Relations](https://spec.matrix.org/v1.20/client-server-api/#reference-relations) | Decodes and persists `m.reference`; relates poll responses and endings to the poll | Renders results for MSC3381 polls with known history | [Aggregation](../sdk/poll_tests.blood), [cache reload](../sdk/poll_cache_tests.blood), [Synapse](../app/poll_synapse.blood). Check references outside polls. |
| [Reporting Content](https://spec.matrix.org/v1.20/client-server-api/#reporting-content) | Reports events, rooms and users | Confirms reports and displays failures | [Requests](../sdk/report_tests.blood), [stale targets](../app/moderation_tests.blood). Check homeserver-specific rejection messages. |
| [Rich replies](https://spec.matrix.org/v1.20/client-server-api/#rich-replies) | Encodes reply relations and strips fallbacks | Shows cached or fetched quotes and supports silent replies | [Quote resolution][recovery], [reply mentions](../app/mentions_tests.blood). Check compatibility with clients that still require fallbacks. |
| [Room Tagging](https://spec.matrix.org/v1.20/client-server-api/#room-tagging) | Reads and writes tags and ordering | Favorites and Low Priority | [Tag order][store], [room tags][app]. Check custom tag preservation. |
| [Secrets](https://spec.matrix.org/v1.20/client-server-api/#secrets) | Reads secret storage using a recovery key or passphrase | Unlocks backup and self-signing keys | [Secret storage and backup import](../sdk/recovery_tests.blood). Secret sharing between verified devices remains untested. |
| [Send-to-Device Messaging](https://spec.matrix.org/v1.20/client-server-api/#send-to-device-messaging) | Sends device messages and decodes sync payloads | Distributes room keys and requests missing keys | [Key transport][integration], [key requests](../sdk/recovery_tests.blood), [two-server delivery](../scripts/test-federation.py). Check delivery to multiple offline devices. |
| [Server Side Search](https://spec.matrix.org/v1.20/client-server-api/#server-side-search) | Searches room events via `/search` | Merges local hits with a server page of up to 30 results | [Hybrid search][app]. Follow `next_batch` in the app and test overlapping pages. |
| [Spaces](https://spec.matrix.org/v1.20/client-server-api/#spaces) | Reads the hierarchy and uses current parent and child routing hints for joins | Space rail and room filtering | [Hierarchy][store], [routing](../sdk/join_tests.blood), [sidebar rendering][sidebar]. Check nested Spaces and pagination. |
| [SSO Client Login/Authentication](https://spec.matrix.org/v1.20/client-server-api/#sso-client-loginauthentication) | Discovers login flows, builds SSO redirects and exchanges tokens | Opens a browser, validates the loopback callback and confirms the device | [SSO redirects](../sdk/login_tests.blood), [callback and cancellation](../app/browser_login_tests.blood). Test a live identity provider. |
| [Sticker Messages](https://spec.matrix.org/v1.20/client-server-api/#sticker-messages) | Encodes and parses `m.sticker` | Picks and sends stickers | [Sticker payload][api], [picker action][composer]. Check fallback text with another client. |
| [Threading](https://spec.matrix.org/v1.20/client-server-api/#threading) | Fetches roots, relations and scoped receipts; persists summary and ordering metadata | All Threads, participation filters, unread previews and paginated replies | [Discovery](../app/thread_discovery_tests.blood), [partial history][history], [cursor recovery](../app/thread_worker_tests.blood), [peer exchange](../app/interop.blood). Check mixed-client receipt behavior. |

### Gaps

Each row below needs a dedicated test. The last column suggests a first case.

| Module | SDK gap | App gap | First test |
| --- | --- | --- | --- |
| [Guest Access](https://spec.matrix.org/v1.20/client-server-api/#guest-access) | Guest registration and access rules | Guest session | Handle a room revoking guest access. |
| [OpenID](https://spec.matrix.org/v1.20/client-server-api/#openid) | Request an OpenID token | Authorize an external service | Handle a denied request. |
| [Policy Servers](https://spec.matrix.org/v1.20/client-server-api/#policy-servers) | Discover and configure `m.room.policy` | Choose a policy server | Handle missing discovery metadata. |
| [Real-Time Communication (MatrixRTC)](https://spec.matrix.org/v1.20/client-server-api/#matrixrtc) | RTC membership and session state | Join or leave a real-time session | Expire a stale membership. |
| [Room Previews](https://spec.matrix.org/v1.20/client-server-api/#room-previews) | Follow a room before joining | Preview a public timeline | Handle a non-world-readable room. |
| [Server Access Control Lists (ACLs)](https://spec.matrix.org/v1.20/client-server-api/#server-access-control-lists-acls-for-rooms) | Interpret `m.room.server_acl` | Edit room ACLs | Round-trip allow and deny patterns. |
| [Server Administration](https://spec.matrix.org/v1.20/client-server-api/#server-administration) | Admin endpoints | Administrative controls | Handle a non-admin response. |
| [Server Notices](https://spec.matrix.org/v1.20/client-server-api/#server-notices) | Recognize `m.server_notice` and active pins | Distinguish notices from ordinary pins | Clear a notice when unpinned. |
| [Sticky Events](https://spec.matrix.org/v1.20/client-server-api/#sticky-events) | Send `sticky_duration_ms` and track expiry | Show active sticky events | Expire an event after a sync gap. |
| [Third-party Invites](https://spec.matrix.org/v1.20/client-server-api/#third-party-invites) | Invite by third-party identifier | Invite by email | Distinguish an email invite from a Matrix ID invite. |
| [Third-party Networks](https://spec.matrix.org/v1.20/client-server-api/#third-party-networks) | Discover bridged protocols | Find bridged users and rooms | Handle an empty protocol list. |

## Checking a row

Trace requests through [the API](../sdk/api.blood), [event decoding](../sdk/event_codec.blood) and [the store](../sdk/store.blood). Check which operations [the worker](../app/worker.blood) sends and [the reducer](../app/reducer.blood) exposes. For example, to check receipt handling from the workspace root:

```sh
./scripts/test.sh sdk/store_tests.blood -k 'm.read.private'
./scripts/test.sh app/dispatch_tests.blood -k 'failed main read marker'
```

When changing a row, link the test that exercises the new behavior and keep any remaining gap visible. The [integration tests][integration] use a loopback homeserver. The separate [Synapse test][synapse] ran with Blood 0.0.28 and Synapse 1.165.0 on Linux. For a live check, record the client revision and homeserver version together.

[journal]: ../app/journal_tests.blood
[synapse]: ../app/synapse.blood
[integration]: ../sdk/integration_tests.blood
[dispatch]: ../app/dispatch_tests.blood
[store]: ../sdk/store_tests.blood
[app]: ../app/atrium_tests.blood
[format]: ../sdk/format_tests.blood
[outbox]: ../app/outbox_tests.blood
[reliability]: ../app/reliability_tests.blood
[api]: ../sdk/api_tests.blood
[recovery]: ../app/recovery_tests.blood
[sidebar]: ../app/sidebar_tests.blood
[composer]: ../app/composer_editor_tests.blood
[history]: ../app/history_tests.blood
