# Windows preview checklist

The Windows preview is a test build. Do not publish the installer produced by the acceptance workflow. It uses the full release build with the verified Microsoft WebView2 loader but expires as an unsigned CI artifact. It is not a trusted release.

## What to test

Use the Desktop installer acceptance workflow on the reviewed commit. Inspect the run and its temporary CareerOS-Windows-x64-test artifact. The second Windows job checks preview.json against the source commit, installer name, size and SHA-256 before testing separate accounts. The manifest checks consistency within a run. It is not a signature.

Test on a clean Windows x64 machine with synthetic data. Review the privacy notice before installation. Leave startup and desktop shortcuts unchecked. Verify launch, data isolation, upgrade, backup recovery and uninstall. The browser helper can attempt CAPTCHA handling. Verify that unresolved challenges stop submission and include the helper in the foundation review. Do not use real accounts for acceptance.

## What to record before requesting approval

1. Save the commit permalink, workflow run URL, version, checksum and Windows test result. Keep local evidence outside Git. Repeat on the actual release candidate because the acceptance build is different.
2. Run `python -m desktop.signpath_check --github` to collect public repository signals and published Windows assets. The command needs GitHub CLI. Download counts do not measure unique users. Add only verifiable public references to independent usage, reviews or discussions. Do not include private correspondence, applicant data or tokens.
3. Review [SignPath conditions](https://signpath.org/terms) with the maintainers. Confirm whether a first Windows preview qualifies and whether the browser workflow and bundled dependencies are acceptable. Confirm contributor MFA, roles, redistribution rights and installer metadata. A clean source scan cannot establish eligibility.
4. Require the owner's explicit approval of the release channel, candidate and public text. Keep the existing strict inventory, publisher and update checks in place. If no eligible artifact exists, stop. Do not create a tag or upload the CI binary to establish a release history.

## Candidate release notes

CareerOS for Windows x64 helps you collect vacancies, prepare CVs and letters, and track applications in a local workspace. Optional integrations support AI drafts, Gmail and Calendar. Web forms may need manual intervention. Installation requires WebView2. Check saved CV paths after migration and verify uncertain submissions before retrying.

Before publication add the exact version, source permalink, build provenance, verification instructions, known issues and links to the [privacy notice](../PRIVACY.md) and [code signing policy](../CODE_SIGNING.md). State the actual signature status. Never imply foundation approval before acceptance.
