# Career-Ops prescore

Job Studio runs `score.mjs` with Node.js 24. It reads one JSON object from standard input and returns a bounded advisory result. The bundled scoring library has no runtime imports. No separate Career-Ops installation, API keys or model are required.

## Rebuild after an upstream review

The bundle footer also exposes the pinned parser's in-memory skill helpers. The adapter uses them for the optional, single-job evidence view. If the upstream helper names change, update the footer and run the skill comparison fixtures before replacing the bundle.

From the Job Studio root, with a fresh clone in a sibling directory:

```sh
git clone https://github.com/career-ops-hq/career-ops.git ../career-ops-upstream
git -C ../career-ops-upstream checkout --detach 045deb0d3c454bd22e09d11140cea0bb30e523af
npm ci --prefix integrations/career-ops
node integrations/career-ops/build.mjs ../career-ops-upstream
git diff -- integrations/career-ops
```

The build selects the exported `prescore` function and drops command-line entrypoints. Polish section aliases live in the Studio adapter so the upstream scoring algorithm can be regenerated. The included LICENSE applies to the generated library. [Pinned source](https://github.com/career-ops-hq/career-ops/tree/045deb0d3c454bd22e09d11140cea0bb30e523af)
