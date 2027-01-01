# Contributing to CareerOS

[Share feedback](https://github.com/KaidoQQ/CareerOS/discussions/categories/general) · [Propose an idea](https://github.com/KaidoQQ/CareerOS/discussions/categories/ideas) · [Report a bug](https://github.com/KaidoQQ/CareerOS/issues/new/choose)

For a first contribution, try reproducing a confusing match with a short fictional job description, improving a translation or testing keyboard navigation. Check existing issues first. For large changes, describe the user problem in Discussions before writing code.

## Make a small change

1. Fork the repository, branch from the latest main and follow the [Windows setup](README.md#windows-setup).
2. Use a disposable workspace and synthetic data. Never submit to an employer, send real mail or commit CVs, browser sessions, access codes, keys or personal logs.
3. Add a regression test. Keep profile isolation, consent checks, migrations and rollback intact. Never automatically retry an application whose outcome is uncertain.
4. For React changes, rebuild generated assets with `npm run build --prefix frontend`. Keep both interface languages in sync.
5. Run the relevant checks from the repository root. CI runs additional browser and container checks.

```sh
python -m unittest discover -s tests
node --test private_download/worker.test.mjs
python -m tests.browser.website
```

Open a pull request explaining the problem, your change, checks run and any gaps. Use only synthetic examples in screenshots. For a suspected installer problem, follow [the signing policy](CODE_SIGNING.md). Never post sensitive details publicly.
