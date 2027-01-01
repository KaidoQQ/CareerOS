# Invitation-only Windows downloads

This optional path uses Workers Free, D1 and Google Drive. No R2, public
bucket, public release, third-party analytics or public admin API is needed.
Without BETA_WORKER_ORIGIN the Pages build keeps its original Drive flow.
Never share the new storage folder with testers. Anyone who already has the
old folder link and permission can still use that separate channel.

## Operator setup

1. Use a dedicated Google account and OAuth desktop client with Drive API
   enabled. Authorize only https://www.googleapis.com/auth/drive.file with
   offline access. Create a new, owner-only My Drive folder with files.create
   using this client (mimeType application/vnd.google-apps.folder). The
   original shared beta folder is intentionally rejected. Never reuse an
   application's Gmail token. Monitor OAuth expiry, especially for clients
   in Google testing mode. Do not store credentials in the checkout.
2. In private_download use Wrangler 4 on the Free plan. Run
   `wrangler d1 create careeros-beta`. Copy wrangler.example.toml to
   wrangler.toml, set database_id, verify SITE_ORIGIN and compare PUBLIC_KEY
   with desktop/update.pub. Pick a unique rate limiter namespace.
   Run `wrangler d1 execute careeros-beta --remote --file schema.sql`.
   Use `wrangler secret put NAME` individually for CLIENT_ID, CLIENT_SECRET,
   REFRESH_TOKEN and FOLDER (folder ID). Deploy with `wrangler deploy`.
   Keep request body logging off. The Worker has the same limited Drive
   credential as the publisher, so isolate this account and rotate both
   copies on compromise. The rate limiter is per location and IP, not a
   global quota. Exceeding free limits may interrupt downloads.
3. Bootstrap from a previously signed beta in dist/ containing update.json,
   update.sig and the matching installer. In an isolated environment with
   the dependencies pinned in the private-download job, supply VERSION and
   the four secrets above through the process environment. From the repository
   root run `python -m private_download.publish`. The publisher checks the
   signature and local bytes, checks Drive's digest, then switches release.json.
   Retained revisions and failed uploads use Drive space. Review old files
   manually, preserving current and rollback builds.
4. Test GET /release and build a preview with BETA_WORKER_ORIGIN set to the
   exact https://name.account.workers.dev origin without trailing slash.
   Use `python -m website.build --latest`. Test with a separate staging
   origin and matching SITE_ORIGIN before production. Verify the downloaded
   SHA-256, denial for invalid credentials, revocation and the desktop feed.
5. Protect GitHub environment beta-delivery with reviewer approval and
   protected beta tags. Store the same four secrets prefixed BETA_ there.
   Only after the smoke test set repository variable BETA_WORKER_ORIGIN,
   then dispatch site.yml on main. Future protected beta tags run the
   upload after beta-sign and trigger Pages. Check both workflow results.
   To revert, unset that variable and rebuild Pages with the existing
   BETA_HANDOFF and BETA_FOLDER_SHA256. Disable the Worker to stop direct
   downloads as well. A failed Pages build leaves the previous deployment
   live. A version mismatch rejects exchange until Pages catches up.

## Invitations

Run `python -m private_download.invites --remote --days 7` once per person
from the repository root with Wrangler on PATH. Enter the address privately.
Keep the ID locally and deliver only the code to its intended recipient via a
trusted channel. Revoke with `python -m private_download.invites --remote --revoke ID`.
Omit --remote for local D1. Never run issuance in CI or recorded terminals.

An invitation is reusable for 1–30 days. It proves knowledge of a pair,
not mailbox ownership. Sharing both values shares access. Each POST ticket
is single-use, bound to one installer digest, and valid for 90 seconds.
D1 stores digests, IDs and expiration times. Scheduled cleanup runs hourly.
Revocation cannot recall files already downloaded or stop a stream in progress.
Cloudflare and Google process requests. Do not enable body tracing.
Run `node --test private_download/worker.test.mjs` with Node 24 and
`python -m unittest tests.test_private_download` for offline verification.

## Closed beta applications

Before publishing the new Pages build, apply the idempotent schema.sql to the existing private D1 database, deploy this Worker with its hourly cron, and verify POST /applications from the configured site origin. Use the private D1 console to review unexpired applications ordered by consented. Treat every field as untrusted text. Do not export submissions to repository files or CI logs. The email and GitHub handle are self-reported. Verify ownership separately before issuing a code through the existing invite flow. Duplicate requests keep the original entry and receive the same 202 response. Delete withdrawn requests in D1. No emails are sent by this endpoint.

### Local review panel

The maintainer can run this tool from a trusted checkout on Windows with Python
3.11 + Tk, Node and an authenticated Wrangler 4 installation (or an offline
npx cache). It connects directly to the configured D1 database. It is not
part of the distributed desktop client. No public admin server is started.

Once per database, after schema.sql, install the operator view and trigger.
Check the configured Cloudflare account and database before running these commands.

```powershell
Set-Location private_download
npx --offline wrangler d1 execute careeros-beta --remote --file review.sql
Set-Location ..
python -m private_download.review
```

The queue shows the oldest pending submissions first, 25 per page. New rows
appear after their creation second. Confirm the recipient independently.
Approval removes the request and creates a seven-day invitation atomically.
Save the code and revocation ID before closing the one-time window. Send
the code privately. Rejecting permanently deletes the request. Neither
operation sends email. A duplicate decision or expired request fails.

If a connection drops during a decision, refresh before taking further action.
Do not retry blindly. If an invitation was created and its code was lost,
check the private D1 invite records and revoke the matching ID before replacing it.
Never share the console output, a screenshot of the queue, or invitation codes.

## Aggregate counts

Apply schema.sql to D1 before deploying the Worker, then deploy Pages. Open
the local review panel and choose Статистика for the last 30 UTC days.
No public reporting endpoint exists. The daily cleanup retains 90 UTC dates.

Use `?utm_source=linkedin`, reddit, devto, github, hn or producthunt.
Unknown or absent tags become `other`. Only the bucket is carried on links
between the homepage and beta. The offline demo sends nothing. Its column
counts link clicks, not successful loads or completed sessions.

The ratio divides newly inserted requests by beta page loads in the same
source bucket. Reloads, automated requests, privacy controls, network errors
and rate limits can skew it. Never interpret it as a fraction of unique users.
No visitor IDs or tracking cookies are set. DNT, GPC and `?metrics=off`
skip reporting. The request source is not stored with application records.
