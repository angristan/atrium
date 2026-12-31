# Messages and local storage

## Sign-in and registration

Choose **Create a Matrix account…** for a new account. Atrium can handle simple sign-up and registration tokens. If your server requires more steps, use its browser flow. Native registration leaves you signed out. Sign in once the account is ready.

For OAuth, check the provider shown before choosing **Continue in Browser**. Atrium requires HTTPS, dynamic client registration and endpoints on the issuer’s origin. If your provider ends the grant, sign in again to create a new device. Atrium cannot use a password to resume an expired OAuth session.

## Upgrading

Quit older versions of Atrium. Back up `~/Library/Application Support/Atrium` on macOS or `${XDG_STATE_HOME:-$HOME/.local/state}/Atrium` on Linux. Keep the matching Keychain or Secret Service entries. Save your Matrix recovery key separately. Reopen Atrium with your saved session to migrate the same Matrix device. The first run may need a connection to verify its identity.

Atrium checks the owner of the previous cache and keys, imports them and reopens the encrypted files before removing the originals. If the originals changed during import, keep both copies. Atrium stops the migration to avoid discarding newer data.

A fresh password or browser sign-in creates a new device and leaves the older device’s files in place, possibly in plaintext. An access token for an existing device must identify it through `/account/whoami`. Atrium leaves the original Crimson database and keys, shared media caches and external backups in place.

## Writing a message

The room and thread editors share formatting tools. Select text and use `⌘B` for bold or `⌘I` for italics. Toggle the Markdown preview with `⌘⇧Y`. On Linux, use `Ctrl` in place of `⌘`.

To attach a local file, copy one file in your file manager, focus the room or thread and press `⌘⇧O` (**Paste file**). Check the destination and file name before confirming. Pasting a path as text leaves it in the editor. Linux file drag and drop is unavailable.

Open **Settings → Appearance** to adjust zoom, contrast, text size, motion and density. Zoom ranges from 75% to 160%. Press `⌘0` to reset it.

## Offline delivery

After setup, Atrium opens saved history and drafts before contacting the homeserver. It resumes sync from the last saved position and retries any unpublished device keys.

The [outbox](../app/journal.blood) saves text, replies, edits, stickers and attachments. It also saves room and thread drafts and active reply targets. Reactions, receipts and other room actions use separate delivery paths.

Queued messages appear immediately. Atrium waits for a successful save and sync before sending. In a newly joined room, you can draft a message while Atrium fetches the encryption settings.

Atrium [checks room membership and encryption](../app/send_state.blood) with the homeserver before sharing room keys for the first time, replaying a delayed send or uploading a file. If someone has left, Atrium retires the shared key. Review the room before retrying a message marked **Not sent**. Subsequent live text sends use the latest synced state. Matrix can still accept a room change between a check and a send.

In an encrypted room with other members, Atrium needs to share the room key with at least one of their devices before sending. If no device is available, check that the other person has finished signing in and retry. A successful send does not guarantee every member can decrypt it.

After a network failure, Atrium retries once when sync succeeds. A matching sync event confirms the message even if the send response was lost. For a failed send:

- **Retry** reuses the [transaction ID](https://spec.matrix.org/v1.20/client-server-api/#transaction-identifiers). The message moves below newer arrivals until sync establishes its position.
- **Edit** returns the text to the composer. Sending the revision starts a new transaction.
- **Discard** removes the pending message.

Wait for confirmation before replying or reacting to a pending message. Leaving a room clears its queued sends once the server confirms the leave. If leaving fails, your draft stays available.

The outbox holds up to **128 MiB** of pending files across all rooms. After saving an upload’s media URL, Atrium can retry the message without uploading the file again. A crash before that save can repeat the upload. Only the message request carries a transaction ID.

If a room is upgraded, Atrium stops sending to the old room. Check the proposed replacement before joining. Drafts, interrupted edits and failed sends stay with the original room. Atrium never forwards them to the replacement.

## Catching up

Open **Inbox** in the sidebar. Use ↑ and ↓ to select an item and Enter to open it. Filter by **Mentions**, **Replies**, **Invites** or **Unread**. You can mark rooms read or unread here. Atrium syncs the unread flag with your other devices.

The [Inbox](../app/inbox.blood) skips muted rooms and shows up to 100 items per filter. To find mentions and replies, it checks the [latest 96 cached events per room](../sdk/inbox_store.blood). Mentions need Matrix mention metadata. Replies need the original message in the cache. Use **Threads** for older conversations.

To ignore someone, open the room’s member list and confirm **Ignore**. To undo this, use Settings. Ignoring someone also hides their messages in reply previews and search results.

## Invitations and shared rooms

Open **Settings → Notifications & Privacy → Room invitations** and choose **Refresh**. On a compatible server you can request **Block all invites** or **Restore normal delivery**. A saved preference confirms the server stored it. Enforcement is optional, and ignored users stay ignored.

Choose **Shared rooms…** from a member’s actions to see rooms you both belong to. Select a room to open it. Atrium stops after 200 rooms or 20 pages. The server may hide the list or omit this feature.

## History

Messages stay unread while the window is in the background. Returning to the latest messages marks them read. Opening an uncached search result fetches the surrounding messages. The thread drawer can fetch earlier replies and retry a failed page.

To recover encrypted history, go to **Settings → Security & E2EE** and click **Unlock History**. Use your Matrix recovery key or passphrase to restore room keys from a server backup, or import an exported key file. Atrium can also sign this device if the account has a self-signing key in Matrix secret storage.

When a room key arrives, Atrium decrypts matching messages in place. You can search them without reloading the room.

## What stays on disk

Atrium saves the session and a separate random storage key in macOS Keychain or Linux Secret Service. Each combination of homeserver, user and device has its own directory. The [SQLite cache](../sdk/secure_store.blood) encrypts history, room data and sync tokens. [Device keys](../app/device_storage.blood), drafts, pending messages and upload data use the same [authenticated record format](../sdk/vault.blood).

Preferences, ordinary image caches and files opened for viewing can be readable on disk. Encrypted image downloads stay encrypted in the cache, but opening an attachment or playing a video can create a decrypted copy. Notifications can show message previews. Restoring an older, internally consistent copy of the account can roll back its state.

## Save and sign-in errors

If Atrium cannot open a saved account, unlock the system credential store and check directory permissions and free space. Atrium won’t generate replacement keys for an existing device. Restore the matching credentials and files together. A Matrix recovery key cannot replace the [local storage key](../app/local.blood#L65-L83) in the credential store.

If a save fails, fix the storage problem and click **Retry save** in the sidebar. Retry any message still marked **Not sent** separately. If saving fails during quit, the window stays open. Quitting again within eight seconds can discard unsaved changes.

When a session expires, Atrium tries to refresh it if the server issued a refresh token. A soft logout can let you reopen the same device with your password. If saving fails during recovery, keep Atrium open and retry after fixing storage. Discarding changes or forcing the process to quit can lose drafts and pending messages.

## Demo mode and sign-out

Demo mode keeps the account on disk. Choose **Return to Live Account** in Settings or the Quick Switcher to resume it.

Signing out removes this device’s drafts, outbox, keys and cached files. Quitting waits for local cleanup. If the homeserver hasn’t confirmed sign-out and you quit again within eight seconds, revoke the session from another device.

If cleanup fails, check permissions in the account directory for [your platform](development.md#desktop-support). A leftover `account-<device hash>.deleting` directory can contain opened media. Atrium won’t overwrite it or retry its removal automatically. File deletion cannot guarantee physical erasure.
