# Messages and local storage

## Sign-in and registration

Choose **Create a Matrix account…** for a new account. Atrium can handle simple sign-up and registration tokens. If your server requires more steps, use its browser flow. Native registration leaves you signed out. Sign in once the account is ready.

For OAuth, check the provider shown before choosing **Continue in Browser**. Atrium requires HTTPS, dynamic client registration and endpoints on the issuer’s origin. If your provider ends the grant, sign in again to create a new device. Atrium cannot use a password to resume an expired OAuth session.

### Use two accounts at once

Press **Ctrl/Cmd+Shift+N** to open **Profiles** from sign-in or your workspace. Choose an existing profile to focus its window or reopen its saved session. Enter a new name to open a separate sign-in window.

From a terminal, use `atrium --profile work`. Choose a local name of up to 32 characters, starting with a lowercase ASCII letter and continuing with lowercase letters, digits or hyphens. `default` is reserved. Launch without `--profile` for your original account.

Each profile has its own files, credentials, preferences and window lock. Only one process can open a given profile. On Linux, put `--profile work` before `--open-uri` to send a Matrix link to that window.

### Presence and typing

Each session starts with presence **Offline**. Under **Settings → Account**, choose **Online** or **Away** and **Save**. Atrium waits for the server to confirm that state before publishing it during sync. To withdraw, choose **Offline**, clear the status message and save. Room members can see your status. A previous status message may persist.

**Send Typing Indicators** and **Show Typing Indicators** are separate settings. Hiding other people’s indicators still lets them see yours if sending is on.

## Upgrading

Quit older versions of Atrium. Back up `~/Library/Application Support/Atrium` on macOS or `${XDG_STATE_HOME:-$HOME/.local/state}/Atrium` on Linux. Keep the matching Keychain or Secret Service entries. Save your Matrix recovery key separately. Reopen Atrium with your saved session to migrate the same Matrix device. The first run may need a connection to verify its identity.

Atrium checks the owner of the previous cache and keys, imports them and reopens the encrypted files before removing the originals. If the originals changed during import, keep both copies. Atrium stops the migration to avoid discarding newer data.

A fresh password or browser sign-in creates a new device and leaves the older device’s files in place, possibly in plaintext. An access token for an existing device must identify it through `/account/whoami`. Atrium leaves the original Crimson database and keys, shared media caches and external backups in place.

## Writing a message

Choose **Aa** in a room or thread. Select text to toggle bold (`⌘B`), italics (`⌘I`), or strikethrough (`⌘⇧X`). Use `⌘⇧C` for inline or block code and `⌘⇧K` to insert a link. On Linux, use `Ctrl` in place of `⌘`.

Use **Quote** (`F9`), **Bullets** (`F8`) or **Numbers** (`F7`) on the current line or selected lines. Repeat the action to remove the formatting. Toggle **Preview** (`⌘⇧Y`) to see the Markdown as you type.

When you edit a text reply, Atrium opens the latest cached version and removes the automatic quotation of the earlier message. Quotes you wrote yourself stay in the editor.

If Atrium doesn’t recognize a message type, it shows the plain text without rich formatting or attachments. Hidden spoilers stay out of previews. An edited or removed parent can leave a reply without a quote.

To attach a local file, copy one file in your file manager, focus the room or thread and press `⌘⇧O` (**Paste file**). Check the destination and file name before confirming. Pasting a path as text leaves it in the editor. Linux file drag and drop is unavailable.

Choose **English** or **Français** at sign-in or under **Settings → Appearance** for this profile. Localization is partial in both languages. In messages and drafts, the first strong character sets paragraph direction. In mixed right-to-left and left-to-right text, arrow keys move visually and Shift extends the selection in text order. The surrounding interface stays left-to-right.

**Appearance** also controls contrast, text size, density and zoom (75% to 160%; `⌘0` resets it). Use **↑** and **↓** to reach settings outside the visible panel. Under **Motion**, **Reduced** keeps some fades and **Instant** skips transitions. Both pause GIF playback in Atrium. These settings don’t control external players.

