# Download page

Run `python -m website.build` from the repository root for a local preview with no download. Open website/dist/index.html. Publish only the four generated files after owner approval. The WebGL compass and local demo use two self-hosted scripts. The download and FAQ work without JavaScript. No backend, remote fonts, cookies or analytics are required. The demo uses fictional records in memory. Refresh to reset. Reduced motion disables scroll effects. The compass uses the design branch artwork copied to website/src/compass.png.

The site workflow checks the latest public stable GitHub release. The build requires the pinned desktop/update.pub, signed metadata, an exact official GitHub asset URL and matching GitHub SHA-256 digest and size. Any missing or invalid input produces the preparation state. Rebuild whenever the public release changes or is withdrawn. No automatic hosting is configured.

Use `python -m unittest tests.test_website` and `python -m tests.browser.website` to test both states with a fictional release. No installers are executed.
