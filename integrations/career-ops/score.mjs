import { readFileSync } from "node:fs";
import { prescore, extractJdSkillsByClass, requirementsWithoutAllowances, classifySkillGaps,
  extractSkills, canonicalize, skillMentionedInText, collapseMarkdownLinks } from "./prescore.generated.mjs";

// Translate only standalone section headings. Prose and optional skills must
// never become mandatory requirements through keyword matching.
const headings = new Map([
  ["wymagania", "Requirements"], ["nasze wymagania", "Requirements"],
  ["czego oczekujemy", "Requirements"], ["wymagania niezbędne", "Requirements"],
  ["mile widziane", "Preferred qualifications"], ["dodatkowym atutem będzie", "Preferred qualifications"],
  ["oferujemy", "Benefits"], ["co oferujemy", "Benefits"],
  ["zakres obowiązków", "Responsibilities"], ["twój zakres obowiązków", "Responsibilities"],
]);
// Standalone localized labels only. Keep the prior adapter for offline comparison.
const localized = new Map();
for (const [section, labels] of Object.entries({
  Requirements: ["wymagane doświadczenie", "wymagane umiejętności", "oczekiwane kompetencje",
    "poszukiwane kompetencje", "wymagania – must have", "szukamy ciebie, jeśli",
    "czego od ciebie oczekujemy", "czego od was oczekujemy", "wymagania konieczne",
    "wymagania obowiązkowe", "wymagania techniczne", "here's what you'll need"],
  "Preferred qualifications": ["mile widziane – nice to have", "dodatkowe atuty",
    "opcjonalnie", "wymagania dodatkowe", "dodatkowym atutem będą", "atutem będzie"],
  Benefits: ["co oferujemy w ramach współpracy", "benefity", "co zapewniamy", "co zyskujesz"],
  Responsibilities: ["zadania", "twoje zadania", "zakres odpowiedzialności", "przykładowe zadania"],
})) {
  for (const label of labels) localized.set(label, section);
}
const input = JSON.parse(readFileSync(0, "utf8"));
// Evidence is requested only for a single open vacancy. Never run this for batch filtering.
function comparison(jdText, input) {
  const { required, preferred, hasAlternativeRequirements } =
    extractJdSkillsByClass(requirementsWithoutAllowances(jdText));
  const names = [...new Set([...required, ...preferred])].slice(0, 40);
  if (!names.length) return [];
  const { gap } = classifySkillGaps(names, input.cvText);
  function excerpts(text, source) {
    return collapseMarkdownLinks(text).split(/\r?\n|(?<=[.!?])\s+/)
      .map(line => line.trim()).filter(Boolean).flatMap(line => line.match(/.{1,240}/gu) || [])
      .slice(0, 400).map(line => ({ line, source, tokens: extractSkills(line) }));
  }
  const lines = [...excerpts(input.cvText.slice(input.profileLength), "cv"),
    ...excerpts(input.cvText.slice(0, input.profileLength), "profile")];
  const posting = excerpts(input.jdText, "listing");
  return names.map(name => {
    const key = canonicalize(name);
    const known = extractSkills(name).has(key);
    const matches = row => known ? row.tokens.has(key) : skillMentionedInText(name, row.line);
    const hits = lines.filter(matches);
    const uncertain = hits.some(({line}) =>
      /\b(no|without|never|not|learning|beginner|studying|brak|bez|uczę)\b|(?:^|\s)(?:нет|без|изучаю|не работал)/iu.test(line));
    const listing = posting.find(matches)?.line || "";
    const alternative = /\b(?:or|either|lub|albo)\b|(?:^|\s)или(?:\s|$)/iu.test(listing);
    const kind = !required.includes(name) ? "preferred" :
      alternative || hasAlternativeRequirements && !listing ? "alternative" : "required";
    const status = !input.cvText.trim() || kind === "alternative" || uncertain ? "review" :
      gap.includes(name) ? "missing" : hits.length ? "matched" : "review";
    const evidence = hits[0];
    return {name, kind, status, source: evidence?.source || null,
      listing, evidence: evidence?.line || ""};
  });
}

function score(input) {
  const jdText = input.jdText.split(/\r?\n/).map(line => {
    const heading = line.trim().replace(/^#{1,6}\s+/, "").replace(/[:?]$/, "").trim().toLowerCase();
    const normalized = heading.replace(/\s+[-—–]\s+/g, " – ").replace(/’/g, "'").replace(/\s+/g, " ");
    const section = headings.get(heading) ?? (!input.legacyHeadings && localized.get(normalized));
    return section ? section + ":" : line;
  }).join("\n");
  const result = prescore({ ...input, jdText });
  const signals = Object.fromEntries(Object.entries(result.signals).map(([name, signal]) =>
    [name, { score: signal.score, unknown: signal.unknown, evidence: signal.evidence.slice(0, 200) }]
  ));
  return { score: result.score, verdict: result.verdict, signals,
    ...(input.compareSkills ? {skills: comparison(jdText, input)} : {}) };
}

const output = Array.isArray(input.jobs)
  ? input.jobs.map(job => score({ ...input.profile, ...job }))
  : score(input);
process.stdout.write(JSON.stringify(output));
