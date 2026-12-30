# Download page

Run `python -m website.build` from the repository root for a local preview with no download. Open website/dist/index.html. Publish only the files generated in website/dist after owner approval. The WebGL compass and local demo use separate self-hosted scripts. The download and FAQ work without JavaScript. No backend, remote fonts, cookies or analytics are required. The demo opens in the current tab (demo.html) and uses fictional records in memory. Refresh to reset. Back to site returns to the previous CareerOS page or opens the homepage for a direct visit. The compass rotates counterclockwise, speeds up on scroll and pauses offscreen. Reduced motion disables rotation and scroll effects. The compass uses the design branch artwork copied to website/src/compass.png.

The site workflow checks the latest public stable GitHub release. The build requires the pinned desktop/update.pub, signed metadata, an exact official GitHub asset URL and matching GitHub SHA-256 digest and size. Any missing or invalid input produces the preparation state. Rebuild whenever the public release changes or is withdrawn. The Pages workflow deploys only from main, after website tests. Release changes request a fresh main build. A daily rebuild and manual dispatch provide recovery. Before enabling automatic hosting, select GitHub Actions as the Pages source and allow main deployments in the github-pages environment. Keep the existing branch as a fallback.

Use `python -m unittest tests.test_website` and `python -m tests.browser.website` to test both states with a fictional release. No installers are executed.

The site bundles the Latin variable WOFF2 fonts Unbounded (wordmark), Bricolage Grotesque (headings) and Manrope (body and controls) from Google Fonts. Keep each matching OFL license with the distributed files. No third-party font requests are made.

## Closed beta activation

Only the invited Windows tester page can show a restricted Google Drive link.
The repository variable BETA_FOLDER_SHA256 pins the SHA-256 of the approved
folder ID (ASCII without newline). The beta delivery CLI in desktop/README.md
prepares the signed metadata. After verifying the Drive permissions and upload,
run these commands in PowerShell from the repository root, substituting the
verified output directory.

```powershell
gh variable set BETA_HANDOFF --body (Get-Content OUTPUT/site-record.json -Raw)
gh workflow run site.yml --ref main
```

The page checks the signature, beta version, filename and folder pin. Invalid
or missing metadata leaves the beta button disabled and shows the same
availability on the home page. The site also writes beta-update.json for
the Windows client. It contains only the signed manifest and signature
when active, or an empty JSON object when inactive. No credentials or installer are included
in the website. Access control belongs to Drive. To suspend delivery, revoke
Drive access first, delete BETA_HANDOFF and rerun site.yml. A GitHub release
draft alone never enables downloads. A publicly published stable release uses
the separate latest-release flow.