Press **F6** to cycle through the room list, timeline, open thread or split pane, and composer. **Shift+F6** goes back. In a list, use **↑**, **↓**, **Home** or **End** to move. Press **Enter** to open the focused room or reply to a focused timeline message.

With a sidebar room or timeline message focused, press **Shift+F10** for its menu. Opening the menu preserves the room’s unread status. Use **↑** and **↓** or **Shift+Tab** and **Tab** to cycle through actions, **Home** or **End** to jump, **Enter** to choose and **Esc** to return to the row.

Choose **Select Message** or press **Space** on a focused message. Click more rows or use **Space** to toggle up to 100 messages in one timeline or thread. With a message focused, `⌘C` copies the current text in display order, skipping removed messages. **Esc** clears the selection after dismissing active editor modes.

**Pin Message** and **Unpin Message** change the shared room pins. If someone changes the list first, the preview can roll back. Wait for sync and review the list again. [Pin conversation](#organize-conversations) is private to this device.

### Customize shortcuts

Press `⌘/` and choose **Customize**, or open **Settings → Sync & Shortcuts**. Use **↑** and **↓** to find an action and **Enter** to edit it. Choose a letter or **Off**, then **Apply**. If another action uses that letter, **Swap** exchanges their shortcuts. **Restore default shortcuts** resets this profile.

The eleven [workspace actions](../app/bindings.blood) use `⌘⇧` on macOS and `Ctrl+Shift` on Linux. Only the letters already assigned by default are available. The shortcuts in this guide are the defaults.

### Open a thread in its own window

Choose **Pop out** in the thread drawer or **Open thread in new window** in the Command Palette. You can detach one thread from the current room. Switching rooms closes the thread window. If the editor pauses, dismiss the menu or dialog in the main window.

The window shows text only. Choose **Load earlier replies** to browse back. Type a reply, use `@` for mentions and press **Enter** to send. Your room draft stays separate. Choose **Return to room**, press **Esc** or close the thread window to move the thread and its draft back to the drawer.

Atrium keeps your place when you move the thread. If the reply disappears during sync, Atrium tries to show a nearby one. Neither scrolling in the detached window nor docking it marks replies read. **Mark read** advances the thread’s read position to the latest confirmed reply Atrium has loaded, even if it’s offscreen. Your receipt settings still apply.

### Split view

From a joined room, press `⌘⇧B` or choose **Open in Split View** in the Command Palette. Type another joined room’s name and press **Enter**. Spaces, invitations and rooms you’re leaving are excluded.

The read-only pane shows up to 48 cached messages from the second room’s main timeline, newest first. It updates during sync and can show decrypted text. It hides the text of messages marked with Matrix spoilers and skips ignored senders and thread replies. Browsing here leaves read positions unchanged and requests no media, reply previews or older history.

- **Swap rooms** opens the second room normally and clears its marked-unread flag.
- Click a message or use **↓** and **Enter** to swap and jump to that message. Newer messages stay unread even if the whole conversation fits. To catch up, scroll back down or choose **Jump to latest** (`⌘⇧J`).

Each room keeps its draft. Only the main pane has a composer. Press **Esc** in the side pane to close it.

### Preview a link

Choose **Preview link…** from a message’s menu. Review the full URL and homeserver. Use **Next link →** if there’s more than one. This step stays on your device.

**Load** sends the selected URL, including any private details in its query, to your homeserver. The server may visit the site. Atrium displays text only and asks again for each link. To retry after an interruption, reopen **Preview link…** and review the URL again. Previews require an eligible HTTPS link in an unedited plain-text message in an unencrypted room.

### Media and files

In a joined room, choose **Room media and files** or press `⌘⇧G`. The gallery lists attachments in locally loaded history, including thread replies. Use **←** and **→** to filter by type, **↑** and **↓** to select, **Enter** to open and **Shift+Enter** to jump to the source message.

Atrium can fetch image previews as you browse. If the full image fails to load, its thumbnail can stay on screen. Choose **Retry** (`Ctrl/Cmd+R`) at the top or press **Esc** to close the preview.

Open audio and files explicitly. Voice messages require the [Linux voice build](development.md#voice-messages-on-linux). Opening an attachment can leave a [decrypted copy on disk](#what-stays-on-disk).

An edit can replace an attachment even if its name stays the same. Reopen the current message to download the replacement. If Atrium lacks the new file details, the attachment is unavailable until it can load them.

When you open a file, audio attachment or video, the download panel shows the file name, stage and bytes received, with a total when available. Choose **Cancel** or press **Shift+F8** before Atrium hands the file to the viewer. Open the attachment again to retry. **F8** still toggles bullets.

The [download limit](../app/transfer_worker.blood) is 256 MiB for unencrypted files streamed directly to disk and 32 MiB for encrypted or buffered downloads. Atrium verifies and decrypts encrypted files in memory before writing them. It moves the temporary file into the cache only after a successful download. After an interruption, Atrium checks for abandoned temporary files when it reopens the account and before the next download.

### Locations and audio

In an empty room composer, choose **Share a location** and enter a latitude and longitude, for example `48.8566, 2.3522`. A plain `geo:` URI also works. Choose **Preview**, check the room, encryption status and coordinates, then choose **Send location**. Atrium does not look up your location or contact a map service.

The optional [Linux voice package](development.md#optional-linux-voice-calls) supports one-to-one voice calls and [voice messages](development.md#voice-messages-on-linux). In a two-person, invite-only room, choose **Voice** to check the other person’s Matrix ID before calling or listening for an invitation. The system routes audio by default. Choose **List audio devices** to [select a microphone or output](voice-devices.md) for this call.

Press **Shift+F9** to focus Voice or review an incoming call. Use **Tab** and **Shift+Tab** to move between controls, then **Enter** or **Space** to activate one. An invitation leaves the keyboard in your draft until you move it. Use **Hang up** to end a call.

To record a voice message, choose the waveform in an empty composer. Check the room before pressing **Record**. Press **Stop** to review the clip, then **Play**, **Cancel** or **Send**. You can pause and resume both previews and received messages. After five minutes total on pause, playback stops.

### Call history

Call history is **off by default**. Open the Command Palette (`Ctrl+Shift+A` on Linux), choose **Call history**, then **Enable call history**. Atrium then logs outgoing attempts and incoming calls it observes on this device. It doesn’t turn on listening or import earlier calls. Type **Missed** to filter the list. Selecting a call opens its room without dialling.

The encrypted journal keeps the last 30 calls at most. Each entry contains the room and peer IDs, a room membership stamp, start time, direction and outcome. Call history excludes audio and signalling payloads. If Atrium closes before saving the outcome, you may see **Interrupted**.

Choose **Clear or turn off history…** → **Clear calls** to keep saving future calls, or **Clear and turn off** to stop. If saving fails, retry before quitting or the old history or setting may return.

Atrium removes entries when it detects that you left the room or ignored the other person. A leave and rejoin or an ignore and undo can go unnoticed during a sync gap. If Atrium detects during recovery that someone was removed from your ignore list but can’t tell who, it clears the entire call list.

### Polls

Choose **New poll** or type `/poll Lunch? | Noon | 1 pm`. Use `/poll-hidden` to hide the tally until the poll ends. Votes are room events: anyone who can read the events can inspect them. Hidden results do not make voting anonymous.

Atrium creates single-choice polls and accepts multiple selections on polls that allow them. It uses the [experimental MSC3381 format](../sdk/poll.blood). Voting and closing need a synced poll with no known gaps in its history.

### Send later

Write a new text message in a synced, unencrypted room and choose **Send later**. The available delays depend on the homeserver. A server that supports [Matrix delayed events](https://spec.matrix.org/v1.20/client-server-api/#delayed-events) can deliver the message while Atrium is closed. Atrium never falls back to sending it immediately.

Reopen **Send later** and choose **Review** to check a message scheduled on this device, send it now or cancel delivery. If the server didn’t acknowledge the request, check the room before sending again. Dismissing a warning leaves the server’s schedule untouched.

## Offline delivery

After setup, Atrium opens saved history and drafts before contacting the homeserver. It resumes sync from the last saved position and retries any unpublished device keys.

The [outbox](../app/journal.blood) saves text, replies, edits, polls, stickers and attachments. It also saves room and thread drafts and active reply targets. Reactions, receipts and other room actions use separate delivery paths.

Queued messages appear immediately. Atrium waits for a successful save and sync before sending. In a newly joined room, you can draft a message while Atrium fetches the encryption settings.

Atrium [checks room membership and encryption](../app/send_state.blood) with the homeserver before sharing room keys for the first time, replaying a delayed send or uploading a file. If someone has left, Atrium retires the shared key. Review the room before retrying a message marked **Not sent**. Atrium also rechecks the room when sync is catching up. Other live text sends use the latest synced state. Matrix can still accept a room change between a check and a send.

In an encrypted room with other members, Atrium needs to share the room key with at least one of their devices before sending. If no device is available, check that the other person has finished signing in and retry. A successful send does not guarantee every member can decrypt it.

After a network failure, Atrium retries once when sync succeeds. A matching sync event confirms the message even if the send response was lost. For a failed send:

- **Retry** reuses the [transaction ID](https://spec.matrix.org/v1.20/client-server-api/#transaction-identifiers). The message moves below newer arrivals until sync establishes its position.
- **Edit** returns the text to the composer. Sending the revision starts a new transaction.
- **Discard** removes the pending message.

Wait for confirmation before replying or reacting to a pending message. Leaving a room clears its queued sends once the server confirms the leave. If leaving fails, your draft stays available.

The outbox holds up to **128 MiB** of pending files across all rooms. After saving an upload’s media URL, Atrium can retry the message without uploading the file again. A crash before that save can repeat the upload. Only the message request carries a transaction ID.

### Cancel an attachment

The strip above the composer shows the file size and stage for uploads in this room, including thread replies. Use the counter to switch files. **Cancel** stops Atrium from sending the room message while the button is available. An upload already in progress can finish and leave a file on the homeserver.

Wait for **Saving cancellation…** to clear. If you see **Cancel not saved**, choose **Retry** before quitting. Restarting with an older outbox can send the attachment. Once Atrium dispatches the room message, it can no longer cancel it. **Delivery unconfirmed** means the message may have arrived. Check the room before sending a new copy.

If a room is upgraded, Atrium stops sending to the old room. Check the proposed replacement before joining. Drafts, interrupted edits and failed sends stay with the original room. Atrium never forwards them to the replacement.

## Organize conversations

Open a joined room and press `⌘⇧A` for the Command Palette. Type `mentions` or `dms` to jump to an Inbox filter. Try `photos`, `profiles`, `keyboard` or `emoji settings` to open the corresponding view. Gallery downloads follow your media settings. **Enter a location** and **Room settings** open forms for review.

- **Pin conversation** puts the room at the top of the quick switcher (`⌘K`) when the search field is empty. Pinned rooms keep their unread and mention badges. Choose **Unpin conversation** to free one of the 12 slots.
- **Create collection…** lets you name a private group (up to 64 UTF-8 bytes). Choose **Add current conversation** to put the open room in it.
- **My collections** opens your groups. Choose one to open a room, add or remove the current conversation, or rename or delete the collection. Deleting a collection keeps every conversation. You can create up to 16 collections with 64 rooms each.

Atrium keeps [pins and collections](../app/room_library.blood) in this Matrix device’s encrypted journal. Other devices don’t receive them. Favourites, spaces and pinned messages stay unchanged. Leaving a room or confirming an upgrade removes the old room from your pins and collections.

## Catching up

Open **Inbox** in the sidebar. Use ↑ and ↓ to select an item and Enter to open it. Choose **Unread** to find unread rooms. Marking a room read or unread syncs the flag across your devices.

- **Direct messages** shows incoming messages. Inbox hides message text for known DMs, including saved items. If the server fails to record a DM you created or accepted here, the encrypted journal keeps its room ID so previews stay hidden after restart.
- **Followed Threads** shows cached replies to threads Atrium knows you follow in this session. After restarting, open a thread to refresh its subscription.

The [Inbox](../app/inbox.blood) shows up to 100 items per filter. Recent activity skips muted rooms and checks the [latest 96 cached events per room](../sdk/inbox_store.blood). The **Mentions** filter requires Matrix mention metadata. The **Replies** filter requires the original message in the cache. Use **Threads** for older conversations.

Use a message’s menu to **Save to Inbox** or set a reminder for one hour or 24 hours. Reminders appear in Atrium while it’s open. The encrypted journal on this device stores references to messages. If the sender edits or removes a message, the saved item follows the change.

To ignore someone, open the room’s member list and confirm **Ignore**. To undo this, use Settings. Ignoring someone also hides their messages in reply previews and search results.

In a thread, choose **Follow** or **Unfollow** to update your subscription on a server that advertises MSC4306. Atrium checks the subscription when you open the thread. After an uncertain response, reopen it to check the server’s decision.

To silence alerts for replies, including mentions, choose **Mute** under **Alerts on this device** in the thread. Atrium must be able to identify the reply’s thread. **Unmute** restores alerts. These choices stay in the encrypted journal, leave your subscription unchanged and expire when Atrium detects you’ve left the room.

### Check another profile’s Inbox

Open [two signed-in profiles](#use-two-accounts-at-once) under the same computer login. Use **Ctrl** on Linux or **Cmd** on macOS.

1. In each window open **Inbox** (`Ctrl/Cmd+Shift+I` by default), then **Other profiles** (`Ctrl/Cmd+Shift+H`).
2. Use **←** and **→** to choose the other profile. Check the names and choose **Share and view totals** (`Ctrl/Cmd+Enter`) in both windows. Leave both panels open.
3. Choose **Refresh** (`Ctrl/Cmd+R`) in the window where you want the counts. It shows unread rooms, invitations, mentions and replies. The categories can overlap. A dash means you have no current count. Each refresh gives you a snapshot for up to 30 seconds.
4. Choose **Switch to Inbox** (`Ctrl/Cmd+O`) while the snapshot is current to end sharing and request focus in the other window. If your desktop keeps the first window active, switch windows manually.

The [local response](../app/inbox_totals.blood) contains the four counts and a partial-scan flag. It leaves room names, messages and account IDs in their original profile. Counts stop at **100+**. A partial snapshot covers the first 512 cached rooms. Mentions and replies use the same recent history as Inbox.

Approval lasts up to two minutes. **Stop sharing** or **Esc** closes the panel. Hiding the window or changing accounts also ends approval. A snapshot already visible in the other window can remain until its 30 seconds are up. Refreshing never starts a closed profile.

## Search this device

Typing in the search drawer searches cached messages, including decrypted history. Neither changing scope nor pressing Enter submits the query to your homeserver. Choose **New local search** or start with `/local` to use filters and keep server search disabled. For example:

```text
/local from:@alex:example.org since:2026-03-01 before:2026-04-01 budget
/local has:file thread:yes
```

Use `in:!room:example.org` in **All Rooms** to limit results to a joined room. `has:` accepts `media`, `file` and `attachment`. `thread:` accepts `yes`, `no` and a thread root event ID. **Save** keeps up to nine searches in this device’s encrypted journal.

### Send a search to another running profile

Open and sign in to [both profiles](#use-two-accounts-at-once) under the same computer login before you start. Each window searches its own cached history, including decrypted messages. The shortcuts below use **Ctrl** on Linux and **Cmd** on macOS.

1. In the first window, open **Search All Rooms / Recherche globale** (`Ctrl/Cmd+Shift+F`). In an empty drawer choose **New local search / Recherche locale** (`Ctrl/Cmd+S`) and enter a term or filter. You can also use an existing `/local` search.
2. Choose **Send to profile… / Vers un profil…** (`Ctrl/Cmd+Shift+H`). Use **↑** or **↓** and **Enter** to select a saved profile (`Ctrl/Cmd+1` to `Ctrl/Cmd+9` for the first nine). Selecting a name sends nothing.
3. Check the destination and the entire filter, including names and IDs. With **This Room**, the filter includes the room ID as `in:`. Choose **Send search / Envoyer la recherche** (`Ctrl/Cmd+Enter`) to disclose that filter to the other profile. **Esc** cancels before sending.
4. Switch to the other window. The notification hides the filter. Open **Profiles / Profils** (`Ctrl/Cmd+Shift+N`), then **Review search / Examiner la recherche** (`Ctrl/Cmd+Shift+H`). Check the source profile and filter. Choose **Open search here / Ouvrir la recherche ici** (`Ctrl/Cmd+Enter`) or **Decline / Refuser** (`Ctrl/Cmd+D`). **Esc** closes the review but leaves the offer pending until it expires.

You have one minute to choose a profile and confirm. The other window has one minute from receipt to accept or decline. Delivery has a one-second timeout. If delivery is unconfirmed, check the other window before trying again. A closed profile stays closed. If it restarted or changed accounts during review, start a new review.

The [filter](../app/profile_query.blood) must fit on one line (up to 3,840 UTF-8 bytes after `/local `, including any added room ID). Each profile can have one incoming offer at a time. The sender sees a delivery confirmation but no acceptance or results. The recipient must be able to search any specified room. Accepting opens an unsaved local search. Sending, opening or editing the filter never submits it to a homeserver. Results and saved searches stay with each profile.

### Include homeserver results

For a regular search, check the query and room scope before choosing **Search on homeserver**. Atrium sends the query and any room filter, then combines server matches with local results. Choose **More server results** for each additional page, up to four pages of 30 server results each. **Retry** keeps the results you already have. Refine the query if you reach the limit.

## Invitations and shared rooms

To look inside a room before joining, open **Join Room** while signed in. Choose **Preview** or press **Shift+Enter**. In a world-readable room you can browse up to ten recent text messages with **↑** and **↓**. Atrium checks again while the preview is open.

Open **Settings → Notifications & Privacy → Room invitations** and choose **Refresh**. On a compatible server you can request **Block all invites** or **Restore normal delivery**. A saved preference confirms the server stored it. Enforcement is optional, and ignored users stay ignored.

Choose **Shared rooms…** from a member’s actions to see rooms you both belong to. Select a room to open it. Atrium stops after 200 rooms or 20 pages. The server may hide the list or omit this feature.

## Compare device keys

Open **Settings → Security & E2EE → Compare device keys**. Choose **Find my devices**, then **Compare** beside another device on your account. On the other screen, choose **Accept request** only if you initiated it. Choose **Start comparison** if prompted. Compare all seven emoji or all three numbers, in order, and choose **They match** on both devices. If anything differs, choose **They differ**.

Atrium saves the comparison in this device’s protected storage. **Saved comparisons** lists those records even when you’re offline. Open a device’s details online to check whether both keys still match. If they changed, verify the cause with the other device before choosing **Forget comparison** and starting again.

You can also [compare by QR](recovery.md#compare-by-qr) with a cropped PNG. Comparing a device leaves the account’s cross-signing identity unchanged. To read earlier encrypted messages, use **Unlock History** or [request a backup key](recovery.md#share-a-backup-key) from another signed device.

## Back up room keys

If your account has no recovery setup, [create the first backup](recovery.md#set-up-recovery-for-the-first-time). Under **Settings → Security & E2EE → Automatic encrypted backup**, choose **Use existing backup…**. Enter the Matrix recovery key for that backup, then choose **Verify and enable**. Atrium checks the destination before uploading encrypted copies of your existing and future room keys. Keep the recovery key somewhere safe. Atrium saves a protected progress record so uploads can resume after restart.

Choose **Stop backup** to stop future uploads from this device. Wait for **Off on this device** before quitting. If Atrium cannot save the change, retry it before restarting. Keys already uploaded stay on the server.

## History

When changing history visibility, check the audience for new events. Public history can expose events to non-members; encrypted messages still require keys. If the audience or your permissions change before you save, wait for sync and review again.

Messages stay unread while the window is in the background. Scrolling back to the latest messages marks them read; changing focus alone does not catch up a jump or a thread landing. Opening an uncached search result fetches the surrounding messages. If a thread result leaves the main timeline at its latest row without reading it, choose **Jump to latest** or press **End** in the main timeline to send the main read receipt. This leaves the pending thread lookup intact and sends no thread read receipt. The thread drawer can fetch earlier replies and retry a failed page.

To recover encrypted history, go to **Settings → Security & E2EE** and click **Unlock History**. Use your Matrix recovery key or passphrase to restore room keys from a server backup, or import an exported key file. Atrium can also sign this device if the account has a self-signing key in Matrix secret storage.

When a room key arrives, Atrium decrypts matching messages in place. You can search them without reloading the room.

## What stays on disk

Atrium saves the session and a separate random storage key in macOS Keychain or Linux Secret Service. Each combination of homeserver, user and device has its own directory. The [SQLite cache](../sdk/secure_store.blood) encrypts history, room data and sync tokens. [Device keys](../app/device_storage.blood), drafts, pending messages and upload data use the same [authenticated record format](../sdk/vault.blood).

Preferences, ordinary image caches and files opened for viewing can be readable on disk. Encrypted image downloads stay encrypted in the cache, but opening an attachment or playing a video can create a decrypted copy. Notifications can show message previews. Restoring an older, internally consistent copy of the account can roll back its state.

## Save and sign-in errors

To share desktop details, open **Settings → Sync & Shortcuts → Local diagnostics**. Review the two lines showing the Atrium version, platform and zoom support. **Copy diagnostics** puts just those lines on the clipboard. Atrium sends nothing automatically.

If Atrium cannot open a saved account, unlock the system credential store and check directory permissions and free space. Atrium won’t generate replacement keys for an existing device. Restore the matching credentials and files together. A Matrix recovery key cannot replace the [local storage key](../app/local.blood#L65-L83) in the credential store.

If a save fails, fix the storage problem and click **Retry save** in the sidebar. Retry any message still marked **Not sent** separately. If saving fails during quit, the window stays open. Quitting again within eight seconds can discard unsaved changes. If a pending operation finishes and the warning changes, review the remaining risks. The next quit starts a fresh confirmation.

If the homeserver rejects your current access token, Atrium stops active calls and voice recording. Wait for a fresh sync before starting again.

When a session expires, Atrium tries to refresh it if the server issued a refresh token. A soft logout can let you reopen the same device with your password. You may need to enter your password again or restart a device comparison. If saving fails during recovery, keep Atrium open and retry after fixing storage. Discarding changes or forcing the process to quit can lose drafts and pending messages.

## Demo mode and sign-out

Demo mode keeps the account on disk. Choose **Return to Live Account** in Settings or the Quick Switcher to resume it.

Signing out removes this device’s drafts, outbox, keys and cached files. Quitting waits for local cleanup. If the homeserver hasn’t confirmed sign-out and you quit again within eight seconds, revoke the session from another device.

If cleanup fails, check permissions in the account directory for [your platform](development.md#desktop-support). A leftover `account-<device hash>.deleting` directory can contain opened media. Atrium won’t overwrite it or retry its removal automatically. File deletion cannot guarantee physical erasure.
