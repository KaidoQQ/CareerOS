# Download page

Run `python -m website.build` from the repository root for a local preview with no download. Open website/dist/index.html. Publish only the files generated in website/dist after owner approval. The WebGL compass and local demo use separate self-hosted scripts. The download and FAQ work without JavaScript. No backend, remote fonts, cookies or analytics are required. The demo opens in a separate tab (demo.html) and uses fictional records in memory. Refresh to reset. Reduced motion disables scroll effects. The compass uses the design branch artwork copied to website/src/compass.png.

The site workflow checks the latest public stable GitHub release. The build requires the pinned desktop/update.pub, signed metadata, an exact official GitHub asset URL and matching GitHub SHA-256 digest and size. Any missing or invalid input produces the preparation state. Rebuild whenever the public release changes or is withdrawn. No automatic hosting is configured.

Use `python -m unittest tests.test_website` and `python -m tests.browser.website` to test both states with a fictional release. No installers are executed.

The site bundles the Latin variable WOFF2 fonts Unbounded (wordmark), Bricolage Grotesque (headings) and Manrope (body and controls) from Google Fonts. Keep each matching OFL license with the distributed files. No third-party font requests are made.
