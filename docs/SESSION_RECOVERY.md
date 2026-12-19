# D17.2 · CareerOS browser recovery

The stable entry point is the launcher. Each workspace remembers its last loopback port separately from endpoint.json. Binding an occupied port falls back to an OS-assigned port. Running the launcher again validates the active endpoint by challenge before opening a tab. No port scanning, public directory or extra daemon is required.

The launcher opens /launch with a single-use fragment valid for 60 seconds. The page strips it and exchanges it for a browser credential in sessionStorage.studioToken. The master credential stays local. A restart invalidates all browser credentials. Do not copy tokens between tabs. The workspace signing key in recovery-key.json is private and excluded from backups. This design assumes a trusted launcher, workspace and browser. It does not defend against an attacker who can read the user's private files or execute script inside the trusted tab.

## React integration

Load the module **during authorized startup** and retain the promise in memory. Do not load scripts after disconnecting. Use the same flow for both unchanged and changed ports.

```js
const bridge = import("/recovery.js");
```

1. On disconnection freeze writes, keep the old tab open and preserve edits in memory. A failed send has unknown status. Never reload the old page, replay writes, send the old session to candidate ports, or fetch a module from a replacement listener.
2. Run start_job_studio.bat. In the **new** authorized tab a user action calls `await (await bridge).issue()`. Show the entire opaque code with a copy button and a 120-second countdown. Never log it or store it in a URL. Keep the ID in memory.
3. In the **old** tab paste the code and explicitly confirm `await (await bridge).deposit(code, {owner, tab, filters, drafts})`. Pass a positive integer owner, tab identifier and two JSON objects. Only include allowlisted form values and filter fields. Exclude credentials, attachments, functions, queue entries and pending actions. Maximum 99,000 UTF-8 bytes. The browser checks the installation signature and encrypts the snapshot before sending it. A resolved deposit is not proof of receipt.
4. Only in the new tab call `await (await bridge).take(id)` sequentially every 1–2 seconds while waiting. Stop on ready, expiry, unmount or error. A successful read consumes the result. Cancel timers and clear codes. Do not discard the old tab until the user verifies the recovered state.
5. Validate owner against the current profile list, tab against the router and drafts against the selected owner and record IDs. Restore as inert local edits with autosave paused. Never spread untrusted JSON into app configuration. Ask before replacing edits. Reconcile history with GET requests before allowing manual submission. No success claim on timeout, no automatic retry after a lost response. If necessary issue a fresh code with explicit consent.

## API

All calls are POST under `/api/recovery/`. No CORS permissions are granted. Same-origin calls require the exact Origin and JSON. Authenticated calls also require X-Studio-Token.

| Route | Request | Result |
|---|---|---|
| login | {ticket} from launcher | {session} once |
| issue | {} authenticated | {id, code, ttl} |
| deposit | text/plain JSON {id, box} from a loopback Origin, no credentials | 204 on acceptance, opaque cross-origin |
| take | {id} authenticated with issuing session | {status:"waiting"} or {status:"ready",state} once |

Invalid, reused or expired confirmations return 403. Up to 16 transfers may be pending. Entries are in memory, expire after 120 seconds from issue and are pruned on access. Restart discards them. No snapshot is written to SQLite.

Run `python -m unittest tests.test_recovery tests.test_mcp_restart` and `python -m tests.browser.recovery`. The latter isolates the module from React. Also test the integrated design with dirty drafts, different profiles, an occupied old port and a dropped submission response.
