import { readFileSync } from "node:fs";
import { prescore } from "./prescore.generated.mjs";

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
  return { score: result.score, verdict: result.verdict, signals };
}

const output = Array.isArray(input.jobs)
  ? input.jobs.map(job => score({ ...input.profile, ...job }))
  : score(input);
process.stdout.write(JSON.stringify(output));
