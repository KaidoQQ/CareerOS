# CareerOS code signing policy

Windows publisher signing is pending. No certificate or sponsorship is claimed. Development builds are for testing. A successful CI run alone does not make an installer an official release.

## Who can request signing?

Contributors propose changes in pull requests. The repository owner, @KaidoQQ, reviews release requests and is responsible for approving signing and publication. Contributors cannot request signatures for third-party binaries, arbitrary uploads or personal builds. Report suspected abuse to the owner via the repository without posting keys, credentials or private logs.

## What is eligible?

See the [privacy policy](PRIVACY.md) for network access and opt-out controls. The [desktop preview checklist](desktop/PREVIEW.md) describes the evidence required before proposing a release.

Only the versioned CareerOS Windows x64 installer produced by the desktop release workflow is eligible. Before approval, the owner must check the protected release tag against main, review the source changes, tests, component inventory and installer digest, and confirm the pinned publisher identity. Unresolved redistribution or integrity checks block release.

## How is a release approved?

The desktop-signing environment must require owner approval. Do not approve a mismatched artifact or bypass a failed check. The signing job checks the installer name and SHA-256 digest. Windows Authenticode identifies the publisher. A separate Ed25519 signature protects update metadata. Neither a checksum nor the update signature alone establishes a trusted Windows publisher.

The workflow creates a draft on GitHub Releases. Before publication the owner must verify the Windows signature, publisher, timestamp, signed update metadata and installation on a clean Windows system. The application must reject invalid updates. Do not distribute unsigned previews through the stable download button.

## What if a signature is suspect?

Stop installation and record the release URL, version and file digest. Open a GitHub issue with those public details only. The owner must pause signing, investigate workflow logs and artifact provenance, withdraw affected downloads, contact the signing provider for revocation where necessary and publish remediation instructions before resuming releases.

See [Windows installer signing](desktop/SIGNPATH.md) for provider configuration, approval and certificate rotation.
