# Windows installer signing

This integration is inactive by default. It neither implies Foundation acceptance nor creates a certificate.
Follow [the release policy](../CODE_SIGNING.md) and [the Foundation conditions](https://signpath.org/terms).
The [GitHub connector](https://docs.signpath.io/trusted-build-systems/github) consumes a v4 artifact ID.

## Provisioning

1. Keep the existing protected release tag, exact main commit, CI, strict inventory and
   `desktop-signing` environment approval. Require a human reviewer. Restrict deployments to
   `careeros-v*`. Review repository write permissions, tag bypass and MFA before enabling.
2. Agree a trusted repository, workflow, tag constraints and separate submitter and approver
   roles with the provider. Require manual approval on every request in SignPath. No auto-approval.
   Restrict the artifact configuration to a ZIP with one root-level
   `CareerOS-<version>-windows-x64.exe`. Enforce CareerOS product and matching file and product
   versions. Sign the installer only. Preserve all nested files. Verify a trusted timestamp.
3. In the protected environment set secret `SIGNPATH_API_TOKEN` for submission only and variables
   `SIGNPATH_ORGANIZATION_ID`, `SIGNPATH_PROJECT`, `SIGNPATH_POLICY`, `SIGNPATH_ARTIFACT_CONFIG`,
   `SIGNPATH_SUBJECT` (exact Windows certificate Subject) and `WINDOWS_CERT_SHA256` (leaf DER SHA-256).
   Verify identity independently and commit the same fingerprint in `desktop/publisher.sha256`
   through review. Never infer it from the file awaiting approval. Keep the update key separate.
4. Only after provisioning, select `signpath` with the **repository** variable
   `DESKTOP_SIGNING_PROVIDER`. Empty or `pfx` uses the existing PFX path and its existing
   secrets. Unknown values fail. SignPath failures cannot switch to PFX.
5. The environment guards two jobs for SignPath. Expect to review both deployments as GitHub
   prompts. Compare tag, commit, run, artifact ID, archive digest and installer digest before
   approval. Check the same details in the provider. Refuse mismatches or unexpected retries.
   The action waits up to one hour for a decision. A timeout requires reconciliation in SignPath.

## Verification

The build exports the upload ID and archive SHA-256 separately from the raw installer SHA-256.
The submission runner verifies GitHub metadata and the downloaded file. Only that job needs
Actions read permission. No provider token is passed to the manifest signer.
A fresh runner retrieves both immutable uploads by ID. It permits only checksum and certificate
directory edits, alignment and one appended certificate. It checks Windows trust, timestamp,
code signing usage, exact subject, fingerprint and product metadata before producing the
Ed25519 update manifest. The draft job alone gets contents write. Use hashes from the final
signed assets. Never reuse a test installer hash or the ZIP digest for updates.

Run `python -m unittest tests.test_signpath_guard tests.test_signpath_check tests.test_distribution_inventory`
and actionlint on the release workflow. Before production, exercise rejection, timeout, wrong
publisher, substitution and valid signing with an authorized provider test policy. Confirm the
provider preserves the PE overlay and returns the expected ZIP layout. Test clean installation,
update and rollback. A missing timestamp or an incompatible transformation blocks release.

## Certificate renewal

The installed updater trusts one leaf fingerprint. Replacing the repository pin alone leaves
old installations unable to accept the new certificate. Pause publication. Verify the replacement
out of band, review the new pin, subject and environment values together, then test old and new
clients separately. Use an independently verified manual reinstall for single-pin clients or
ship a separately reviewed transition mechanism before rotation. Check rollback trust explicitly.
Never disable verification or accept both publishers implicitly. For compromise follow the
[incident procedure](../CODE_SIGNING.md).
