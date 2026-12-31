import { execFileSync } from "node:child_process";
import { copyFile } from "node:fs/promises";
import { resolve, join } from "node:path";
import { fileURLToPath } from "node:url";
import { rollup } from "rollup";

const revision = "045deb0d3c454bd22e09d11140cea0bb30e523af";
const source = resolve(process.argv[2] || ".");
const destination = fileURLToPath(new URL(".", import.meta.url));
const git = (...args) => execFileSync("git", ["-C", source, ...args], { encoding: "utf8" }).trim();
if (git("rev-parse", "HEAD") !== revision || git("status", "--porcelain", "--untracked-files=no")) {
  throw Error("Build from a clean Career-Ops checkout at " + revision);
}

// Export only in-memory library functions. Imported CLI entrypoints and their YAML/file
// loaders are unreachable in Studio, which passes all inputs in memory.
const entry = "\0studio-prescore";
const bundle = await rollup({
  input: entry,
  external: ["fs", "path", "url", "os", "js-yaml"],
  treeshake: { moduleSideEffects: false, manualPureFunctions: ["getCareerOpsRoot", "join"] },
  plugins: [{
    name: "prescore-library",
    resolveId(id) { if (id === entry) return entry; },
    load(id) {
      if (id === entry) return "export {prescore} from " + JSON.stringify(join(source, "prescore.mjs").replaceAll("\\", "/"));
    },
    transform(code) {
      return code.replaceAll("if (isMainModule(import.meta.url))", "if (false)");
    },
  }],
});
const { output: [chunk] } = await bundle.generate({ format: "es" });
if (chunk.imports.length || chunk.dynamicImports.length) throw Error("Unexpected runtime imports: " + chunk.imports);
const banner = "// Generated from career-ops " + revision + ". See LICENSE and build.mjs.";
const footer = "export { extractJdSkillsByClass, requirementsWithoutAllowances, classifySkillGaps, extractSkills, canonicalize, skillMentionedInText, collapseMarkdownLinks };";
// Apply our vocabulary guard after Rollup so both the rating and evidence use it.
const guardSource = "if (!STOPWORDS.has(token.toLowerCase()) && token.length > 1) {";
const insertion = "function addSkillTokens(text, skills) {";
const guardSkills = {
  name: "careeros-skill-filter",
  renderChunk(code) {
    if (!code.includes(guardSource) || !code.includes(insertion)) throw Error("Review Career-Ops skill adapter");
    return code.replace(guardSource, "if (!STOPWORDS.has(token.toLowerCase()) && token.length > 1 &&\n        (extractSkills(token).size || EXTRA_SKILLS.has(token.toLowerCase()))) {")
      .replace(insertion, "// CareerOS: a capitalized word alone is not evidence of a skill.\nconst EXTRA_SKILLS = new Set(('git excel jira figma tableau powerbi pandas numpy scipy sklearn pytorch ' +\n  'docker gitlab github redis ansible pytest jupyter linux outlook wordnet snowflake dbt ' +\n  'airflow sqlite mysql golang typescript postman graphql rest grpc html css ' +\n  'english german polish french spanish ukrainian russian japanese italian chinese portuguese').split(' '));\n" + insertion);
  }
};
await bundle.write({ plugins: [guardSkills], footer, file: join(destination, "prescore.generated.mjs"), format: "es", banner });
await bundle.close();
await copyFile(join(source, "LICENSE"), join(destination, "LICENSE"));
