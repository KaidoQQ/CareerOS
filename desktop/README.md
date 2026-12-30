# CareerOS Desktop for Windows

## Distribution inventory

A full build generates `desktop/out/compliance/components.json` and
`THIRD_PARTY_NOTICES.txt`. These generated files ship with the application.
Keep them out of source control. The backend-only test build lacks the Rust
shell and does not produce release evidence.

Run `python -m desktop.inventory verify` in the same build environment. This
reconstructs the inventory from the PyInstaller archives' tables of contents,
installed distribution metadata, esbuild output inputs, Cargo compiler messages
and staged file hashes. It compares both generated files. The hosted Windows
installer test also compares the installed shell, runtime and notices. Cargo
library artifacts include build dependencies and are candidates for linkage.
They do not prove which code survived the linker. The Inno engine is tracked
separately from the installed application. Generated uninstall files, WebView2
provided by Windows and user-installed browsers are not application inputs.

Before a tagged release run `python -m desktop.inventory verify --strict`.
Unresolved components block the signing handoff. Inspect each component's
source, version, notices, changes and bundled dependencies. Confirm redistribution
rights, any source obligations and absence of commercial dual licensing.
Do not assume that a DLL qualifies as a system library based on its name.
See the [SignPath Foundation terms](https://signpath.org/terms).

Prefer fixing missing metadata and supplying notices at the source.
For missing upstream texts, add the original UTF-8 documents under
`desktop/notices/`. In `supplements.json` record their SHA-256 digests,
public origin and the component fingerprint **before** supplementation.
Build again and review the **new** fingerprint before recording a decision.
A changed payload skips the supplement. A changed document fails the build.
Supplying a notice never grants approval on its own.

For MPL packages, compare the published archive with the actual build inputs.
Record the exact source URL and SHA-256 in the supplement and review entry.
The inventory fingerprints the extracted Rust source tree, excluding Cargo's
`.cargo-ok` marker. Compare Python wheels with the matching source release
before renewing a decision. PyNose must ship as external Python modules under
`runtime/_internal/nose`. Run the frozen runtime with `--doctor` and check
that a compatible replacement loads from a disposable copy of the build.

For PyInstaller, its community hooks and pywin32, review the actual embedded
module names and the applicable licenses in the pinned wheels. Check the
bootloader and pywintypes DLL separately from Python module hashes. The
Windows origin labels describe where the packager found a file, without
recording build-machine paths. They do not establish redistribution rights.
Files copied from unrelated Windows app packages cannot be approved.

Use Node.js 24.24.0 for parity with Windows CI. To supply an isolated copy
for packaging, pass its absolute path to the build script via `-NodeBinary`.
Download the Windows-build-inventory artifact from the installer workflow.
Run `python -m desktop.compare_inventory desktop/out/compliance/components.json path/to/ci/components.json`.
Compare the same commit, Python version and build target. MSVC and GNU Rust
builds may include different build dependencies. Each reviewed variant
pins an entire fingerprint, including installer metadata and notice bytes.

The Windows installer uses Inno Setup by Jordan Russell and Martijn Laan.
Keep upstream copyright notices and website addresses intact. See the
[Inno Setup license](https://jrsoftware.org/files/is/license.txt).
Verified provenance does not imply SignPath eligibility. Unresolved policy
questions still block strict verification.

Windows 10/11 supplies the Universal CRT and API sets. Install or repair the
[Microsoft Visual C++ v14 x64 runtime](https://aka.ms/vc14/vc_redist.x64.exe)
before setup if either system VCRuntime DLL is missing or older than
14.38.33126. Setup checks both files before changing the workspace. It does
not download software or request elevation. Review this minimum whenever
upgrading the compiler or the packaged interpreter.

For cases
requiring a documented exception, approved records in
`desktop/distribution-review.json` are keyed by the exact component ID.
Each value needs `fingerprint` from the generated `review_keys`, `basis`
(`open-source` or `system-library`), a public HTTPS `evidence` link and
`no_commercial_dual_license` set to true. Never grant blanket exceptions.
The fingerprint covers the declaration, notice hashes and directly attributed
files. Recheck embedded dependencies when changing toolchains. Metadata alone
cannot establish legal eligibility. No exceptions are granted by default.

For Cargo and PyPI, specify the license choice, exact archive URL and archive
SHA-256. Review upstream license and notice files before adding a record.
For alternative licenses record the chosen terms. For cumulative licenses
retain all required texts. Check commercial dual licensing separately.
The offline verifier compares the Cargo checksum with the locked crate.
For a Python wheel it compares the installed package's Python and native
modules with the reviewed wheel using `modules_sha256` (SHA-256 of the
canonical JSON map of wheel-relative paths to SHA-256 values for .py and
.pyd files). The wheel archive hash documents the original review. Builds
do not download the archive again. A new wheel or platform may need review.

The generated inventory retains original flags under `components`, matched
decisions under `reviewed` and outstanding fingerprints under `review_keys`.
Review records can resolve only the license flag for these packages. Missing
notices, separate native binaries and system-library questions remain blocking.
The notice file includes the selected licenses along with the upstream texts.

Only the exact versioned CareerOS installer whose SHA-256 matches the package
job can enter the Windows signing step. Do not sign third-party executables
or individual libraries. A manual branch rehearsal never signs or publishes.

## Build

Build on Windows x64 with WebView2, Rust MSVC and the C++ build tools, Node 24, and an isolated Python 3.11 environment. From the repository root run

```powershell
python -m pip install -c desktop/constraints-win.txt -r requirements.txt pyinstaller==6.22.3 psutil
npm ci --prefix frontend
./desktop/build_full.ps1
python -m tests.desktop_runtime desktop/out/runtime/runtime.exe
python -m tests.desktop_smoke desktop/out/CareerOS.exe
```

Keep CareerOS.exe beside the entire runtime directory. The preview has its own build script and separate storage. Browser automation requires a compatible installed browser. The desktop bundle includes the Playwright driver and Node for local scoring.

On first launch choose a new workspace or a trusted, stopped single-user installation. Existing CV paths must remain accessible. Check the imported history and uncertain sends. Reconnect Gmail and reconfigure schedules manually. Never import account server data. Desktop data, including the last active draft, remains in %LOCALAPPDATA%\CareerOS\workspace. Protect this directory as personal data.

Run the following commands from desktop/out in a terminal.

* `runtime/runtime.exe --doctor` checks resources, driver, worker startup and local scoring.
* `runtime/runtime.exe --credentials` sets provider and OAuth client values in the Windows vault. Use your own Google desktop OAuth client.
* `runtime/runtime.exe --review` releases the import hold after explicit confirmation. It does not send anything.
* For Codex or Claude configure the absolute path to `runtime/runtime.exe` as the stdio command with one argument `--mcp`. Complete first launch before connecting. The first client owns the service lifetime. If it exits, reopen the window or reconnect the client.
* Close the window and MCP before switching data. `runtime/runtime.exe --retire` moves the current workspace aside and prints its path. To undo, move any newer workspace aside first, then run `runtime/runtime.exe --reinstate "PATH"` using the previous path. Retired directories still contain personal data.

## Windows installer

The installer acceptance workflow builds an unsigned x64 test package with Inno Setup 6 on a disposable Windows runner. To compile locally after the full build, run `ISCC.exe desktop/installer.iss`. Use a clean staging directory and only the generated CareerOS.exe and runtime files. Do not distribute unsigned test packages as official releases.

Setup uses the current Windows user account. Start Menu integration is automatic. The desktop shortcut and startup at sign-in are opt-in. Exit the application and all MCP clients before an upgrade. Standard uninstall keeps your workspace. Interactive uninstall has a second confirmation for permanently deleting recognized desktop workspaces, their backups and desktop credentials. External CV files, shared backup keys and Google account permissions are outside that operation.

Choose No in the close prompt to keep the service in the notification area. Open the tray menu to show the window or quit. Closing during an active submission can interrupt it. Check the history before any retry.

Use Diagnostics to check local components, Alt+Left/Right for navigation, Ctrl+K for search, and Ctrl+plus/minus or Ctrl+0 for zoom. Run `runtime/runtime.exe --check-forms` to validate offline filling against a synthetic HTML form in an installed browser.

## Release controls

Use a protected tag in the form `careeros-v0.1.0` on a commit already in main. Match the version in the Tauri configuration and update CHANGELOG.md before tagging. A manual workflow run only rehearses the gates. Never upload a private beta to a public Actions artifact. The release workflow tests and builds on a clean Windows runner and creates a draft only after signing. The repository owner decides when to publish.

Before enabling signing, restrict the desktop-signing environment to approved release tags and reviewers. Configure WINDOWS_SIGNING_PFX_BASE64 and WINDOWS_SIGNING_PASSWORD as environment secrets for a compatible Windows signing certificate. Pin the certificate hash in the WINDOWS_CERT_SHA256 variable. For a hardware-backed signing service replace sign.ps1 with the provider's signing step. Separately provision UPDATE_SIGNING_KEY as an environment secret containing a base64-encoded raw Ed25519 private key. Commit only its base64 raw public key in desktop/update.pub after independent verification. Never provide either private key to PR jobs. Missing signing material blocks a draft.

Automatic downloads and execution are disabled. Once the public key ships, `runtime/runtime.exe --verify-update PATH` checks a release directory containing the signed manifest, signature and installer. Verify Windows publisher identity separately. Close all windows and MCP clients before running the installer. Existing installations with upgrade support create a verified encrypted checkpoint before changing files. If recovery is needed, close all clients and run `runtime/runtime.exe --restore-upgrade` from a compatible build. Confirm explicitly. The current workspace is archived and the restored copy starts on hold. Review external CV paths and reconcile sends before releasing the hold. Keep the previous signed installer separately. This recovery command restores data only.

## Inspecting a candidate for SignPath

Run `python -m desktop.signpath_check` from the repository root for offline
source checks. Add `--github` to read up to 100 releases via the GitHub CLI.
On Windows, use `--app-dir <installation-directory>` and
`--installer <path-to-setup.exe>` to inspect product metadata without
launching either binary. The command prints to stdout and submits nothing.

The checks identify literal references in source files. A policy mention,
runner label or published asset alone cannot establish compliance. Review
the [Foundation terms](https://signpath.org/terms) and
[GitHub integration requirements](https://docs.signpath.io/trusted-build-systems/github)
against the actual release workflow and package contents.

## Checking for a Windows update

The installed version selects the channel. A stable build (`X.Y.Z`) reads
`latest/download/update.json` and `update.sig` on GitHub Releases. A beta
(`X.Y.Z-beta.N`, N from 1 to 65535) reads signed metadata from
`https://kaidoqq.github.io/CareerOS/beta-update.json`. A draft alone does
not enable downloads. The client rejects cross-channel updates, including
correctly signed ones.

Open **About CareerOS → Updates** for a manual check, release notes and
the last ten observed versions. Background checks are off by default.
Opt in to daily or weekly checks while the desktop app is running.
Checks send no profile data and never download an installer. Hiding a
version clears its badge until a manual check or a newer release.

Use **Download** on stable. For the private beta, open the beta link, sign
in with the invited Google account in your browser and choose the downloaded
installer in CareerOS. The app verifies the file against the signed manifest.
Google credentials stay in the browser.

Save work and disconnect MCP before choosing **Install → Install on quit**.
You can cancel before quitting. Confirm the full exit from CareerOS to launch
the installer. Minimizing to the tray, losing the backend or restarting the
app cannot replay the approval. Launch requires a one-use handoff valid
for 90 seconds, a fresh verification and an inactive workspace. Setup creates
and verifies an encrypted checkpoint before replacing an existing version.
If interrupted, reopen CareerOS to inspect the outcome. See **Returning to
the previous version** before attempting recovery.

* `runtime.exe --check-update` verifies the manifest against the embedded
  Ed25519 public key and compares numeric versions.
* On stable, `runtime.exe --download-update` stages a newer package in
  `%LOCALAPPDATA%\CareerOS\updates\<version>` after verifying the signature,
  canonical filename, byte count and SHA-256. Stable also requires a trusted
  Authenticode signature, timestamp and pinned publisher. Beta installers
  can appear as an unknown publisher in Windows. Keep OS protections enabled.
* `runtime.exe --verify-update <folder>` repeats verification offline before
  a manual install. Close the app and MCP clients first.

### Beta release rehearsal and approval

Run Desktop release manually with `beta_number` (for example `2`). The
workflow stamps a disposable checkout with the configured base version plus
`-beta.2`, builds the Windows installer, runs acceptance tests and signs test
metadata using an ephemeral key. It cannot publish a draft or use the real key.
Legacy preview installers may display beta.1 while reporting a stable core
internally. Do not expect those builds to discover beta updates automatically.

For a real candidate, a protected tag `careeros-vX.Y.Z-beta.N` must point to
the current main tip and match the configured base. A Windows job verifies
the full payload, embedded notices and six exact beta redistribution
decisions in `desktop/beta-distribution.json`. These decisions apply only to
the pinned binaries and notices. A new component or changed fingerprint
requires separate review. They do not constitute SignPath approval.
Stable tags retain the original strict inventory and PFX or SignPath checks.

The beta package goes directly to a draft prerelease accessible to repository
writers. The desktop-signing environment requires owner approval. Its job
checks the draft ID, prerelease status and build digest before signing the
manifest. Leave this draft unpublished. Do not use the public Windows smoke
workflow or public release artifacts to deliver a closed candidate.

### Hand off a private Windows beta

1. After approval, run `python -m desktop.beta_delivery X.Y.Z-beta.N FOLDER_ID OUTPUT`
   with authenticated GitHub CLI access and a new local directory outside
   the repository. This exports only the expected files and checks Ed25519,
   version, name, size and digest. Never execute the installer in CI.
2. Use a dedicated restricted Drive folder. Confirm general access is Restricted,
   disable resharing by editors and grant Viewer only to invited accounts.
   Upload the verified installer, update.json and update.sig. Keep site-record.json
   local. Remove obsolete builds from this folder. Verify the uploaded SHA-256,
   check the link in an anonymous window and test with an invited account.
3. Download all three files through an invited account into a new empty
   directory. Before activation, compare the copy with the original export.
   Use the approved repository variable for the pin, independently of the link.

   ```powershell
   $pin = gh variable get BETA_FOLDER_SHA256
   python -m desktop.beta_delivery X.Y.Z-beta.N FOLDER_ID OUTPUT --verify-download COPY --folder-pin $pin
   ```

   A successful check only confirms the files. Confirm anonymous access
   is denied separately. Use the site activation steps in website/README.md.
   The folder URL and hash are public after activation. Access control is on
   Drive. Revoking a grant cannot recall previously downloaded copies.

For production, commit the SHA-256 fingerprint of the publisher certificate
as a single 64-character hexadecimal line in `desktop/publisher.sha256`.
Set the matching environment variable WINDOWS_CERT_SHA256 in desktop-signing.
Keep the certificate private key outside the repository. The protected tag
must point to the current main commit. Review the workflow and release commit
before approving the environment. The workflow prepares a draft only.
Changes of publisher or update key require a separately trusted upgrade path.

## Recovery on a replacement computer

Close CareerOS and all MCP clients first. Use the installed runtime directory.
Run `runtime.exe --snapshot` on the source machine. Copy the entire printed
snapshot directory to the destination. Export the backup key separately with
`runtime.exe --export-recovery-key E:\protected\recovery.key`. Use encrypted,
private offline media. This key can open other backups made with the same key.
Never put it in a ticket, CI artifact or the same storage as the snapshot.
Existing key files are never overwritten.

On the replacement computer, install CareerOS and run the following command
before initializing a workspace, using paths to your own trusted files.

```powershell
.\runtime.exe --recover "D:\transfer\snapshot-folder" "E:\protected\recovery.key"
```

The destination retains its own backup key. The import checks the snapshot,
schema and history and puts outbound operations on hold. Reconnect Gmail,
reconfigure provider credentials, inspect external CV paths and reconcile
messages with the provider before running `runtime.exe --review`. Anything
after the snapshot may be missing, including records of successful sends.
The output reports snapshot time and local restore duration. Include transfer,
provisioning and manual review when measuring total recovery time.

## Returning to the previous version

Keep the previous signed installer together with its update.json and update.sig.
Back up the current workspace separately. With CareerOS and MCP closed, run
`runtime.exe --rollback-package D:\previous` and confirm with RESTORE. Requires
the embedded release verification key and the matching upgrade checkpoint.
The command verifies the signed manifest and installer, archives the newer
workspace and restores data on hold. It never executes the installer. Verify
the Windows publisher signature independently before removing the newer app,
retaining its data and installing the verified previous version. Stop if the
publisher, version or integrity check fails. The older data-only
`--restore-upgrade` command cannot verify a release package.

## Private beta rehearsal

Use an isolated Windows profile, synthetic records and an approved private
distribution channel. Verify the publisher first. Do not send applications,
connect personal accounts or share logs, CVs or credentials. Check setup,
first launch, navigation, search, draft editing, restart, recovery and uninstall.
Keep a disposable copy of the test runtime for feedback after uninstall.
Run `runtime.exe --beta-feedback` to print a voluntary JSON summary. Review it
before sharing privately. No automatic upload occurs. Stop testing on data loss,
profile crossover, unexpected network submissions or a package mismatch.

## Verify the installer on a disposable Windows x64 VM

Use a fresh Windows 10 or 11 x64 snapshot with WebView2 and an ordinary
local user. Do not use a personal profile. Before disconnecting the VM,
install the Microsoft Visual C++ x64 prerequisite if prompted by setup.
Keep the VM offline during the application check. To prepare a test kit on
the host, download the unsigned Windows test artifact and run
`./desktop/prepare-vm.ps1 -Artifact <folder> -Destination <new-folder>`
from the matching checkout. Compare the printed SHA-256 with the workflow
manifest. Transfer the resulting folder to the guest. Open Windows PowerShell
there and run the following command.

```powershell
powershell.exe -NoProfile -File .\standard-user.ps1 -CleanVM
```

The probe refuses administrator sessions, existing CareerOS workspaces and
development commands on PATH (including Python Store aliases). It checks
WebView2, installs under a Unicode directory with a space, starts the bundled
runtime, initializes a synthetic workspace, runs an in-place reinstall,
uninstalls and reinstalls, and checks the database digest. Require exit code 0.
Launch CareerOS from Start, verify the dashboard and diagnostics, then close
and reopen it. Revert the snapshot when finished.

The installer workflow runs the same runtime checks on a second Windows
runner with two disposable accounts and a restricted PATH. Hosted runners
have preinstalled tools. They cannot establish that a stock Windows client
will work without those tools. The packaged WebView2 checks run separately.

## Offline integration tests

Run `python -m unittest tests.test_desktop_google tests.test_desktop_ai` and
`python -m tests.desktop_runtime` from the repository root. Gmail and AI use
test doubles. MCP uses a real stdio client and a temporary workspace.
Pass a packaged runtime path to the second command to test the frozen build.

## Closed beta acceptance

Run the Windows beta upgrade workflow on a disposable hosted runner.
It builds separate beta.2 and beta.3 installers from the selected source,
checks the installed versions, probes a blocked upgrade with a live read-only
MCP session, verifies the database and upgrade checkpoint after disconnect,
and starts the installed desktop shell. It does not publish binaries or
use the signing key. Run the release workflow separately for a real draft.
Give invited users the [Windows testing guide](BETA_TESTING.md).
