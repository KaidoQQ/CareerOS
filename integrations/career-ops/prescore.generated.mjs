// Generated from career-ops 045deb0d3c454bd22e09d11140cea0bb30e523af. See LICENSE and build.mjs.
/**
 * skill-extract.mjs — the shared skill vocabulary + canonical extractor (#1896)
 *
 * Single source of truth for how career-ops recognizes and canonicalizes hard
 * skills. Lifted verbatim from upskill.mjs (the most-tested copy) so upskill,
 * jd-skill-gap, and analyze-patterns can converge on ONE vocabulary + canonical
 * form instead of three drifting ones — the drift class that shipped #1851
 * (CV "k8s" not suppressing JD "Kubernetes" is the same failure in jd-skill-gap).
 *
 * PR 1 of #1896 is a pure relocation: behavior is byte-identical to upskill's
 * former inline copy. `GO_SKILL_PATTERN` stays internal to extractSkills, and
 * canonicalize() passes unknown tokens through unchanged (no umbrella aliases —
 * "cloud" must never count as knowing AWS/GCP/Azure). Later PRs route
 * jd-skill-gap and analyze-patterns through this module.
 *
 * Pure + dependency-free, so it's unit-testable without a tracker or network.
 */

// Skill tokenizer. Superset of the tech regex in analyze-patterns.mjs
// (deliberately duplicated — see #1520 discussion: extracting a shared module
// from a tested core script is a follow-up once both call sites are stable).
const SKILL_TOKENS = [
  // Languages
  'JavaScript', 'TypeScript', 'Python', 'Ruby', 'Java', 'Golang', 'Rust', 'PHP',
  'Kotlin', 'Swift', 'Scala', 'Elixir', 'C\\+\\+', 'C#', '\\.NET', 'SQL',
  // Frontend / frameworks
  'React Native', 'React', 'Angular', 'Vue\\.?js', 'Svelte', 'Next\\.?js',
  'Django', 'Flask', 'FastAPI', 'Rails', 'Laravel', 'Symfony', 'Spring',
  'Node\\.?js', 'NodeJS',
  // Data stores
  'MongoDB', 'MySQL', 'PostgreSQL', 'Postgres', 'Redis', 'Elasticsearch',
  'Snowflake', 'BigQuery', 'Databricks', 'DynamoDB', 'Cassandra',
  // APIs / messaging
  'GraphQL', 'gRPC', 'Kafka', 'RabbitMQ',
  // Cloud / infra
  'AWS', 'GCP', 'Azure', 'Docker', 'Kubernetes', 'k8s', 'Terraform',
  'Ansible', 'Helm', 'Jenkins', 'GitHub Actions', 'GitLab CI', 'CI/CD',
  'Prometheus', 'Grafana', 'Datadog', 'Supabase', 'Inngest',
  // Data / ML / AI
  'PyTorch', 'TensorFlow', 'scikit-learn', 'Pandas', 'NumPy', 'Spark',
  'Airflow', 'dbt', 'MLOps', 'MLflow', 'LangChain', 'LlamaIndex',
  'Hugging Face', 'RAG', 'LLMs?', 'Prompt Engineering',
  'Computer Vision', 'NLP',
  // How an LLM application invokes tools (#5292). LLM-engineering postings name
  // it as a requirement in its own right, and in jd-skill-gap an unlisted phrase
  // is split into two meaningless gaps ("Tool", "Calling"). The two names stay
  // separate skills: no alias between them.
  'Function Calling', 'Tool Calling',
  // Other spellings of the AI/ML tokens above (2026-10-04), each aliased to its
  // display name in CANONICAL. jd-skill-gap and upskill compare a CV with a JD
  // only through that name, so a spelling missing here turns a skill the CV
  // lists into a reported gap: the shipped example CV
  // examples/dual-track-engineer-instructor/cv.md writes "HuggingFace
  // Transformers" under Skills, and jd-skill-gap listed Hugging Face as a gap.
  // The spelled-out NLP and LLM forms are the pairs keyword-match.mjs's
  // SYNONYMS already treats as one skill.
  //
  // Left out on purpose: the verb forms ('fine-tune', 'fine-tuned'). Both are
  // ordinary prose in GTM and ops writing ("fine-tune campaign spend"), so a
  // match says nothing about models: in a posting it mints the phantom gap the
  // 'CSM' note below describes, and in a CV it reads as knowing Fine-tuning, the
  // silent "no gap found" the Demandbase note calls worse than a visible gap.
  // The noun is just as common in that prose, but it is also the skill's name,
  // so it is matched outside this list, and only where it names the skill: see
  // FINE_TUNING_PATTERN.
  'HuggingFace', 'sklearn',
  'Retrieval-Augmented Generation', 'Retrieval Augmented Generation',
  'Large Language Models?', 'Natural Language Processing',
  // Analytics / enterprise
  'Tableau', 'Power BI', 'Looker', 'Salesforce', 'SAP',
  // Testing / QA (added 2026-09-20). The vocabulary had NO testing term at all,
  // so a testing-framework gap could never surface however often JDs demanded
  // one — 16 reports name TDD, 13 JUnit, 10 Jest. Same structural blindness the
  // certification block below was added to fix, one category over.
  'JUnit', 'TestNG', 'NUnit', 'xUnit', 'MSTest', 'Cucumber', 'Mockito',
  'Jest', 'pytest', 'Selenium', 'Playwright', 'Cypress', 'Karate', 'Postman',
  'TDD', 'BDD',
  // Observability (added 2026-09-20). Prometheus/Grafana/Datadog were already
  // above under Cloud/infra; the log-and-trace half of the stack was not, so a
  // posting asking for "Grafana, ELK, Splunk" scored as a partial hit. 'ELK' is
  // case-insensitive like its neighbours: the animal and the Illinois town both
  // exist, but extraction runs over gap descriptions only, never the whole
  // report, so a location line can't reach it.
  'OpenTelemetry', 'OTel', 'ELK', 'Splunk', 'CloudWatch',
  // ── Certifications, frameworks and methodologies (added 2026-08-07) ──────
  // Every token above this line is an engineering tool. That made `upskill`
  // structurally blind to the gap class that actually screens out delivery and
  // program-management candidates: credentials. Measured on a 138-report corpus,
  // PMP appeared in 41 reports and ITIL in 26, while the top-ranked gap the tool
  // could see scored 1.9 off a SINGLE report. The vocabulary, not the scoring,
  // was the constraint.
  //
  // Longest-first within each family so alternation prefers the specific form
  // ('Lean Six Sigma' before 'Six Sigma'), matching the existing
  // 'React Native'-before-'React' convention above.
  // Both spellings of every fused credential. A certification the user HOLDS
  // and writes the ordinary way must not come back as a gap: the tool then
  // tells them to go and earn something already on their CV, which is worse
  // than the silence this vocabulary was added to fix, because it is
  // confidently wrong. 'Certified Scrum Master' with the space is how most
  // people write it; 'PMI ACP', 'PRINCE 2', 'Six-Sigma' are the same story with
  // a hyphen or space moved. Each spaced form canonicalizes to the SAME display
  // string as its fused sibling (see CANONICAL), so recognition and the
  // known-skills set agree however the CV happens to spell it.
  'PMI-ACP', 'PMI ACP', 'PgMP', 'CAPM', 'PMBOK', 'PMP',
  'PRINCE2', 'PRINCE 2',
  'Certified Scrum Product Owner', 'Certified ScrumMaster', 'Certified Scrum Master', 'CSPO',
  'ITIL', 'COBIT', 'TOGAF',
  'Lean Six Sigma', 'Lean Six-Sigma', 'Six Sigma', 'Six-Sigma',
  'CISSP', 'CISM', 'CIPP',
  // DELIBERATELY OMITTED — 'CSM', and kept out on purpose after review (#2603).
  // It is a legitimate abbreviation for Certified ScrumMaster, but in job-ad
  // prose it far more often expands to Customer Success Manager, and the
  // collision lands hardest on exactly the people this vocabulary was added for:
  // program, product and delivery managers, whose postings are the ones that say
  // "part Customer Success Manager (CSM)". The fixture in
  // tests/skill-extract.test.mjs pins that sentence.
  //
  // The trade is asymmetric and runs the other way from the spellings above. A
  // missing alias costs a real credential ONCE, in a note the user can see and
  // correct. Admitting 'CSM' would mint a phantom certification gap out of every
  // customer-success posting the scanner touches, and "go get certified" for a
  // credential the role never asked for is advice with no fix attached.
  //
  // Both unambiguous spellings — 'Certified ScrumMaster' and 'Certified Scrum
  // Master' — are listed above and carry no such collision, so the credential is
  // still recognized whenever it is written out. CAPM and CIPP stay in for the
  // same reason: neither has an everyday expansion competing for the acronym.
  //
  // 'SAFe' is NOT here either — it is handled case-sensitively below, for the
  // same reason 'Go' is: 'safe' is an everyday English word.

  // ── Marketing / GTM / revenue operations (added 2026-08-30) ──────────────
  // The certification block above records that the vocabulary, not the scoring,
  // was the constraint for delivery and program managers. The same hole ran one
  // discipline further over: every token above this line is an engineering tool
  // or a delivery credential, so a marketing-operations candidate was
  // structurally invisible to the gap map.
  //
  // Measured on a real marketing-operations corpus: "ABM" was logged as an
  // explicit soft_gap in several linked reports — twice flagged in the report
  // text itself as a recurring gap — and never once reached the output. The
  // map's top-ranked entry was instead an observability vendor's name, matched
  // out of the provenance asides inside those very ABM sentences (a report
  // logging a recurring gap tends to cite the sibling companies where it was
  // logged before). The same blindness ran on the known-skills side: a
  // marketing cv.md yielded a known-skills set of FIVE, so almost nothing could
  // be excluded as already-held.
  //
  // Longest-first within each family, matching the 'React Native'-before-'React'
  // and 'Lean Six Sigma'-before-'Six Sigma' convention above.
  'Account-Based Marketing', 'Account Based Marketing', 'ABM',
  'Demand-Side Platform', 'Demand Side Platform', 'DSPs', 'DSP',
  // Only the MEDIA senses of "programmatic" — see the omission note below.
  'Programmatic Advertising', 'Programmatic Display', 'Programmatic Media',
  'Programmatic Buying',
  'Media Agency Management', 'Media Agencies', 'Media Agency',
  'Demand Generation', 'Demand Gen',
  'Marketing Automation', 'Marketing Operations',
  'Revenue Operations', 'RevOps',
  'Lifecycle Marketing', 'Growth Marketing', 'Product Marketing',
  'Partner Marketing', 'Performance Marketing', 'Field Marketing',
  'Content Marketing', 'Email Marketing',
  'Paid Media', 'Paid Social', 'Paid Search',
  'Conversion Rate Optimization',
  'Marketing Mix Modeling', 'Media Mix Modeling', 'Incrementality',
  'Lead Scoring', 'Marketing Attribution',
  // 'SEMrush' precedes 'SEM' by convention; the (?!\w) boundary already stops
  // 'SEM' from firing inside it, and the ordering keeps that independent of the
  // boundary rule.
  'SEMrush', 'SEO', 'SEM', 'PPC',
  // Platforms a marketing CV actually lists. These earn their place mostly on
  // the KNOWN side of the comparison: without them the known-skills set built
  // from a marketing cv.md cannot suppress anything the candidate already has.
  'HubSpot', 'Marketo', 'Pardot', 'Braze', 'Klaviyo', 'OneSignal', 'Intercom',
  'Ahrefs', 'Demandbase', '6sense', 'Google Tag Manager', 'Google Analytics',
  'Google Ads', 'GA4', 'Amplitude', 'Mixpanel', 'n8n', 'Zapier',
  //
  // DELIBERATELY OMITTED from this block, on the same asymmetry the 'CSM' note
  // above sets out — a missing token costs a real skill once, visibly, while a
  // colliding one mints a phantom gap out of ordinary prose on every posting:
  //
  //   'CRO'          — Conversion Rate Optimization in marketing copy, Chief
  //                    Revenue Officer in the org chart, and GTM postings are
  //                    full of the second ("reports to the CRO"). The spelled-out
  //                    'Conversion Rate Optimization' is listed instead.
  //   'GEO'          — Generative Engine Optimization in AI-search work, and
  //                    "geography" everywhere else, including the location prose
  //                    in most postings ("the EMEA geo").
  //   'Programmatic' — bare, it is an everyday engineering adjective
  //                    ("programmatic access to the API"). Only the media senses
  //                    are listed above; each canonicalizes to 'Programmatic',
  //                    so the display name survives without the collision.
  //   'Segment'      — the CDP, but "segment" is an everyday noun in exactly the
  //                    prose this block was added to read.
  //   'Iterable'     — the ESP, but this module is shared with jd-skill-gap,
  //                    which runs over full engineering JDs where "iterable" is
  //                    a language term.
  //   'MOps'/'MMM'   — abbreviations whose expansions are already listed and
  //                    whose bare forms read as noise ("mops", "mmm").
];

// 'SAFe' cannot join the case-insensitive list — "a safe environment", "safe to
// assume", "safety" would all register a certification. Same failure mode as
// 'Go', and the same fix: a separate CASE-SENSITIVE pass matching only the exact
// standalone token 'SAFe'. The trailing (?!\w) keeps "SAFety" from matching
// while still allowing "SAFe 6", "SAFe," and "(SAFe)".
const SAFE_CERT_PATTERN = /(?<!\w)SAFe(?!\w)/;

// \b fails at symbol edges (\bC\+\+\b needs a word char AFTER the +, \b\.NET
// needs one BEFORE the dot), so C++/C#/.NET would never match standalone.
// (?<!\w)/(?!\w) are equivalent to \b for word-char edges and correct for
// symbol edges.
const SKILL_PATTERN = new RegExp(
  '(?<!\\w)(?:' + SKILL_TOKENS.join('|') + ')(?!\\w)',
  'gi'
);

// "Go" is an everyday English word, so it can't join the case-insensitive
// token list ("go the extra mile" would register a skill). Match it in a
// separate CASE-SENSITIVE pass: only the exact standalone token "Go" counts
// as the language; prose "go"/"GO" never do. "Golang" still resolves to "Go"
// via the main pattern + CANONICAL. A trailing hyphen also disqualifies:
// capitalized business phrases like "Go-to-market" and "Go-live" are not the
// language (punctuation like "Go," "Go/Rust" "(Go)" still counts).
const GO_SKILL_PATTERN = /(?<!\w)Go(?![\w-])/;

// 'Fine-tuning' is not in the list either, and case can't separate it from
// prose the way it does for 'Go': "fine-tuning LLMs" is the skill, while
// "Fine-tuning the funnel" and "fine-tuning Postgres queries" are everyday
// work. Matched anywhere, a backend CV that tuned its queries holds the skill
// an ML posting asks for, and upskill files that gap as known. So a mention
// counts only where it names the skill: as an entry of its own in a list or
// table row ("PyTorch, Fine-tuning, RAG", "- Fine-tuning (LoRA)", or the bare
// name jd-skill-gap passes in to ask whether a skill is known), or in model
// context, meaning the word "model" right beside it ("model fine-tuning",
// "fine-tuning models") or a model skill on the same line (MODEL_SKILLS).
const FINE_TUNING_PATTERN = /(?<!\w)fine[- ]?tuning(?!\w)/i;

// Right beside it only: "fine-tuning dbt models" and "fine-tuning attribution
// models" are analytics work.
const MODEL_FINE_TUNING =
  /(?<!\w)models?\s+fine[- ]?tuning(?!\w)|(?<!\w)fine[- ]?tuning\s+(?:of\s+)?models?(?!\w)/i;

// What separates the entries of a skills list, a table row or a parenthetical.
// Captured, so split() keeps each separator after its piece: a colon only
// closes a label, and the piece in front of one is not an entry ("AI/ML:
// PyTorch, Fine-tuning" lists it; "Fine-tuning: dbt models to cut warehouse
// spend" is a label over prose).
const LIST_ENTRY_SEPARATOR = /([,;:|/()[\]"•·])/;

// An entry that is the skill and nothing else, give or take a bullet marker,
// emphasis and a closing period.
const FINE_TUNING_ENTRY = /^(?:[-*+]\s+)?[*_]*fine[- ]?tuning[*_.]*$/i;

// The skills that put a fine-tuning mention on their line in model territory.
// The block's data tools (Pandas, NumPy, Spark, Airflow, dbt) are left out:
// "fine-tuning Spark jobs" is performance work.
const MODEL_SKILLS = new Set([
  'PyTorch', 'TensorFlow', 'scikit-learn', 'MLOps', 'MLflow', 'LangChain',
  'LlamaIndex', 'Hugging Face', 'RAG', 'LLMs', 'Prompt Engineering',
  'Computer Vision', 'NLP',
]);

// lowercase → canonical display casing, derived from SKILL_TOKENS by stripping
// regex syntax ('Vue\\.?js' → 'Vue.js'). Keeps case-insensitive matches like
// "graphql" resolving to the same key ("GraphQL") as the CV-known-skills set.
const DISPLAY = Object.fromEntries(
  SKILL_TOKENS.map(t => {
    const display = t.replace(/\\/g, '').replace(/\?/g, '');
    return [display.toLowerCase(), display];
  })
);

// Exact-alias canonicalization ONLY (lowercased match → display name).
// Deliberately no umbrella aliases: "cloud" must never count as knowing
// AWS/GCP/Azure — a generous map silently suppresses real gaps, and the
// "cv skill never appears as gap" acceptance test rewards exactly that
// failure mode. Every entry here maps spellings of the SAME skill.
const CANONICAL = {
  'k8s': 'Kubernetes',
  'golang': 'Go',
  'postgres': 'PostgreSQL',
  'nodejs': 'Node.js', 'node.js': 'Node.js', 'nodejs.': 'Node.js',
  'vuejs': 'Vue.js', 'vue.js': 'Vue.js',
  'nextjs': 'Next.js', 'next.js': 'Next.js',
  'llm': 'LLMs', 'llms': 'LLMs',
  'finetuning': 'Fine-tuning', 'fine-tuning': 'Fine-tuning',
  'fine tuning': 'Fine-tuning',
  'power bi': 'Power BI',
  'github actions': 'GitHub Actions',
  'gitlab ci': 'GitLab CI',
  'ci/cd': 'CI/CD',
  'hugging face': 'Hugging Face',
  'react native': 'React Native',
  'prompt engineering': 'Prompt Engineering',
  'computer vision': 'Computer Vision',
  'scikit-learn': 'scikit-learn',
  'c++': 'C++', 'c#': 'C#', '.net': '.NET',
  'nlp': 'NLP', 'rag': 'RAG', 'sql': 'SQL', 'aws': 'AWS', 'gcp': 'GCP',
  'grpc': 'gRPC', 'dbt': 'dbt', 'mlops': 'MLOps', 'mlflow': 'MLflow',
  'otel': 'OpenTelemetry',
  // AI / ML (2026-10-04): the other spellings listed after the Data / ML / AI
  // tokens. Each lands on the display name its sibling token already resolves
  // to, so the known-skills set and the gap list meet however the CV spells it.
  'huggingface': 'Hugging Face',
  'sklearn': 'scikit-learn',
  'large language model': 'LLMs', 'large language models': 'LLMs',
  'retrieval-augmented generation': 'RAG', 'retrieval augmented generation': 'RAG',
  'natural language processing': 'NLP',
  // Certifications / methodologies (2026-08-07). Uppercase display forms, since
  // DISPLAY lowercases its keys and these are acronyms rather than title-case
  // words — without these, "pmp" in a JD would canonicalize to "Pmp" and miss
  // the known-skills set, the exact drift class this module exists to prevent.
  'pmp': 'PMP', 'pmi-acp': 'PMI-ACP', 'pgmp': 'PgMP', 'capm': 'CAPM',
  'pmbok': 'PMBOK', 'prince2': 'PRINCE2', 'cspo': 'CSPO',
  'certified scrummaster': 'Certified ScrumMaster',
  'itil': 'ITIL', 'cobit': 'COBIT', 'togaf': 'TOGAF',
  'lean six sigma': 'Lean Six Sigma', 'six sigma': 'Six Sigma',
  'cissp': 'CISSP', 'cism': 'CISM', 'cipp': 'CIPP',
  // Alternate spellings of the SAME credential, each mapping to the display
  // form its fused sibling already uses. This is the half that makes the token
  // additions count: without it 'Certified Scrum Master' extracts as its own
  // string, never matches the known-skills set built from a CV that wrote it
  // 'Certified ScrumMaster', and the credential is reported as a gap the user
  // already holds. Aliasing to one display string is what collapses them.
  'certified scrum master': 'Certified ScrumMaster',
  'certified scrum product owner': 'CSPO',
  'pmi acp': 'PMI-ACP',
  'prince 2': 'PRINCE2',
  'lean six-sigma': 'Lean Six Sigma',
  'six-sigma': 'Six Sigma',
  // Marketing / GTM (2026-08-30). Only ALTERNATE spellings need an entry —
  // DISPLAY already resolves a token to its own casing ('abm' -> 'ABM'), so a
  // single-spelling token like 'HubSpot' needs nothing here. What must be
  // aliased is every way the same skill gets written, because the known-skills
  // set is built from the CV's spelling and the gap map from the report's, and
  // the two only cancel if both collapse to one display form.
  'account-based marketing': 'ABM', 'account based marketing': 'ABM',
  'demand-side platform': 'DSP', 'demand side platform': 'DSP', 'dsps': 'DSP',
  // Every media sense of "programmatic" lands on one display name, so the gap
  // map does not split one competency across four rows.
  'programmatic advertising': 'Programmatic',
  'programmatic display': 'Programmatic',
  'programmatic media': 'Programmatic',
  'programmatic buying': 'Programmatic',
  // "Lead relationships with media agencies" and "media agency management" are
  // the same competency in gap prose; splitting them would halve the count of a
  // gap that is already only named a handful of times.
  'media agency management': 'Media Agency Management',
  'media agencies': 'Media Agency Management',
  'media agency': 'Media Agency Management',
  'demand gen': 'Demand Generation',
  'revenue operations': 'RevOps',
  'marketing mix modeling': 'Media Mix Modeling',
  //
  // NOT aliased, deliberately, and the most consequential line in this block:
  // 'demandbase' does NOT map to 'ABM'. Demandbase is an ABM PLATFORM, and
  // holding a seat in it is not owning an ABM program — the corpus this block
  // was built from makes that distinction explicitly, in report after report,
  // because it is the difference between a defensible CV claim and an
  // indefensible one.
  // Aliasing the tool to the discipline would put ABM into the known-skills set
  // of anyone whose CV lists the tool, suppressing the exact gap this
  // vocabulary exists to surface — and it would read as "no gap found", which
  // is strictly worse than the silence being fixed. Same rule as the
  // no-umbrella-aliases policy above: "cloud" must never count as knowing AWS.
  //
  // NOTE: no 'safe' entry here, deliberately. canonicalize() lowercases its
  // input before reading this map, so a 'safe' key would make
  // canonicalize('safe') return 'SAFe' — re-opening through the exported
  // canonicalize() the exact everyday-word hole that keeping SAFe out of
  // SKILL_TOKENS closes for extractSkills(). Without the key, both cases land
  // on the unknown-token pass-through and are returned unchanged: 'SAFe' stays
  // 'SAFe', 'safe' stays 'safe'. The certification is recognized only by
  // SAFE_CERT_PATTERN, which is case-sensitive by design.
};

/**
 * Canonical form of a single raw token. 'k8s'→'Kubernetes', 'graphql'→'GraphQL';
 * an unknown token is returned UNCHANGED (no umbrella aliasing).
 * @param {string} token
 * @returns {string}
 */
function canonicalize(token) {
  const key = token.toLowerCase();
  // Alias map first (k8s → Kubernetes), then display casing from the token
  // list (graphql → GraphQL, pytorch → PyTorch) — never title-case, which
  // manufactures keys like "Graphql" that miss the known-skills set.
  return CANONICAL[key] || DISPLAY[key] || token;
}

/**
 * Whether `line` lists fine-tuning as an entry of its own (see
 * LIST_ENTRY_SEPARATOR for why a piece closed by a colon is skipped).
 * @param {string} line
 * @returns {boolean}
 */
function listsFineTuning(line) {
  const parts = line.split(LIST_ENTRY_SEPARATOR);
  for (let i = 0; i < parts.length; i += 2) {
    if (parts[i + 1] !== ':' && FINE_TUNING_ENTRY.test(parts[i].trim())) return true;
  }
  return false;
}

/**
 * Whether any line of `text` mentions fine-tuning as the ML skill: as a list
 * entry of its own, or in model context (see FINE_TUNING_PATTERN).
 * @param {string} text
 * @returns {boolean}
 */
function mentionsFineTuning(text) {
  for (const line of text.split('\n')) {
    if (!FINE_TUNING_PATTERN.test(line)) continue;
    if (MODEL_FINE_TUNING.test(line)) return true;
    if (listsFineTuning(line)) return true;
    for (const m of line.matchAll(SKILL_PATTERN)) {
      if (MODEL_SKILLS.has(canonicalize(m[0]))) return true;
    }
  }
  return false;
}

/**
 * Extract the set of canonical skill names present in a free-text blob.
 * @param {string} text
 * @returns {Set<string>}
 */
function extractSkills(text) {
  if (!text) return new Set();
  const found = new Set();
  for (const m of text.matchAll(SKILL_PATTERN)) {
    found.add(canonicalize(m[0]));
  }
  if (GO_SKILL_PATTERN.test(text)) found.add('Go');
  if (SAFE_CERT_PATTERN.test(text)) found.add('SAFe');
  if (mentionsFineTuning(text)) found.add('Fine-tuning');
  return found;
}

// lib/cv-section-aliases.mjs — the section-title table: every heading spelling
// the CV tooling reads as a canonical section (experience, skills, education…).
//
// generate-pdf.mjs reads it to order and select a rendered CV's sections
// (sectionKey(), cv.sections). The cv.md checks read it too:
// lib/cv-markdown.mjs's isExperienceHeading() (cv-title-check.mjs,
// verify-cv-structure.mjs, doctor.mjs) and jd-skill-gap.mjs's skills headings.
// It lived inside generate-pdf.mjs, so each of those kept its own copy of the
// names, and each copy fell behind as languages were added here: a cv.md whose
// Experience section is "## Berufserfahrung" rendered as Experience while the
// checks found no Experience section. One table, read by all of them, keeps
// a title the PDF build understands from going unread by the checks.
//
// No imports and no side effects, so a script or a test sandbox can load it
// without generate-pdf.mjs's own dependencies.

/**
 * Strip diacritics so a heading is recognized regardless of how it was typed.
 *
 * Rendered Polish headings are not always spelled with their diacritics —
 * "Wykształcenie" and "Wyksztalcenie" both occur in already-generated CVs.
 * NFD splits most Polish letters into a base plus a combining mark we drop;
 * ł (U+0142) has no canonical decomposition, so it needs its own pass.
 *
 * Only used for alias lookup — display titles keep their diacritics.
 */
function foldDiacritics(text) {
  return text
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/ł/g, 'l');
}

/**
 * Heading spelling -> canonical section key.
 *
 * Polish (modes/pl) and Chinese (modes/zh-TW, modes/zh) are here because without
 * these aliases the rendered non-English titles match nothing derived from the
 * English cv.md: validateCvSectionOrder() finds fewer than two comparable
 * sections and silently returns, leaving the section-order guard disabled on
 * every CV rendered in those modes, and cv.sections resolves no block at all.
 *
 * Keys are folded on construction so authored diacritics match stripped input.
 * Exported, with foldDiacritics(), for tests/section-aliases-unique.test.mjs,
 * which checks that no two entries fold to the same key.
 */
const SECTION_ALIAS_ENTRIES = [
  // Japanese (modes/ja) and Korean (modes/ko) — the same failure as the blocks
  // below: no title in either resolved here, so cv.sections matched no section of
  // such a CV and the order guard compared raw titles. The skills and
  // career-history terms are the ones in the two READMEs (スキル, 職務経歴; 역량,
  // 기술 역량, 경력); the rest are each section's everyday headings. Japanese kanji
  // differ from the Chinese block's code points (学歴 is not 學歷), so nothing
  // here collides with it.
  ['職務要約', 'summary'],
  ['要約', 'summary'],
  ['プロフィール', 'summary'],
  ['自己紹介', 'summary'],
  ['自己pr', 'summary'],
  ['コアスキル', 'competencies'],
  ['主要スキル', 'competencies'],
  ['職務経歴', 'experience'],
  ['職歴', 'experience'],
  ['経歴', 'experience'],
  ['職務経験', 'experience'],
  ['プロジェクト', 'projects'],
  ['主なプロジェクト', 'projects'],
  ['プロジェクト経験', 'projects'],
  ['学歴', 'education'],
  ['資格', 'certifications'],
  ['保有資格', 'certifications'],
  ['資格・免許', 'certifications'],
  ['免許・資格', 'certifications'],
  ['受賞歴', 'awards'],
  ['受賞', 'awards'],
  ['スキル', 'skills'],
  ['技術スキル', 'skills'],
  ['テクニカルスキル', 'skills'],
  ['活かせる経験・知識・技術', 'skills'],
  ['趣味', 'interests'],
  ['興味・関心', 'interests'],
  ['요약', 'summary'],
  ['자기소개', 'summary'],
  ['프로필', 'summary'],
  ['경력 요약', 'summary'],
  ['핵심 역량', 'competencies'],
  ['핵심역량', 'competencies'],
  ['경력', 'experience'],
  ['경력 사항', 'experience'],
  ['경력사항', 'experience'],
  ['업무 경력', 'experience'],
  ['프로젝트', 'projects'],
  ['주요 프로젝트', 'projects'],
  ['프로젝트 경험', 'projects'],
  ['학력', 'education'],
  ['학력 사항', 'education'],
  ['학력사항', 'education'],
  ['자격증', 'certifications'],
  ['자격 사항', 'certifications'],
  ['자격사항', 'certifications'],
  ['수상', 'awards'],
  ['수상 경력', 'awards'],
  ['수상 내역', 'awards'],
  ['역량', 'skills'],
  ['기술 역량', 'skills'],
  ['보유 기술', 'skills'],
  ['기술 스택', 'skills'],
  ['관심사', 'interests'],
  ['취미', 'interests'],
  // English — cv.md is the source of truth and is written in English.
  ['summary', 'summary'],
  ['professional summary', 'summary'],
  ['competencies', 'competencies'],
  ['core competencies', 'competencies'],
  ['experience', 'experience'],
  ['work experience', 'experience'],
  ['professional experience', 'experience'],
  ['projects', 'projects'],
  ['selected projects', 'projects'],
  ['personal projects', 'projects'],
  ['education', 'education'],
  ['education & certifications', 'education'],
  ['certifications', 'certifications'],
  ['awards', 'awards'],
  ['honors', 'awards'],
  ['honours', 'awards'],
  ['awards & honors', 'awards'],
  ['awards and honors', 'awards'],
  ['honors & awards', 'awards'],
  ['awards & honours', 'awards'],
  ['skills', 'skills'],
  ['technical skills', 'skills'],
  ['interests', 'interests'],
  // German (modes/de, modes/at) — the same failure as the blocks below: no
  // German title resolved here, so cv.sections matched no section of a German
  // CV and the order guard compared raw titles. "Berufserfahrung" and
  // "Werdegang" are the career-history terms in modes/de/README.md; the rest are
  // each section's everyday headings. Umlauts fold through foldDiacritics.
  ['zusammenfassung', 'summary'],
  ['profil', 'summary'],
  ['kurzprofil', 'summary'],
  ['berufsprofil', 'summary'],
  ['berufliches profil', 'summary'],
  ['über mich', 'summary'],
  ['kernkompetenzen', 'competencies'],
  ['kompetenzen', 'competencies'],
  ['schlüsselkompetenzen', 'competencies'],
  ['berufserfahrung', 'experience'],
  ['berufliche erfahrung', 'experience'],
  ['beruflicher werdegang', 'experience'],
  ['werdegang', 'experience'],
  ['berufspraxis', 'experience'],
  ['projekte', 'projects'],
  ['ausgewählte projekte', 'projects'],
  ['projekterfahrung', 'projects'],
  ['ausbildung', 'education'],
  ['bildung', 'education'],
  ['bildungsweg', 'education'],
  ['akademischer werdegang', 'education'],
  ['studium', 'education'],
  ['zertifikate', 'certifications'],
  ['zertifizierungen', 'certifications'],
  ['weiterbildung', 'certifications'],
  ['weiterbildungen', 'certifications'],
  ['auszeichnungen', 'awards'],
  ['preise und auszeichnungen', 'awards'],
  ['kenntnisse', 'skills'],
  ['fähigkeiten', 'skills'],
  ['fachkenntnisse', 'skills'],
  ['technische kenntnisse', 'skills'],
  ['technische fähigkeiten', 'skills'],
  ['it-kenntnisse', 'skills'],
  ['interessen', 'interests'],
  ['hobbys', 'interests'],
  // Polish — the vocabulary documented in modes/pl/README.md, plus the word-order
  // variants that turn up in practice (both "Kompetencje kluczowe" and
  // "Kluczowe kompetencje" are used for the same section).
  ['podsumowanie', 'summary'],
  ['podsumowanie zawodowe', 'summary'],
  ['profil zawodowy', 'summary'],
  ['kompetencje', 'competencies'],
  ['kompetencje kluczowe', 'competencies'],
  ['kluczowe kompetencje', 'competencies'],
  ['doświadczenie', 'experience'],
  ['doświadczenie zawodowe', 'experience'],
  ['przebieg kariery', 'experience'],
  ['projekty', 'projects'],
  ['kluczowe projekty', 'projects'],
  ['wybrane projekty', 'projects'],
  ['wykształcenie', 'education'],
  ['edukacja', 'education'],
  ['wykształcenie i certyfikaty', 'education'],
  ['certyfikaty', 'certifications'],
  ['certyfikaty i szkolenia', 'certifications'],
  ['szkolenia i certyfikaty', 'certifications'],
  ['nagrody', 'awards'],
  ['wyróżnienia', 'awards'],
  ['nagrody i wyróżnienia', 'awards'],
  ['umiejętności', 'skills'],
  ['umiejętności techniczne', 'skills'],
  // French (modes/fr) — the same failure as the blocks around it: no French
  // title resolved here, so cv.sections matched no section of a French CV and
  // the order guard compared raw titles. A bare "Compétences" is the key-skills
  // block and "Compétences techniques" the skills list, as the Spanish and
  // Portuguese blocks read their own words. "Expérience" and "Éducation" fold
  // to the English keys and already resolve, so they are not repeated.
  ['résumé', 'summary'],
  ['résumé professionnel', 'summary'],
  // "Profil" is in the German block above.
  ['profil professionnel', 'summary'],
  ['à propos', 'summary'],
  ['à propos de moi', 'summary'],
  ['compétences', 'competencies'],
  ['compétences clés', 'competencies'],
  ['compétences principales', 'competencies'],
  ['expérience professionnelle', 'experience'],
  ['expériences professionnelles', 'experience'],
  ['parcours professionnel', 'experience'],
  ['projets', 'projects'],
  ['projets sélectionnés', 'projects'],
  ['projets personnels', 'projects'],
  ['formation', 'education'],
  ['formations', 'education'],
  ['études', 'education'],
  ['parcours académique', 'education'],
  ['diplômes', 'education'],
  ['certificats', 'certifications'],
  ['distinctions', 'awards'],
  ['prix', 'awards'],
  ['prix et distinctions', 'awards'],
  ['compétences techniques', 'skills'],
  ['connaissances techniques', 'skills'],
  ["centres d'intérêt", 'interests'],
  ["centres d'intérêts", 'interests'],
  // The same heading with the typographic apostrophe (U+2019), which word
  // processors and generated CVs write; foldDiacritics keeps it as is.
  ['centres d’intérêt', 'interests'],
  ['centres d’intérêts', 'interests'],
  ['intérêts', 'interests'],
  ['loisirs', 'interests'],
  // Hindi (modes/hi) — the same failure as the blocks around it: no Hindi title
  // resolved here, so cv.sections matched no section of a CV written in Hindi,
  // which modes/hi/README.md lists as a reason to use those modes, and the order
  // guard compared raw titles. "कौशल" and "करियर इतिहास" are the skills and
  // career-history terms in its glossary; the rest are each section's everyday
  // headings. Plurals are listed in both the anusvara spelling (दक्षताएं,
  // रुचियां) and the chandrabindu one (दक्षताएँ, रुचियाँ), and "प्रोफ़ाइल" with
  // and without the nukta: both are in common use, and foldDiacritics folds
  // neither onto the other.
  ['सारांश', 'summary'],
  ['पेशेवर सारांश', 'summary'],
  ['व्यावसायिक सारांश', 'summary'],
  ['करियर सारांश', 'summary'],
  ['प्रोफ़ाइल', 'summary'],
  ['प्रोफाइल', 'summary'],
  ['परिचय', 'summary'],
  ['मुख्य दक्षताएं', 'competencies'],
  ['मुख्य दक्षताएँ', 'competencies'],
  ['प्रमुख दक्षताएं', 'competencies'],
  ['प्रमुख दक्षताएँ', 'competencies'],
  ['दक्षताएं', 'competencies'],
  ['दक्षताएँ', 'competencies'],
  ['अनुभव', 'experience'],
  ['कार्य अनुभव', 'experience'],
  ['पेशेवर अनुभव', 'experience'],
  ['व्यावसायिक अनुभव', 'experience'],
  ['करियर इतिहास', 'experience'],
  ['परियोजनाएं', 'projects'],
  ['परियोजनाएँ', 'projects'],
  ['प्रमुख परियोजनाएं', 'projects'],
  ['प्रमुख परियोजनाएँ', 'projects'],
  ['प्रोजेक्ट्स', 'projects'],
  ['शिक्षा', 'education'],
  ['शैक्षिक योग्यता', 'education'],
  ['शैक्षणिक योग्यता', 'education'],
  ['शैक्षिक पृष्ठभूमि', 'education'],
  ['प्रमाणपत्र', 'certifications'],
  ['प्रमाण पत्र', 'certifications'],
  ['प्रमाणन', 'certifications'],
  ['पुरस्कार', 'awards'],
  ['सम्मान', 'awards'],
  ['पुरस्कार और सम्मान', 'awards'],
  ['पुरस्कार एवं सम्मान', 'awards'],
  ['कौशल', 'skills'],
  ['तकनीकी कौशल', 'skills'],
  ['स्किल्स', 'skills'],
  ['रुचियां', 'interests'],
  ['रुचियाँ', 'interests'],
  ['शौक', 'interests'],
  // Spanish — the same failure again: with no entries here, a Spanish CV
  // rendered in the documented modes/pdf.md order (Experiencia before Formación)
  // was rejected against a cv.md listing Formación first, and --allow-reorder was
  // the only way through. The vocabulary is what generated Spanish CVs render
  // (Perfil Profesional, Competencias Clave, Experiencia Profesional, Formación,
  // Certificaciones, Habilidades) plus each section's everyday synonyms. Keys are
  // folded through foldDiacritics below, so accented and unaccented spellings
  // both resolve.
  ['perfil', 'summary'],
  ['perfil profesional', 'summary'],
  ['resumen', 'summary'],
  ['resumen profesional', 'summary'],
  ['competencias', 'competencies'],
  ['competencias clave', 'competencies'],
  ['competencias principales', 'competencies'],
  ['experiencia', 'experience'],
  ['experiencia profesional', 'experience'],
  ['experiencia laboral', 'experience'],
  ['trayectoria profesional', 'experience'],
  ['proyectos', 'projects'],
  ['proyectos destacados', 'projects'],
  ['proyectos personales', 'projects'],
  ['proyectos y laboratorios', 'projects'],
  ['formación', 'education'],
  ['formación académica', 'education'],
  ['educación', 'education'],
  ['estudios', 'education'],
  ['certificaciones', 'certifications'],
  ['certificados', 'certifications'],
  ['premios', 'awards'],
  ['reconocimientos', 'awards'],
  ['premios y reconocimientos', 'awards'],
  ['habilidades', 'skills'],
  ['habilidades técnicas', 'skills'],
  ['conocimientos técnicos', 'skills'],
  ['herramientas e idiomas', 'skills'],
  ['intereses', 'interests'],
  // Turkish (modes/tr) — the same failure as the blocks around it: no Turkish
  // title resolved here, so cv.sections matched no section of a Turkish CV and
  // the order guard compared raw titles. "Beceriler" and "İş deneyimi" are the
  // skills and career-history terms in modes/tr/README.md; the rest are each
  // section's everyday headings. Lower-casing turns "İ" into "i" plus a dot that
  // foldDiacritics drops, so "İş" folds to "is"; the dotless "ı" stays as written.
  ['özet', 'summary'],
  // "Profil" is in the German block above.
  ['profesyonel özet', 'summary'],
  ['kariyer özeti', 'summary'],
  ['hakkımda', 'summary'],
  ['temel yetkinlikler', 'competencies'],
  ['yetkinlikler', 'competencies'],
  ['iş deneyimi', 'experience'],
  ['iş deneyimleri', 'experience'],
  ['deneyim', 'experience'],
  ['profesyonel deneyim', 'experience'],
  ['projeler', 'projects'],
  ['öne çıkan projeler', 'projects'],
  ['eğitim', 'education'],
  ['eğitim bilgileri', 'education'],
  ['sertifikalar', 'certifications'],
  ['ödüller', 'awards'],
  ['ödüller ve başarılar', 'awards'],
  ['beceriler', 'skills'],
  ['teknik beceriler', 'skills'],
  ['yetenekler', 'skills'],
  ['ilgi alanları', 'interests'],
  ['hobiler', 'interests'],
  // Vietnamese (modes/vi) — the same failure as the blocks around it: no
  // Vietnamese title resolved here, so cv.sections matched no section of a
  // Vietnamese CV and the order guard compared raw titles. "Kỹ năng" and "Lịch sử
  // nghề nghiệp" are the skills and career-history terms in modes/vi/README.md;
  // the rest are each section's everyday headings. foldDiacritics drops the tone
  // and vowel marks on both sides of the lookup; "đ" has no decomposition and
  // stays as written.
  ['tóm tắt', 'summary'],
  ['tóm tắt bản thân', 'summary'],
  ['giới thiệu bản thân', 'summary'],
  ['mục tiêu nghề nghiệp', 'summary'],
  ['năng lực cốt lõi', 'competencies'],
  ['năng lực chính', 'competencies'],
  ['kinh nghiệm làm việc', 'experience'],
  ['kinh nghiệm', 'experience'],
  ['lịch sử nghề nghiệp', 'experience'],
  ['quá trình làm việc', 'experience'],
  ['dự án', 'projects'],
  ['dự án tiêu biểu', 'projects'],
  ['dự án nổi bật', 'projects'],
  ['học vấn', 'education'],
  ['trình độ học vấn', 'education'],
  ['quá trình học tập', 'education'],
  ['chứng chỉ', 'certifications'],
  ['chứng nhận', 'certifications'],
  ['giải thưởng', 'awards'],
  ['danh hiệu', 'awards'],
  ['kỹ năng', 'skills'],
  ['kỹ năng chuyên môn', 'skills'],
  ['kỹ năng kỹ thuật', 'skills'],
  ['sở thích', 'interests'],
  // Italian (modes/it) — the same failure as the blocks around it: no Italian
  // title resolved here, so cv.sections matched no section of an Italian CV and
  // the order guard compared raw titles. A bare "Competenze" is the key-skills
  // block and "Competenze tecniche" the skills list, as the Spanish block reads
  // its own words.
  ['profilo', 'summary'],
  ['profilo professionale', 'summary'],
  ['sommario', 'summary'],
  ['riepilogo', 'summary'],
  ['chi sono', 'summary'],
  ['competenze', 'competencies'],
  ['competenze chiave', 'competencies'],
  ['competenze principali', 'competencies'],
  ['esperienza', 'experience'],
  ['esperienza professionale', 'experience'],
  ['esperienze professionali', 'experience'],
  ['esperienza lavorativa', 'experience'],
  ['esperienze lavorative', 'experience'],
  ['percorso professionale', 'experience'],
  ['progetti', 'projects'],
  ['progetti selezionati', 'projects'],
  ['progetti personali', 'projects'],
  ['formazione', 'education'],
  ['istruzione', 'education'],
  ['istruzione e formazione', 'education'],
  ['titoli di studio', 'education'],
  ['certificazioni', 'certifications'],
  ['certificati', 'certifications'],
  ['premi', 'awards'],
  ['riconoscimenti', 'awards'],
  ['premi e riconoscimenti', 'awards'],
  ['competenze tecniche', 'skills'],
  ['conoscenze tecniche', 'skills'],
  ['capacità tecniche', 'skills'],
  ['interessi', 'interests'],
  // Danish (modes/da) and Norwegian Bokmål (modes/nb) — the same failure as the
  // blocks around them: no title in either resolved here, so cv.sections matched
  // no section of such a CV and the order guard compared raw titles. The skills
  // and career-history terms are the ones in the two READMEs (Kompetencer,
  // Karriereforløb, Erhvervserfaring; Kompetanse, Arbeidserfaring, Yrkeserfaring);
  // the rest are each section's everyday headings, listed once where the two
  // languages share a spelling (Erfaring, Priser, Interesser).
  // "Profil" is in the German block and "Resumé" folds to the French "résumé", both above.
  ['sammenfatning', 'summary'],
  ['om mig', 'summary'],
  ['sammendrag', 'summary'],
  ['om meg', 'summary'],
  ['kernekompetencer', 'competencies'],
  ['kjernekompetanse', 'competencies'],
  ['erhvervserfaring', 'experience'],
  ['karriereforløb', 'experience'],
  ['arbejdserfaring', 'experience'],
  ['arbeidserfaring', 'experience'],
  ['yrkeserfaring', 'experience'],
  ['erfaring', 'experience'],
  ['projekter', 'projects'],
  ['prosjekter', 'projects'],
  ['uddannelse', 'education'],
  ['utdanning', 'education'],
  ['utdannelse', 'education'],
  ['certificeringer', 'certifications'],
  ['certifikater', 'certifications'],
  ['sertifiseringer', 'certifications'],
  ['sertifikater', 'certifications'],
  ['priser', 'awards'],
  ['udmærkelser', 'awards'],
  ['utmerkelser', 'awards'],
  ['kompetencer', 'skills'],
  ['kompetanse', 'skills'],
  ['færdigheder', 'skills'],
  ['tekniske færdigheder', 'skills'],
  ['ferdigheter', 'skills'],
  ['tekniske ferdigheter', 'skills'],
  ['interesser', 'interests'],
  ['fritidsinteresser', 'interests'],
  // Indonesian (modes/id) — the same failure as the blocks around it: no
  // Indonesian title resolved here, so cv.sections matched no section of an
  // Indonesian CV and the order guard compared raw titles. "Keahlian",
  // "Kompetensi" and "Riwayat karier" are the skills and career-history terms
  // in modes/id/README.md; the rest are each section's everyday headings.
  // "Profil" is already in the German block above.
  ['ringkasan', 'summary'],
  ['ringkasan profesional', 'summary'],
  ['tentang saya', 'summary'],
  ['kompetensi inti', 'competencies'],
  ['kompetensi utama', 'competencies'],
  ['pengalaman kerja', 'experience'],
  ['pengalaman', 'experience'],
  ['pengalaman profesional', 'experience'],
  ['riwayat karier', 'experience'],
  ['riwayat pekerjaan', 'experience'],
  ['proyek', 'projects'],
  ['proyek pilihan', 'projects'],
  ['pendidikan', 'education'],
  ['riwayat pendidikan', 'education'],
  ['sertifikasi', 'certifications'],
  ['sertifikat', 'certifications'],
  ['penghargaan', 'awards'],
  ['keahlian', 'skills'],
  ['kompetensi', 'skills'],
  ['keterampilan', 'skills'],
  ['keahlian teknis', 'skills'],
  ['keterampilan teknis', 'skills'],
  ['minat', 'interests'],
  ['hobi', 'interests'],
  // Chinese — the same failure the Polish block above fixes, for the two Chinese
  // markets this repo ships modes for: Traditional (modes/zh-TW) and Simplified
  // (modes/zh), rendered through templates/cv-template.zh-minimal.html. Both
  // scripts are listed against every key because a CV written in either renders
  // through this one alias table. The vocabulary is the repo's own: the
  // `sections` payload in tests/zh-minimal-template.test.mjs (个人简介, 核心能力,
  // 工作经历, 精选项目, 教育经历, 认证, 技术栈) and the modes' wording
  // (e.g. "專業摘要" in modes/zh-TW/oferta.md), plus the everyday synonyms of
  // each — the titles have no single canonical spelling because they come from
  // a user-supplied `sections` override, not from DEFAULT_SECTION_TITLES.
  ['專業摘要', 'summary'],
  ['专业摘要', 'summary'],
  ['摘要', 'summary'],
  ['個人簡介', 'summary'],
  ['个人简介', 'summary'],
  ['簡介', 'summary'],
  ['简介', 'summary'],
  ['核心能力', 'competencies'],
  ['核心競爭力', 'competencies'],
  ['核心竞争力', 'competencies'],
  ['工作經歷', 'experience'],
  ['工作经历', 'experience'],
  ['工作經驗', 'experience'],
  ['工作经验', 'experience'],
  ['專業經歷', 'experience'],
  ['专业经历', 'experience'],
  ['專案', 'projects'],
  ['项目', 'projects'],
  ['專案經驗', 'projects'],
  ['项目经验', 'projects'],
  ['專案經歷', 'projects'],
  ['项目经历', 'projects'],
  ['專案成就', 'projects'],
  ['项目成就', 'projects'],
  ['精選專案', 'projects'],
  ['精选项目', 'projects'],
  ['學歷', 'education'],
  ['学历', 'education'],
  ['教育背景', 'education'],
  ['教育經歷', 'education'],
  ['教育经历', 'education'],
  ['證照', 'certifications'],
  ['证照', 'certifications'],
  ['證書', 'certifications'],
  ['证书', 'certifications'],
  ['專業證照', 'certifications'],
  ['专业证书', 'certifications'],
  ['認證', 'certifications'],
  ['认证', 'certifications'],
  ['資格認證', 'certifications'],
  ['资格认证', 'certifications'],
  ['獲獎', 'awards'],
  ['获奖', 'awards'],
  ['獎項', 'awards'],
  ['奖项', 'awards'],
  ['榮譽', 'awards'],
  ['荣誉', 'awards'],
  ['技能', 'skills'],
  ['專長', 'skills'],
  ['专长', 'skills'],
  ['技術能力', 'skills'],
  ['技术能力', 'skills'],
  ['技術棧', 'skills'],
  ['技术栈', 'skills'],
  ['興趣', 'interests'],
  ['兴趣', 'interests'],
  // Arabic (modes/ar) — the same failure as the blocks around it: no Arabic
  // title resolved here, so cv.sections matched no section of an Arabic CV and
  // the order guard compared raw titles. "مهارات" and "التاريخ المهني" /
  // "الخبرات المهنية" are the skills and career-history terms in
  // modes/ar/README.md; the rest are each section's everyday headings, with and
  // without the definite article where both are common.
  ['ملخص', 'summary'],
  ['الملخص', 'summary'],
  ['ملخص مهني', 'summary'],
  ['نبذة', 'summary'],
  ['نبذة عني', 'summary'],
  ['الملف الشخصي', 'summary'],
  ['الكفاءات الأساسية', 'competencies'],
  ['الكفاءات', 'competencies'],
  ['الخبرات المهنية', 'experience'],
  ['الخبرة المهنية', 'experience'],
  ['الخبرة العملية', 'experience'],
  ['الخبرات العملية', 'experience'],
  ['التاريخ المهني', 'experience'],
  ['الخبرة', 'experience'],
  ['المشاريع', 'projects'],
  ['مشاريع', 'projects'],
  ['التعليم', 'education'],
  ['المؤهلات العلمية', 'education'],
  ['المؤهل العلمي', 'education'],
  ['الشهادات', 'certifications'],
  ['الشهادات المهنية', 'certifications'],
  ['الجوائز', 'awards'],
  ['الجوائز والتكريمات', 'awards'],
  ['المهارات', 'skills'],
  ['مهارات', 'skills'],
  ['المهارات التقنية', 'skills'],
  ['الاهتمامات', 'interests'],
  ['الهوايات', 'interests'],
  // Dutch (modes/nl) — the same failure as the blocks around it: no Dutch title
  // resolved here, so cv.sections matched no section of a Dutch CV and the
  // order guard compared raw titles. "Interesses" folds to the Portuguese key
  // below and already resolves, so it is not repeated.
  ['profiel', 'summary'],
  ['persoonlijk profiel', 'summary'],
  ['samenvatting', 'summary'],
  ['over mij', 'summary'],
  ['kerncompetenties', 'competencies'],
  ['competenties', 'competencies'],
  ['werkervaring', 'experience'],
  ['professionele ervaring', 'experience'],
  ['ervaring', 'experience'],
  ['loopbaan', 'experience'],
  ['projecten', 'projects'],
  ['geselecteerde projecten', 'projects'],
  ['opleiding', 'education'],
  ['opleidingen', 'education'],
  ['onderwijs', 'education'],
  ['certificaten', 'certifications'],
  ['certificeringen', 'certifications'],
  ['prijzen', 'awards'],
  ['onderscheidingen', 'awards'],
  ['vaardigheden', 'skills'],
  ['technische vaardigheden', 'skills'],
  ['kennis en vaardigheden', 'skills'],
  ["hobby's", 'interests'],
  // With the typographic apostrophe (U+2019), which foldDiacritics keeps.
  ['hobby’s', 'interests'],
  // Portuguese (pt-BR / pt-PT) — the same failure as Spanish above: modes/pt/
  // ships a Portuguese market set, but no Portuguese title resolved here, so
  // cv.sections matched no section of a Portuguese CV and the order guard fell
  // back to comparing raw titles. Titles that fold to a Spanish spelling
  // (competências, experiência, habilidades, perfil, certificados, prêmios)
  // already resolve through the Spanish block and are not repeated.
  ['resumo', 'summary'],
  ['resumo profissional', 'summary'],
  ['perfil profissional', 'summary'],
  ['sobre mim', 'summary'],
  ['competências principais', 'competencies'],
  ['competências-chave', 'competencies'],
  ['principais competências', 'competencies'],
  ['experiência profissional', 'experience'],
  ['experiências profissionais', 'experience'],
  ['histórico profissional', 'experience'],
  ['projetos', 'projects'],
  ['projetos pessoais', 'projects'],
  ['projetos selecionados', 'projects'],
  ['formação', 'education'],
  ['formação acadêmica', 'education'],
  // "Formação académica" (pt-PT) folds to the key above.
  ['educação', 'education'],
  ['escolaridade', 'education'],
  ['certificações', 'certifications'],
  ['cursos e certificações', 'certifications'],
  ['prêmios e reconhecimentos', 'awards'],
  ['competências técnicas', 'skills'],
  ['conhecimentos técnicos', 'skills'],
  ['interesses', 'interests'],
  // Russian (modes/ru) and Ukrainian (modes/ua) — the same failure as the blocks
  // above: no title in either resolved here, so cv.sections matched no section
  // of such a CV and the order guard compared raw titles. The skills and
  // career-history terms are the ones in the two READMEs (Навыки, Опыт работы;
  // Навички, Досвід роботи); the rest are each section's everyday headings.
  // foldDiacritics turns й into и and ї into і on both sides of the lookup.
  ['о себе', 'summary'],
  ['обо мне', 'summary'],
  ['профиль', 'summary'],
  ['про себе', 'summary'],
  ['профіль', 'summary'],
  ['ключевые навыки', 'competencies'],
  ['ключевые компетенции', 'competencies'],
  ['компетенции', 'competencies'],
  ['ключові навички', 'competencies'],
  ['ключові компетенції', 'competencies'],
  ['компетенції', 'competencies'],
  ['опыт работы', 'experience'],
  ['опыт', 'experience'],
  ['профессиональный опыт', 'experience'],
  ['досвід роботи', 'experience'],
  ['досвід', 'experience'],
  ['професійний досвід', 'experience'],
  ['проекты', 'projects'],
  ['проєкти', 'projects'],
  ['проекти', 'projects'],
  ['образование', 'education'],
  ['освіта', 'education'],
  ['сертификаты', 'certifications'],
  ['сертифікати', 'certifications'],
  ['награды', 'awards'],
  ['нагороди', 'awards'],
  ['навыки', 'skills'],
  ['технические навыки', 'skills'],
  ['навички', 'skills'],
  ['технічні навички', 'skills'],
  ['интересы', 'interests'],
  ['хобби', 'interests'],
  ['інтереси', 'interests'],
  ['хобі', 'interests'],
];
const SECTION_ALIASES = new Map(SECTION_ALIAS_ENTRIES.map(([alias, key]) => [foldDiacritics(alias), key]));

/**
 * The canonical section key for a heading title, or null when the table has
 * no entry for it. Emphasis markers (`*`, `_`, backticks, `~`), case, runs of
 * whitespace and diacritics are ignored, the same folding generate-pdf.mjs's
 * sectionKey() applies, so `## *Kenntnisse*` is Skills here as it is in the
 * PDF build. The title must otherwise match an entry whole, so
 * "Doświadczenie projektowe" is not Experience.
 *
 * @param {string} title heading text
 * @returns {string|null}
 */
function aliasSectionKey(title) {
  const folded = foldDiacritics(String(title ?? '').normalize('NFC').replace(/[*_`~]/g, '').replace(/\s+/g, ' ').trim().toLowerCase());
  return SECTION_ALIASES.get(folded) ?? null;
}

/**
 * lib/cv-markdown.mjs — read cv.md's structure through Pandoc-flavored
 * Markdown (#4879).
 *
 * cv-title-check.mjs, verify-cv-structure.mjs and jd-skill-gap.mjs each find
 * cv.md's sections and entries with regexes. Those regexes were written
 * against examples/cv-example.md, and a cv.md converted from a Word file with
 * Pandoc carries the same content in a different shape:
 *
 *   ## **[Professional Experience]{.smallcaps}**
 *
 *   ### **Acme Health, Inc.** --- New York, NY (Remote)
 *
 *   **Senior Director, Platform Engineering**\
 *   **09/2021 -- Present**
 *
 * Every check read that as "no Experience section" and degraded without a
 * word: cv-title-check compared 0 entries and still printed ✅. This module is
 * the one place that knows how to see through that shape, so the three checks
 * cannot drift apart again.
 *
 * Normalization is deliberately split in two:
 *   - normalizePandocLine() keeps structure: it drops hard breaks, unwraps
 *     `[text]{.class}` spans and turns Pandoc's `---` / `--` into the em / en
 *     dash they render as, but leaves `**bold**` and backslash escapes alone,
 *     so a caller can still ask "is this whole line bold?".
 *   - toPlainText() is for a value the caller has already located (a heading,
 *     a title, a dates line): it removes emphasis markers and unescapes.
 * Unescaping last matters: `\*\*` is a literal pair of asterisks, and turning
 * it into `**` before the bold test would invent emphasis that isn't there.
 *
 * Imports only lib/cv-section-aliases.mjs, a table with no imports of its
 * own, so doctor.mjs can use it without pulling in a check.
 */

// A whole line of three or more `-`, `*` or `_` is a thematic break (or YAML
// front matter), and a line starting with `|` is a table row. Neither is prose
// Pandoc would have smartened, so their dashes are left alone.
const THEMATIC_BREAK_RE = /^\s*([-*_])(?:\s*\1){2,}\s*$/;
const TABLE_ROW_RE = /^\s*\|/;

/**
 * Normalize one line of Pandoc Markdown without losing its structure.
 *
 * @param {string} line
 * @returns {string}
 */
function normalizePandocLine(line) {
  let s = String(line ?? '').replace(/\r$/, '');
  // Hard line break: a single trailing backslash. `\\` at the end is an
  // escaped literal backslash, not a break.
  s = s.replace(/(?<!\\)\\\s*$/, '');
  // Bracketed span with attributes: `[Experience]{.smallcaps}` → `Experience`.
  s = s.replace(/\[([^\]\n]*)\]\{[^}\n]*\}/g, '$1');
  if (!THEMATIC_BREAK_RE.test(s) && !TABLE_ROW_RE.test(s)) {
    // Pandoc's smart typography: `---` is an em dash, `--` an en dash.
    s = s.replace(/(?<!-)---(?!-)/g, '—').replace(/(?<!-)--(?!-)/g, '–');
  }
  return s;
}

/**
 * Plain text of an already-located value: emphasis markers removed, backslash
 * escapes (`\|`, `\$`, `\*`, ...) resolved, whitespace collapsed.
 *
 * @param {string} text
 * @returns {string}
 */
function toPlainText(text) {
  return String(text ?? '')
    .replace(/(?<!\\)(\*\*|__)/g, '')
    .replace(/\\([!-/:-@[-`{-~])/g, '$1')
    .replace(/\s+/g, ' ')
    .trim();
}

/**
 * The plain text of an ATX heading of exactly `level`, or null when `line` is
 * not one. Pandoc's trailing attribute block (`{#experience .unnumbered}`) and
 * optional closing hashes are dropped.
 *
 * @param {string} line a line already passed through normalizePandocLine()
 * @param {number} level
 * @returns {string|null}
 */
function headingText(line, level) {
  const m = String(line ?? '').match(new RegExp(`^#{${level}}\\s+(.+?)\\s*$`));
  if (!m) return null;
  const text = m[1]
    .replace(/\s*\{[^}]*\}\s*$/, '')
    .replace(/\s+#+\s*$/, '');
  return toPlainText(text);
}

/**
 * Split a `### Company {—|–|--|-} Location[ · descriptor]` entry heading into
 * its parts, or null when the heading has no separator. `line` is a raw
 * normalized line; anything that is not a level-3 heading returns null.
 *
 * @param {string} line a line already passed through normalizePandocLine()
 * @returns {{company: string, location: string}|null}
 */
function parseCompanyHeading(line) {
  const header = headingText(line, 3);
  if (header === null) return null;
  const match = header.match(/^(.+?)\s+(?:—|–|--|-)\s+(.+)$/);
  return match ? { company: match[1].trim(), location: match[2].trim() } : null;
}

const METRIC_NOUNS = [
  'users', 'customers', 'clients', 'employees', 'engineers', 'teams', 'companies',
  'partners', 'organizations', 'organisations', 'brands', 'countries',
  'hours', 'days', 'weeks', 'months', 'years', 'minutes', 'seconds',
  'requests', 'tokens', 'documents', 'workflows', 'pipelines', 'agents',
  'interviews', 'applications', 'offers', 'reports', 'cvs', 'resumes',
  'enrollments', 'enrolments', 'completions', 'courses', 'certifications',
  'certificates', 'sessions', 'responses', 'surveys', 'cohorts',
  'commits', 'contributions', 'repositories', 'repos', 'modules', 'tools',
  'servers', 'nodes', 'guides', 'articles', 'datasets', 'examples', 'deployments',
  'services', 'downloads', 'stars', 'lines', 'projects', 'integrations', 'tests',
  // Headcount outside software. The list above counts users, engineers and
  // repos, so a CV in operations, facilities, healthcare, education or the
  // trades produced NO claim for the one number those CVs actually inflate:
  // how many people were managed. "Managed 45 staff" against a source saying
  // 20 passed the gate silently, which is the exact fabrication class this
  // script exists to catch.
  'staff', 'personnel', 'people', 'technicians', 'operators', 'contractors',
  'consultants',
  'vendors', 'scientists', 'researchers', 'volunteers', 'students', 'patients',
  'crew',
  // People a candidate mentored or hired: "Mentored 12 interns" against a
  // source saying 3 passed, because none of these nouns was listed (#5348).
  'interns', 'mentees', 'apprentices', 'hires',
  // Physical assets and scale, for the same reason.
  'facilities', 'sites', 'buildings', 'rooms', 'labs', 'laboratories', 'plants',
  'machines', 'devices', 'instruments', 'vehicles', 'units', 'locations',
  'acres', 'hectares', 'shifts', 'rounds', 'inspections', 'audits', 'incidents',
  'alarms', 'tickets',
  // Education and training, for the same reason as the headcount block above.
  // 'students' and 'staff' were already here, but the nouns an education or
  // L&D CV actually inflates were not: how many people were put through a
  // program and how many sites it covered. "Trained 900+ candidates across 60
  // schools" against a source saying 250 and 20 passed the gate in silence.
  'candidates', 'trainees', 'learners', 'participants', 'attendees',
  'graduates', 'alumni', 'teachers', 'instructors', 'educators', 'faculty',
  'schools', 'districts', 'campuses', 'classrooms', 'programs', 'programmes',
  'workshops', 'assessments', 'exams',
  // Singular English forms, plus one plural that had no entry (#5406 review).
  // A count of one is not a plural: a German "1 Standort" read as "1 locations"
  // while an English source saying "1 location" produced no claim at all, so a
  // truthful translation was reported as invented. The lazy match still binds
  // the NEAREST noun, so "10 years as engineer" stays "10 years" and never
  // becomes ten engineers. The four singulars are guarded below when they act
  // as modifiers ("30 candidate interviews" counts interviews), while a direct
  // "1 Standort" still binds. "offices" is here for "3 Büros" against "3
  // offices": both fold to facilities. Each singular folds to its plural
  // canonical in NOUN_SYNONYMS below.
  'consultant', 'candidate', 'engineer', 'location', 'offices',
  // German (language.output: de / modes/de). Without these a German CV or cover
  // letter produced no count claim at all and only got the coverage warning,
  // so "45 Mitarbeiter" against a source saying 20 passed unchecked. Inflected
  // forms are listed explicitly (no stemming) and folded to the English
  // canonical noun in NOUN_SYNONYMS, so a German document checks against an
  // English or German source alike. German TIME nouns (Tage, Jahre, ...) are
  // deliberately left out: sources state durations as table cells ("Day
  // Streak | 316") far more often than as "316 Tage", so adding them would fail
  // truthful documents without catching the inflation class this gate targets.
  'mitarbeiter', 'mitarbeitende', 'mitarbeitenden', 'kunden', 'projekte',
  'projekten', 'standorte', 'standorten', 'zertifikate', 'zertifikaten',
  'blogbeiträge', 'blogbeiträgen', 'beiträge', 'beiträgen', 'posts',
  'werkzeuge', 'werkzeugen',
  'mitarbeitern', 'mitarbeiterinnen', 'teammitglieder', 'teammitgliedern',
  'nutzer', 'nutzern', 'entwickler', 'entwicklern', 'entwicklerinnen',
  'ingenieure', 'ingenieuren', 'ingenieurinnen',
  // Remaining German count nouns (#5125). Each form is listed explicitly and
  // folded to the English canonical noun in NOUN_SYNONYMS, the same rule the
  // block above follows. "Berater" was the gap review called out: a German CV
  // wrote "45 Berater" beside "10 Schulen" and only the schools count was read.
  // "Benutzer" is the other common spelling of "Nutzer"; both fold to users.
  'berater', 'beratern', 'beraterinnen',
  'bewerber', 'bewerbern', 'bewerbungen', 'kandidaten',
  'studenten', 'schüler', 'schülern', 'azubis', 'schulen',
  'standort', 'niederlassungen',
  'benutzer', 'benutzern', 'leute', 'leuten', 'personen',
  'ingenieur', 'büros', 'bürogebäude',
  // French (language.output: fr / modes/fr), on the same terms as German above:
  // plural forms listed explicitly and folded to the English canonical noun in
  // NOUN_SYNONYMS, so "Encadré 45 collaborateurs" checks against a cv.md that
  // says "45 employees". Nouns French spells like English (clients, sites,
  // services, audits, ...) were already read. Time nouns (ans, années, mois)
  // stay out for the reason the German block gives.
  'collaborateurs', 'collaboratrices', 'salariés', 'salariées', 'employés',
  'employées',
  'personnes', 'utilisateurs', 'utilisatrices', 'ingénieurs', 'ingénieures',
  'développeurs', 'développeuses', 'techniciens', 'techniciennes',
  'opérateurs', 'opératrices', 'équipes', 'stagiaires', 'apprentis',
  'alternants', 'étudiants', 'étudiantes', 'apprenants', 'formateurs',
  'enseignants', 'chercheurs', 'bénévoles', 'entreprises', 'sociétés',
  'partenaires', 'fournisseurs', 'prestataires', 'sous-traitants', 'pays',
  'projets', 'chantiers', 'usines', 'bâtiments', 'agences', 'magasins',
  'outils', 'serveurs', 'rapports', 'déploiements', 'formations',
  'clientes', 'recrutements', 'interventions',
  // Remaining French count nouns (#5125). "candidates" already reads because
  // French spells it like English; "membres" stays out deliberately, since
  // "membres du jury" or "membres actifs" is not a headcount.
  'candidats', 'écoles', 'bureaux',
];
// How many words may sit between a number and the noun it counts. The same
// regex parses the generated CV and the sources, so the window is symmetric by
// construction — but a window still decides WHETHER a claim exists, and the CV
// and its source rarely word a fact identically. At {0,2}, "~5 live Cloud Run
// deployments" (three modifiers) yielded no claim while the paraphrase
// "~5 Cloud Run deployments" (two) did, which broke the gate in both
// directions (#2279):
//
//   - a truthful CV failed, because the claim existed on the CV side only;
//   - a CHANGED number passed, because a 3-modifier phrasing on the CV side
//     produced no claim to compare — and catching invented numbers is the
//     entire point of this script.
//
// Four covers the phrasings seen in real CVs ("live Cloud Run deployments",
// "active monthly paying customers"). Widening cannot hide an invented number:
// it only ever extracts MORE claims, on both sides. A number is a hard barrier
// for the chain — modifiers are alphabetic only — so a wider window still
// cannot jump across an intervening figure to bind an unrelated noun.
const MODIFIER_WINDOW = 4;
// The number capture takes a magnitude as part of the number, in both the
// adjacent-suffix spelling (50k, 1.5M) and the spelled-out one (50 thousand, 1.5
// million), mirroring what the currency pattern below already does.
//
// Without the suffix branch the modifier window re-consumed that letter as a
// generic word, so "50k users" normalized to the claim "50 users" and matched a CV
// that said 50 — letting a 1000x inflation through the gate while a smaller "900
// users" was correctly caught.
//
// The spelled branch closes the same hole one magnitude further out. Left to the
// modifier window, "50 million" normalized to "50", so a source saying "Served 50
// users" was accepted as evidence for "Served 50 million users" — the 10^6 version
// of the same miss. SPELLED_MAGNITUDES folds each word onto the suffix it
// abbreviates, so both spellings of one quantity produce one claim and a document
// cannot pass by writing the magnitude out in words (#4872).
//
// Both branches require the magnitude to END the token, so "50kg users" (k not at
// a boundary) and "50 millionaire users" ("millionaire" is not the magnitude word)
// keep their previous normalization and still read as "50".
// Spelled-out magnitudes, folded onto the suffix each one abbreviates so that a
// quantity compares equal however it is written. The words mirror the existing
// `[kKmMbB]` suffix set exactly: a word with no suffix counterpart would be a
// magnitude the claim key has nothing to normalize it against.
const SPELLED_MAGNITUDES = new Map([
  ['thousand', 'k'],
  ['million', 'm'],
  ['billion', 'b'],
]);
[...SPELLED_MAGNITUDES.keys()].join('|');

// These four singulars were added for counts of one, but they also appear as
// attributive modifiers: "30 candidate interviews" counts the interviews, not
// thirty candidates. Let a singular bind only when no other listed count noun
// follows it as the head of the same noun phrase. Direct counts before a
// preposition, conjunction, relative pronoun, or common CV verb still bind:
// "1 engineer to support teams" stays one engineer, not one team. A second
// number is a hard barrier for the window, so "1 Standort mit 1 Ingenieur"
// still reads as two counts. Every other noun keeps the lazy nearest-noun rule.
const ATTRIBUTIVE_SINGULAR_NOUNS = new Set(['consultant', 'candidate', 'engineer', 'location']);
const BASE_COUNT_NOUNS = METRIC_NOUNS.filter((noun) => !ATTRIBUTIVE_SINGULAR_NOUNS.has(noun));
const ATTRIBUTIVE_BREAK_WORDS = [
  // Prepositions, conjunctions, and relative pronouns.
  'to', 'for', 'with', 'at', 'in', 'on', 'by', 'from', 'of', 'as', 'into',
  'onto', 'over', 'under', 'across', 'within', 'without', 'about', 'after',
  'before', 'during', 'per', 'via', 'through', 'between', 'among', 'against',
  'around', 'behind', 'beyond', 'despite', 'except', 'inside', 'outside',
  'toward', 'towards', 'upon', 'versus', 'than', 'near', 'and', 'or', 'but',
  'nor', 'so', 'yet', 'while', 'when', 'where', 'which', 'who', 'whom',
  'whose', 'that', 'if', 'because', 'since', 'although', 'though', 'whether',
  // Common CV verbs. A singular count followed by one of these is the head of
  // the phrase, not a modifier before the later noun.
  'lead', 'leads', 'leading', 'led', 'manage', 'manages', 'managed', 'managing',
  'support', 'supports', 'supported', 'supporting', 'build', 'builds', 'built',
  'building', 'run', 'runs', 'ran', 'running', 'own', 'owns', 'owned', 'owning',
  'drive', 'drives', 'drove', 'driven', 'driving', 'deliver', 'delivers',
  'delivered', 'delivering', 'develop', 'develops', 'developed', 'developing',
  'design', 'designs', 'designed', 'designing', 'create', 'creates', 'created',
  'creating', 'improve', 'improves', 'improved', 'improving', 'reduce',
  'reduces', 'reduced', 'reducing', 'increase', 'increases', 'increased',
  'increasing', 'grow', 'grows', 'grew', 'grown', 'growing', 'mentor',
  'mentors', 'mentored', 'mentoring', 'train', 'trains', 'trained', 'training',
  'coach', 'coaches', 'coached', 'coaching', 'partner', 'partners', 'partnered',
  'partnering', 'collaborate', 'collaborates', 'collaborated', 'collaborating',
  'serve', 'serves', 'served', 'serving', 'hire', 'hired', 'hiring', 'work',
  'works', 'worked', 'working', 'contribute', 'contributes', 'contributed',
  'contributing', 'base', 'based', 'basing', 'embed', 'embeds', 'embedded',
  'embedding', 'join', 'joins', 'joined', 'joining', 'use', 'uses', 'used',
  'using', 'have', 'has', 'had', 'having', 'make', 'makes', 'made', 'making',
  'help', 'helps', 'helped', 'helping', 'enable', 'enables', 'enabled',
  'enabling', 'allow', 'allows', 'allowed', 'allowing', 'require', 'requires',
  'required', 'requiring', 'keep', 'keeps', 'kept', 'keeping',
];
const ATTRIBUTIVE_BREAK_ALT = ATTRIBUTIVE_BREAK_WORDS.join('|');
const ATTRIBUTIVE_MODIFIER = String.raw`(?!\b(?:${ATTRIBUTIVE_BREAK_ALT})\b)\p{L}[\p{L}\p{M}-]*`;
[
  ...[...ATTRIBUTIVE_SINGULAR_NOUNS].map((noun) =>
    String.raw`${noun}(?!\s+(?:${ATTRIBUTIVE_MODIFIER}\s+){0,${MODIFIER_WINDOW - 1}}(?:${METRIC_NOUNS.join('|')})(?![\p{L}\p{N}]))`
  ),
  ...BASE_COUNT_NOUNS,
].join('|');

// Irregular verb forms, folded onto the base form so an inflection change is
// an allowed edit ("Led" -> "Leads"). Morphology, not meaning: this table
// never decides whether two different verbs are equivalent.
new Map(Object.entries({
  led: 'lead', built: 'build', ran: 'run', wrote: 'write', written: 'write', drove: 'drive',
  driven: 'drive', grew: 'grow', grown: 'grow', made: 'make', took: 'take', taken: 'take',
  began: 'begin', begun: 'begin', brought: 'bring', sold: 'sell', taught: 'teach', won: 'win',
  held: 'hold', kept: 'keep', spent: 'spend', sent: 'send', found: 'find', gave: 'give',
  given: 'give', met: 'meet', oversaw: 'oversee', overseen: 'oversee', understood: 'understand',
  chose: 'choose', chosen: 'choose', rose: 'rise', risen: 'rise', knew: 'know', known: 'know',
  saw: 'see', seen: 'see', thought: 'think', bought: 'buy', did: 'do', done: 'do', became: 'become',
  stood: 'stand', told: 'tell', said: 'say', paid: 'pay', dealt: 'deal', struck: 'strike',
  spoke: 'speak', spoken: 'speak', broke: 'break', broken: 'break', drew: 'draw', drawn: 'draw',
  rebuilt: 'rebuild', rewrote: 'rewrite', rewritten: 'rewrite', undertook: 'undertake',
  undertaken: 'undertake', shut: 'shut', cut: 'cut', set: 'set', put: 'put', let: 'let',
}));


// Simplified Chinese (#5290). The English path above assumes space-delimited
// words at every step: the opening verb is the first letter run, statements end
// at ". ", clauses split on "and", and entries link on shared words. Chinese
// has no spaces, so the first letter run is the whole clause up to the next
// punctuation mark and no step above can read it. Each step therefore has a
// Chinese counterpart below, and `SCOPE_PROFILES` picks the set by language.
//
// The tiers mean what the English ones mean. Left out on purpose, like
// `driven`: 推动/推进, which read as causation ("推动了转化率提升") as often as
// ownership, and 管理, which is as often the noun (项目管理) as the verb.
const ZH_SCOPE_VERB_TIERS = new Map([
  // Tier 1 — participation.
  ['参与', 1], ['协助', 1], ['配合', 1], ['支持', 1], ['贡献', 1], ['辅助', 1],
  // Tier 2 — execution.
  ['开发', 2], ['实现', 2], ['设计', 2], ['搭建', 2], ['构建', 2], ['完成', 2], ['编写', 2],
  // Tier 3 — ownership.
  ['主导', 3], ['负责', 3], ['牵头', 3], ['带领', 3], ['领导', 3], ['统筹', 3], ['主持', 3],
  ['独立完成', 3], ['独立开发', 3], ['独立负责', 3], ['从零搭建', 3], ['从0到1', 3], ['从零到一', 3],
]);
// Longest first, so 独立完成 wins over 完成 and 独立负责 over 负责.
[...ZH_SCOPE_VERB_TIERS.keys()].sort((a, b) => b.length - a.length);

/**
 * @param {string} targetText generated candidate-facing HTML/Markdown/text
 * @param {{ sourcePaths?: string[], planTexts?: string[], configPath?: string, cwd?: string }} options
 *   planTexts: what the candidate wrote for one document, such as the answers
 *   for a cover letter. They support only a number the document states as a
 *   plan, never an employer, title, tool, or past experience. The rendered
 *   letter is not passed here, or every claim in it would support itself.
 * @returns {{ verdict: 'pass'|'warn'|'block', invented: string[], unsupportedFacts: object[], advisoryFacts: object[], forbidden: string[], warnings: string[] }}
 * @throws when the config is invalid
 */
/**
 * Reduce markdown links to their visible text, so a claim that spans a link is
 * compared with the words a reader sees. Handles inline links whose target holds
 * balanced parentheses or a title (`[a](https://x/Foo_(bar) "t")`), reference
 * links (`[a][id]`, `[a][]`) and their definitions (`[id]: https://x "t"`),
 * which are read the way CommonMark reads them (see the rules below).
 * A bracket pair with no link target after it is left alone.
 */
function collapseMarkdownLinks(text, { keepLines = false } = {}) {
  // keepLines puts back the line breaks a removed span held, so the result
  // has the same line numbers as the input (claimEvidence cites lines).
  // A link kept as its label, with keepLines the line breaks around the label
  // in place: those before it, then those after it.
  const keep = (link, label) => {
    if (!keepLines) return label;
    const start = /^\[\s*/.exec(link)[0].length;
    const lineBreaks = (span) => span.replace(/[^\n]/g, '');
    return lineBreaks(link.slice(0, start)) + label + lineBreaks(link.slice(start + label.length));
  };
  let out = '';
  let i = 0;
  const opener = /\[\s*([^\][]*?)\s*\]\(/y;
  while (i < text.length) {
    if (text[i] === '[') {
      opener.lastIndex = i;
      const m = opener.exec(text);
      if (m) {
        let depth = 1;
        let j = opener.lastIndex;
        while (j < text.length && depth > 0) {
          if (text[j] === '\\') { j += 2; continue; }
          if (text[j] === '(') depth++;
          else if (text[j] === ')') depth--;
          j++;
        }
        if (depth === 0) {
          out += keep(text.slice(i, j), m[1]);
          i = j;
          continue;
        }
      }
    }
    out += text[i++];
  }
  out = out.replace(/\[\s*([^\][]*?)\s*\]\s?\[[^\][]*\]/g, (link, label) => keep(link, label));
  // A definition is dropped whole. Anything that is not one, as CommonMark
  // reads it, is text a reader sees and stays:
  //   - it starts its line, after at most three spaces, and cannot interrupt a
  //     paragraph, so the line above is blank or a heading, or there is none;
  //   - its target sits on the label's line or the next one, and a target in
  //     angle brackets may hold spaces (`<./Terraform portfolio.pdf>`);
  //   - an optional title, quoted or in parentheses, follows on the target's
  //     line or the next, and may wrap, but never across a blank line;
  //   - nothing else follows on its last line.
  // A definition right under another one starts its block only once the one
  // above is gone, so the pass repeats until nothing changes.
  const sp = String.raw`[^\S\r\n]`;
  const wrap = String.raw`\r?\n(?!${sp}*$)`;
  const title = String.raw`(?:"(?:[^"\r\n]|${wrap})*"|'(?:[^'\r\n]|${wrap})*'|\((?:[^()\r\n]|${wrap})*\))`;
  const paragraphAbove = String.raw`^(?!${sp}{0,3}#{1,6}(?:${sp}|$))${sp}*\S[^\r\n]*\r?\n`;
  const definition = new RegExp(String.raw`^(?<!${paragraphAbove})${sp}{0,3}\[[^\][]+\]:${sp}*(?:\r?\n${sp}*)?(?:<[^<>\r\n]*>|\S+)(?:(?:${sp}+|${sp}*\r?\n${sp}*)${title})?${sp}*(?=\r?$)`, 'gm');
  for (let before = ''; before !== out;) {
    before = out;
    out = out.replace(definition, (span) => (keepLines ? blankSpan(span) : ' '));
  }
  return out;
}

/** Blank a span of text and keep its line breaks, so line numbers stay put. */
function blankSpan(span) {
  return span.replace(/[^\n]/g, ' ');
}

// ── JD skill extraction (regex, no LLM) ─────────────────────────────
//
// Looks for lines/phrases under common JD requirement headers and comma/
// bullet-separated skill lists. Deliberately conservative: under-extracting
// (missing a skill) is recoverable by the user reading the JD themselves;
// over-extracting noise into "required skills" is not — it would misreport
// gaps that aren't real.

// Qualified requirement headings (#6255), kept apart so scanJd() can tell a
// line matched by one of them from the older requirement headings.
const QUALIFIED_REQUIREMENT_ARMS = [
  // The ^ anchor means the keyword has to be the heading's first word, so
  // a qualified noun heading — Amazon's "Basic Qualifications", Google's
  // "Minimum Qualifications", "Role Qualifications", "Key Requirements" —
  // matched nothing and the JD reported no-requirements-section (#6255).
  // The qualifier is a closed list, not "any words": an open prefix would
  // turn a prose line such as "Gather and document requirements" into a
  // heading and open a block in the middle of the responsibilities.
  // The lookahead also requires the keyword to END the heading (or be
  // followed by ":" / "("): without it, a bare requirement line such as
  // "Technical requirements include Python and Kubernetes" read as a
  // heading and its skills were dropped. Closing heading markers
  // ("## Basic Qualifications ##", "【Basic Qualifications】") still end it.
  '(?:(?:basic|minimum|key|core|job|role|position|technical|essential|desired|desirable|additional|mandatory|general|specific|candidate|professional|education(?:al)?)\\s+){1,2}(?:requirement|qualification)(?=s?[\\s#\u3011]*(?:[:\uFF1A(\uFF08]|$))',
  // US public-sector postings title the block "Knowledge, Skills, and
  // Abilities" (KSAs), "Experience, Skills, and Abilities", or both joined
  // by a slash: "Knowledge/Experience, Skills, and Abilities" (#6255).
  // Same end-of-heading lookahead, for the same prose-line reason.
  '(?:(?:knowledge|experience|education)(?:\\s*\\/\\s*(?:knowledge|experience|education))?,?\\s+)?skills,?\\s+(?:and|&)\\s+abilit(?:y|ies)(?=[\\s#\u3011]*(?:[:\uFF1A(\uFF08]|$))',
];
const QUALIFIED_REQUIREMENT_HEADER_RE = new RegExp(
  '^#{0,6}\\s*\u3010?\\s*(?:' + QUALIFIED_REQUIREMENT_ARMS.join('|') + ')',
  'im'
);

// Real postings rarely use the word "Requirements". The literal-only list
// missed the phrasings most modern ATS boards actually ship ("What we're
// looking for", "Who you are", "You may be a good fit if", "You have"), so a
// JD could yield zero skills - which reads identically to "no gaps found" and
// is the more dangerous of the two failure modes this file warns about.
//
// CJK characters are \W (non-word), so the s?\b suffix that works for ASCII
// terms would always fail after a Chinese heading: \b asserts between \w and
// \W, and after a CJK char the following whitespace / colon / newline is also
// \W, so no boundary fires. The fix is a separate alternation arm for CJK
// terms that drops s?\b; both arms share the same ^#{0,6}\s* prefix.
//
// The prefix itself stays #{0,6} — it is NOT widened to also swallow `*`/`_`.
// A bolded heading with no markdown hash ("**What We're Looking For**") is
// handled instead by stripping `**`/`__` pairs from the line before testing
// it against this pattern (see stripBoldMarkers() and its call site in
// scanJd(), #4273). Widening the prefix character class was the first thing
// tried here and it regressed a real, common shape: an asterisk-BULLET whose
// text happens to start with a keyword — "* Required: Python and
// Kubernetes" — would have its leading `*` consumed as a heading marker,
// misclassifying the bullet itself as a new heading (and dropping the
// skills on that exact line, since a heading match short-circuits before
// bullet extraction runs). Stripping only doubled `**`/`__` markers — never
// a single `*`/`_` — leaves a literal bullet character untouched, since a
// real bullet is one asterisk, not two.
const PREFERRED_HEADER_TERMS = [
  'preferred', 'nice[- ]to[- ]have',
  'it\\s+would\\s+be\\s+great\\s+if\\s+you\\s+ha(?:ve|d)',
];
const PREFERRED_HEADER_TERMS_CJK = [
  '\u52A0\u5206\u9879',         // 加分项 (zh-CN)
  '\u52A0\u5206\u9805\u76EE',   // 加分項目
  '\u52A0\u5206\u689D\u4EF6',   // 加分條件
];

const REQUIREMENT_HEADER_RE = new RegExp(
  '^#{0,6}\\s*\u3010?\\s*(?:(?:' + [
    'required', 'requirements', 'qualifications', 'must[- ]have', ...PREFERRED_HEADER_TERMS,
    // (?:'|’)?\s*re|\s+are (not just (?:'|’)?\s*re): the contracted-only form
    // matched "we're"/"we re" but not the equally common uncontracted "we are"
    // (#4273 — the Netflix posting that surfaced this used the uncontracted,
    // bolded form of this exact heading).
    "what\\s+we(?:(?:'|’)?\\s*re|\\s+are)\\s+looking\\s+for",
    "what\\s+you(?:(?:'|’)ll|\\s+will)?\\s+bring",
    'who\\s+you\\s+are',
    'about\\s+you',
    'your\\s+(?:background|experience|profile)',
    'you\\s+(?:may|might|could)\\s+be\\s+a\\s+good\\s+fit',
    // Ashby's default template ships a bare "YOU HAVE:" heading (no markdown
    // hashes - already allowed by the ^#{0,6} prefix). Without this the whole
    // requirements block is invisible even though the bullets under it are
    // perfectly well formed.
    "you(?:(?:'|’)ll|\\s+will)?\\s+have",
    // Postings that phrase must-have/nice-to-have as full sentences rather
    // than noun headings.
    "it(?:'|’)?s\\s+important\\s+to\\s+us\\s+that\\s+you\\s+have",
    'ideal\\s+candidate',
    'skills\\s+(?:and|&)\\s+experience',
    ...QUALIFIED_REQUIREMENT_ARMS,
  ].join('|') + ')s?\\b|(?:' + [
    // Spanish (es-419 / es-ES) requirement headers. A Spanish-language
    // posting's requirements block is invisible to the English list above, so
    // every Spanish JD read as "no-requirements-section" — the same gap the
    // zh-TW / zh-CN entries below close for Chinese postings. `modes/es/`
    // makes the Spanish market a supported one.
    'requisitos',
    'requisitos?\\s+(?:del\\s+puesto|de\\s+la\\s+empresa|del\\s+equipo|principales|m\\u00ednimos)',
    'requerimientos',
    'requerimientos?\\s+(?:del\\s+puesto|espec\\u00edficos|generales)',
    'calificaciones',
    'calificaciones?\\s+(?:requeridas|necesarias)',
    'qu[eé]\\s+buscamos',
    'lo\\s+que\\s+buscamos',
    'lo\\s+que\\s+necesitas',
    'lo\\s+que\\s+esperamos',
    'perfil\\s+(?:del\\s+cargo|de\\s+la\\s+empresa|requerido|ideal)',
    'conocimientos',
    'conocimientos?\\s+(?:requeridos|necesarios)',
    'habilidades',
    'habilidades?\\s+(?:requeridas|necesarias)',
    'competencias',
    'competencias?\\s+(?:requeridas|necesarias)',
    'para\\s+el\\s+puesto',
  ].join('|') + ')\\b|(?:' + [
    // zh-TW / zh-CN requirement headers.
    // 104 / 1111 / CakeResume / Yourator all use variants of these headings.
    '\u61C9\u5FB5\u689D\u4EF6',   // 應徵條件
    '\u8CC7\u683C\u689D\u4EF6',   // 資格條件
    '\u8077\u52D9\u9700\u6C42',   // 職務需求
    '\u689D\u4EF6\u8981\u6C42',   // 條件要求
    '\u4EFB\u8077\u8CC7\u683C',   // 任職資格
    '\u5FC5\u8981\u689D\u4EF6',   // 必要條件
    '\u57FA\u672C\u8981\u6C42',   // 基本要求 (same code points in zh-TW and zh-CN)
    '\u8077\u4F4D\u8981\u6C42',   // 職位要求
    // zh-CN (Simplified). The entries above use Traditional code points
    // (職 U+8077, 資 U+8CC7, 條 U+689D, 項 U+9805), so a Simplified posting
    // (职 U+804C, 资 U+8D44, 条 U+6761, 项 U+9879) never matched them.
    '\u804C\u4F4D\u8981\u6C42',   // 职位要求
    '\u5C97\u4F4D\u8981\u6C42',   // 岗位要求
    '\u5C97\u4F4D\u57FA\u672C\u8981\u6C42', // 岗位基本要求
    '\u4EFB\u804C\u8981\u6C42',   // 任职要求
    '\u4EFB\u804C\u8D44\u683C',   // 任职资格
    '\u6761\u4EF6\u8981\u6C42',   // 条件要求
    ...PREFERRED_HEADER_TERMS_CJK,
  ].join('|') + ')).*$',
  'im'
);

// Headers that end a requirements block even when the posting uses no markdown
// heading levels. Without this the block stayed open to end-of-file and swept
// the benefits list into "required skills" - turning perks like "401k",
// "Equity" and "Carrot" into reported skill gaps.
//
// Same #{0,6} prefix, same reason for leaving it unwidened, as
// REQUIREMENT_HEADER_RE above: a bolded "**Benefits**" with no markdown hash
// is handled by stripBoldMarkers() before this pattern ever sees the line,
// not by letting the prefix itself swallow `*`/`_` (#4273).
const NON_REQUIREMENT_HEADER_RE = new RegExp(
  '^#{0,6}\\s*\u3010?\\s*(?:(?:' + [
    // Responsibilities. The negative lookahead keeps "You will have" on the
    // requirements side — this list is tested BEFORE REQUIREMENT_HEADER_RE in
    // scanJd(), so without it a "You will have:" heading would close a block
    // instead of opening one. Bare "YOU WILL" must close: the fallback that
    // ends a block on a new heading only fires for markdown headings (#{1,6}),
    // so an unhashed responsibilities heading left the block open and scored
    // its duties as required skills.
    'you\\s+will(?!\\s+have)',
    'benefits?', 'perks?', 'benefits\\s+and\\s+perks', 'compensation', 'salary', 'pay\\s+range',
    'what\\s+we\\s+offer', 'why\\s+(?:join|work|this\\s+role)',
    'about\\s+(?:us|the\\s+company|the\\s+team|the\\s+role)',
    'how\\s+(?:and\\s+where\\s+)?we\\s+work',
    'equal\\s+opportunity', 'eeo', 'diversity',
    'interview\\s+process', 'how\\s+to\\s+apply', 'to\\s+apply',
    'our\\s+(?:stack|process|values|mission)',
    // Spanish (es-419 / es-ES) closing headers. Without them a Spanish
    // posting's "Beneficios" block stays open and its perks are scored as
    // required skills — the same failure the English closers prevent.
    'beneficios?', 'funciones?', 'responsabilidades?',
    'lo\\s+que\\s+ofrecemos', 'qu[eé]\\s+ofrecemos', 'nuestro\\s+ofrecimiento',
    'acerca\\s+de\\s+nosotros', 'acerca\\s+de\\s+la\\s+empresa',
    'c[oó]mo\\s+postular', 'postulaci[oó]n', 'proceso\\s+de\\s+selecci[oó]n',
    'etapas\\s+del\\s+proceso',
  ].join('|') + ')\\b|(?:' + [
    // zh-TW / zh-CN closing headers — drops \b for the same CJK reason.
    '\u5DE5\u4F5C\u5167\u5BB9',   // 工作內容
    '\u5DE5\u4F5C\u8077\u8CAC',   // 工作職責
    '\u8077\u8CAC\u7BC4\u758A',   // 職責範疇
    '\u798F\u5229',               // 福利
    '\u85AA\u8CC7',               // 薪資
    '\u85AA\u916C',               // 薪酬 (zh-CN)
    '\u516C\u53F8\u4ECB\u7D39',   // 公司介紹
    '\u95DC\u65BC\u6211\u5011',   // 關於我們
    '\u61C9\u5FB5\u65B9\u5F0F',   // 應徵方式
    '\u5982\u4F55\u61C9\u5FB5',   // 如何應徵
    // zh-CN (Simplified) closing headers.
    '\u5DE5\u4F5C\u5185\u5BB9',   // 工作内容
    '\u5DE5\u4F5C\u804C\u8D23',   // 工作职责
    '\u5C97\u4F4D\u804C\u8D23',   // 岗位职责
    '\u804C\u4F4D\u63CF\u8FF0',   // 职位描述
    '\u85AA\u8D44',               // 薪资
    '\u516C\u53F8\u4ECB\u7ECD',   // 公司介绍
    '\u5173\u4E8E\u6211\u4EEC',   // 关于我们
  ].join('|') + ')).*$',
  'im'
);

// `\r?$` is required, not cosmetic: JS treats \r as a line terminator, so `.`
// cannot consume it and a bare `$` never matches on a CRLF-split line.
//
// Numbered items count as list items too. Chinese postings (and many others)
// number their requirements instead of bulleting them: "1、", "1．", "1)",
// "（1）", "①". An ASCII "1." or "1)" needs whitespace after it, so a figure
// such as "3.5+ years" is not read as item 3.
const BULLET_LINE_RE = /^\s*(?:[-*•]|\d{1,2}(?:[.)]\s|[、．）])|[(（]\d{1,2}[)）]|[\u2460-\u2473])\s*(.+)\r?$/;

// Strip markdown STRONG-emphasis markers (`**text**` / `__text__`) so a
// bolded heading with no `#` at all — "**What We're Looking For**" — still
// reaches REQUIREMENT_HEADER_RE / NON_REQUIREMENT_HEADER_RE's own `#{0,6}`
// prefix as if the bold wrapper were never there (#4273).
//
// Only doubled markers: a single `*`/`_` is left completely alone, on
// purpose. `*` is also how a plain markdown bullet starts (BULLET_LINE_RE),
// and a bullet whose text happens to start with a keyword — "* Required:
// Python and Kubernetes" — must stay a bullet, not become a misdetected
// heading that swallows its own line's skills before bullet extraction ever
// runs. `**` (two characters) can never be a single-asterisk bullet marker,
// so this global-replace has no bullet-collision case to worry about.
function stripBoldMarkers(line) {
  return line.replace(/\*\*|__/g, '');
}

// A conservative skill-token extractor: pulls comma/slash/and-separated
// technical-looking tokens out of a requirement bullet, rather than treating
// the whole bullet as one skill string (JD bullets are often full sentences).
//
// Trailing boundary: \b fails at symbol edges (\bC\+\+\b needs a word char
// AFTER the +), so C++/C#/F# would never match standalone — same bug and fix
// as upskill.mjs's SKILL_PATTERN, where (?!\w) is equivalent to \b for
// word-char edges and correct for symbol edges. Because the char class here
// is greedy and contains ".", the last token char is additionally pinned to
// a word char / # / + so a sentence-ending period is never swallowed into
// the token ("Docker." still extracts as "Docker"). The leading \b stays:
// tokens start with [A-Z], a word char, where \b and (?<!\w) are equivalent.
const SKILL_TOKEN_RE = /\b([A-Z][A-Za-z0-9+.#]{0,29}[A-Za-z0-9+#](?:\.[a-z]{2,4})?)(?!\w)/g;

// Deliberately broad: this list exists specifically to stop generic
// capitalized nouns/adjectives from JD bullets (e.g. "Bachelor's degree
// required", "3+ years of experience") from being misreported as missing
// "skills" — the exact failure mode this file's design note warns against.
const STOPWORDS = new Set([
  'the', 'and', 'for', 'with', 'you', 'your', 'our', 'this', 'that', 'these', 'those',
  'must', 'able', 'ability', 'strong', 'excellent', 'proven', 'a', 'an', 'or', 'in', 'of', 'to', 'as', 'is', 'are',
  // degree / education boilerplate
  'bachelor', 'bachelors', 'master', 'masters', 'degree', 'diploma', 'certification', 'certificate',
  // experience / seniority boilerplate
  'experience', 'years', 'year', 'senior', 'junior', 'entry', 'level', 'minimum', 'preferred', 'required',
  // Preferred bullet markers are not skill names.
  'nice', 'plus',
  // generic sentence-starters that show up capitalized at the start of a bullet
  'candidates', 'candidate', 'applicants', 'applicant', 'ideal', 'successful',
  'knowledge', 'understanding', 'familiarity', 'exposure', 'background',
  'skills', 'skill', 'communication', 'team', 'teams', 'work', 'working',
  // Capitalized bullet-openers that read as skills but describe the candidate's
  // disposition, not a technology ("Deep fluency in…", "Interest in…").
  'deep', 'interest', 'genuine', 'solid', 'comfortable', 'passion', 'passionate',
  'track', 'record', 'real', 'bonus', 'plus', 'hands', 'proficiency', 'fluency',
  'expertise', 'demonstrated', 'extensive', 'practical', 'good', 'great', 'clear',
  // Capitalized words that name a field or an artifact, not a skill a CV can
  // list: "AI tools", "build a Demo" (#5292). Specific AI skills (RAG, LLMs,
  // Prompt Engineering, ...) are still read through the shared vocabulary.
  'ai', 'demo',
]);

// A known skill that is more than one word (#5292). SKILL_TOKEN_RE reads one
// word at a time, so "Prompt Engineering" came out as two gaps, "Prompt" and
// "Engineering", neither of which canonicalize() knows, and a CV that lists
// "Prompt Engineering" could never satisfy them. The shared vocabulary already
// has these phrases, so they are matched from SKILL_PATTERN before the
// single-word pass rather than through a second tokenizer here.
//
// Only phrases that start with a capital letter, the same conservative rule as
// SKILL_TOKEN_RE: a lowercase bullet still extracts nothing (see
// diagnoseExtraction()). The JD's own spelling is kept, as for single words;
// classifySkillGaps() canonicalizes it.
function isPhraseMatch(match) {
  return /\s/.test(match) && /^[A-Z]/.test(match);
}

// Requirement text written in Chinese is never a candidate: SKILL_TOKEN_RE and
// the shared vocabulary are both Latin-script. A requirement line that still
// has this many Han characters once its skill tokens are taken out is recorded
// as not read, so the output can say the check covered it only partly
// (#5292). Four, not one: short connectives such as 熟悉, 精通 and 优先 sit
// around Latin skill names in fully read lines, and are two characters each.
const UNREAD_HAN_MIN = 4;
const HAN_RE = /\p{Script=Han}/gu;

const PREFERRED_HEADER_RE = new RegExp(
  '^#{0,6}\\s*\u3010?\\s*(?:(?:' + [...PREFERRED_HEADER_TERMS, 'bonus(?:\\s+points)?', 'plus(?:es)?'].join('|') + ')s?\\b|(?:'
  + PREFERRED_HEADER_TERMS_CJK.join('|') + ')).*$',
  'im'
);

function isPreferredHeader(text) {
  // Reuse the already recognized qualified-heading grammar. A qualifier may
  // follow "Additional", while a mixed required/preferred label is uncertain.
  if (/\b(?:required|mandatory|must)\b/i.test(text)) return false;
  return PREFERRED_HEADER_RE.test(text)
    || (QUALIFIED_REQUIREMENT_HEADER_RE.test(text) && /\b(?:desired|desirable)\b/i.test(text));
}

// Preferred terms identify the class; the rest of the line's shape decides
// whether that class applies to a whole section or only this requirement.
function isPreferredSectionHeader(line) {
  const raw = line.trim();
  const text = stripBoldMarkers(raw);
  if (BULLET_LINE_RE.test(text) || !isPreferredHeader(text)) return false;
  const label = text.replace(/^#{1,6}\s+/, '').replace(/\s+#+$/, '')
    .replace(/^【\s*|\s*】$/g, '').trim();
  // Sentence punctuation wins even inside bold or a Markdown heading.
  if (/[.!?。！？]$/.test(label)) return false;
  if (/[:：]$/.test(label) || /^#{1,6}\s/.test(raw)
    || /^(?:\*\*[^*]+\*\*|__[^_]+__)$/.test(raw)) return true;
  // Preserve the existing heading-plus-inline-list form, e.g.
  // "Preferred: Rust; Scala"; a colon inside prose alone is not enough.
  if (/[:：].+[;,、，；]/.test(label)) return true;
  // Five words include "Nice to have backend experience" and
  // "Preferred Skills and Experience", but exclude the six-word prose
  // "Bonus points if you know Rust". The 60-code-point cap also bounds
  // whitespace-free text (e.g. CJK). These are conservative shape limits,
  // not a vocabulary of allowed heading nouns; explicit markup has no cap.
  return !/[.!?。！？:：;,，；()（）]/.test(label)
    && label.split(/\s+/).length <= 5 && [...label].length <= 60;
}

// Explicit optional wording can follow the skill list, too. Keep the scope
// to one line; a following bullet still inherits its own section's class.
function requirementLineClass(text, blockClass) {
  const line = stripBoldMarkers(text).trim();
  // A negated requirement is optional; "required, not just a plus" is not.
  const explicitlyOptional = /\bpreferred\s+but\s+not\s+required[.!]?$/i.test(line);
  const optionalWording = /\b(?:a plus|preferred|nice[- ]to[- ]have)[.!]?$/i.test(line)
    || /^bonus\s+points\s+if\b/i.test(line);
  const optionalLine = explicitlyOptional || (optionalWording
    && !/\b(?:not|never|required|mandatory|must)\b/i.test(line));
  return isPreferredHeader(line) || optionalLine ? 'preferred' : blockClass;
}

// The Set scanJd() collects skills into, plus the requirement lines it could
// not read. A Set subclass, so addSkillTokens() keeps its (text, skills)
// signature at every call site.
class SkillCollector extends Set {
  constructor() {
    super();
    this.unreadLines = [];
  }
}

/**
 * Scan a JD once, returning both the extracted skills and whether a
 * requirement-style section was ever opened.
 *
 * `sawRequirementSection` is what lets the caller tell apart the two very
 * different reasons an extraction can come back empty: "I never found a
 * requirements section, so I checked nothing" versus "I checked one and
 * recognized none of its terms". Both print as zero skills, and the first is
 * the one that silently skips the gate in modes/pdf.md Step 4.
 *
 * Kept as one state machine with extractJdSkills deliberately: a second copy of
 * the block-open/block-close logic would drift from this one, which is the exact
 * failure the shared skill-extract.mjs module was introduced to end.
 *
 * @param {string} jdText
 * @returns {{skills: string[], sawRequirementSection: boolean, unreadLines: string[],
 *   required: string[], preferred: string[], sawRequiredSection: boolean, sawPreferredSection: boolean, hasAlternativeRequirements: boolean}}
 */
function scanJd(jdText) {
  const lines = jdText.split('\n');
  const skills = new SkillCollector();
  const required = new Set();
  const preferred = new Set();
  let blockClass = 'required';
  let sawRequiredSection = false;
  let sawPreferredSection = false;
  let hasAlternativeRequirements = false;
  // All extraction paths keep the flat result and unread-line diagnostics,
  // while prescore receives only the tokens from the appropriate class.
  const collectorFor = (classification, text = '') => {
    if (classification === 'required' && /\b(?:one of|either)\b/i.test(text)) hasAlternativeRequirements = true;
    return {
      add(skill) {
        skills.add(skill);
        (classification === 'preferred' ? preferred : required).add(skill);
      },
      unreadLines: skills.unreadLines,
    };
  };
  let inRequirementsBlock = false;
  let sawRequirementSection = false;

  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    // Header-classification only, never bullet extraction below: a bolded
    // heading ("**Benefits**") must match these two regexes as if the bold
    // wrapper weren't there, but a bolded SKILL inside a bullet
    // ("- **Docker** and **Kubernetes**") already extracts fine as-is via
    // SKILL_TOKEN_RE, which skips right over `*` since it isn't in the
    // token's character class — stripping there would be a no-op at best
    // (#4273).
    const headerLine = stripBoldMarkers(line);
    // Checked before the requirement test so a heading that satisfies both
    // (e.g. "Why this role") closes the block rather than reopening it.
    if (NON_REQUIREMENT_HEADER_RE.test(headerLine)) {
      inRequirementsBlock = false;
      continue;
    }
    const preferredLine = isPreferredHeader(headerLine);
    const preferredSection = isPreferredSectionHeader(line);
    if (preferredSection || (REQUIREMENT_HEADER_RE.test(headerLine) && !preferredLine)) {
      inRequirementsBlock = true;
      sawRequirementSection = true;
      blockClass = preferredSection ? 'preferred' : 'required';
      if (blockClass === 'preferred') sawPreferredSection = true;
      else sawRequiredSection = true;
      // "Requirements: SQL; dbt; Tableau" puts the whole list on the header
      // line, with no bullets under it. A separator is required so a sentence
      // such as "About you: Curious and kind" is not read as a list.
      // The full-width colon and the CJK separators (、，；) count the same as
      // their ASCII forms: "任职要求：Python、Docker".
      const colon = headerLine.search(/[:：]/);
      let inline = colon === -1 ? '' : headerLine.slice(colon + 1);
      // A qualified heading may carry its list in parentheses instead:
      // "Basic Qualifications (Python and Kubernetes)", full-width included.
      if (!inline && QUALIFIED_REQUIREMENT_HEADER_RE.test(headerLine)) {
        const paren = headerLine.search(/[(（]/);
        if (paren !== -1) inline = headerLine.slice(paren + 1);
      }
      // A qualified heading with no separator ("Technical requirements:
      // Python and Kubernetes") was a requirement line before #6255 made it a
      // heading, so its known skills are kept — vocabulary names only. Every
      // other heading keeps the #5173 rule: a sentence after the colon ("About
      // you: Curious about Kubernetes.") is not a list.
      if (/[;,、，；]/.test(inline)) addSkillTokens(inline, collectorFor(blockClass, inline));
      else if (QUALIFIED_REQUIREMENT_HEADER_RE.test(headerLine)) {
        for (const skill of extractSkills(inline)) collectorFor(blockClass, inline).add(skill);
      }
      continue;
    }
    const bulletMatch = preferredLine ? null : BULLET_LINE_RE.exec(line);
    if (inRequirementsBlock && line.trim() === '') continue;
    if (inRequirementsBlock && !preferredLine && /^#{1,6}\s/.test(line) && !REQUIREMENT_HEADER_RE.test(headerLine)) {
      inRequirementsBlock = false;
    }

    if (!inRequirementsBlock) continue;
    if (bulletMatch) {
      const lineClass = requirementLineClass(bulletMatch[1], blockClass);
      addSkillTokens(bulletMatch[1], collectorFor(lineClass, bulletMatch[1]));
      continue;
    }
    // Text copied from a rendered posting page loses its list markers, so each
    // requirement arrives as a bare line. A bare line with blank lines on both
    // sides is a heading neither regex knows ("Core values"), and it closes the
    // block. A bare line next to other lines is a requirement.
    const isolated = (lines[i - 1] ?? '').trim() === '' && (lines[i + 1] ?? '').trim() === '';
    if (isolated && !preferredLine) {
      inRequirementsBlock = false;
      continue;
    }
    // A bare line is a sentence, so its first word is capitalized as grammar
    // ("Possess a curiosity"). Drop it unless the vocabulary knows it as a skill.
    const opener = /^\s*([A-Z][a-z]+)\s+[a-z]/.exec(line);
    const unknownOpener = opener && extractSkills(opener[1]).size === 0;
    addSkillTokens(unknownOpener ? line.slice(opener[0].length - 1) : line, collectorFor(requirementLineClass(line, blockClass), line));
  }
  return {
    skills: [...skills], sawRequirementSection, unreadLines: skills.unreadLines,
    required: [...required], preferred: [...preferred], sawRequiredSection, sawPreferredSection, hasAlternativeRequirements,
  };
}

// CareerOS: a capitalized word alone is not evidence of a skill.
const EXTRA_SKILLS = new Set(('git excel jira figma tableau powerbi pandas numpy scipy sklearn pytorch ' +
  'docker gitlab github redis ansible pytest jupyter linux outlook wordnet snowflake dbt ' +
  'airflow sqlite mysql golang typescript postman graphql rest grpc html css ' +
  'english german polish french spanish ukrainian russian japanese italian chinese portuguese').split(' '));
function addSkillTokens(text, skills) {
  // Known multi-word skills first, each blanked out so the single-word pass
  // below cannot also split it into fragments. Both passes are then added in
  // the order the JD wrote them.
  const found = [];
  let rest = text;
  for (const m of text.matchAll(SKILL_PATTERN)) {
    if (!isPhraseMatch(m[0])) continue;
    found.push({ index: m.index, token: m[0] });
    rest = rest.slice(0, m.index) + ' '.repeat(m[0].length) + rest.slice(m.index + m[0].length);
  }

  let m;
  SKILL_TOKEN_RE.lastIndex = 0;
  while ((m = SKILL_TOKEN_RE.exec(rest)) !== null) {
    const token = m[1].trim();
    if (!STOPWORDS.has(token.toLowerCase()) && token.length > 1 &&
        (extractSkills(token).size || EXTRA_SKILLS.has(token.toLowerCase()))) {
      found.push({ index: m.index, token });
    }
  }
  for (const { token } of found.sort((a, b) => a.index - b.index)) skills.add(token);

  if (skills.unreadLines) {
    const hanLeft = (rest.replace(SKILL_TOKEN_RE, ' ').match(HAN_RE) || []).length;
    if (hanLeft >= UNREAD_HAN_MIN) skills.unreadLines.push(text.trim());
  }
}

/**
 * The same extraction, split by whether the header that opened the block asked
 * for a MUST-have or a NICE-to-have.
 *
 * Added for prescore.mjs, which computes a coverage RATIO and therefore cannot
 * use the flat list: a posting with two must-haves and eight nice-to-haves
 * would score 20% on a perfect must-have match. extractJdSkills() above is
 * unchanged: its own question is the same for both classes.
 *
 * A token named under both classes appears in both arrays; a caller scoring
 * required coverage should read `required` and ignore the overlap.
 *
 * @param {string} jdText
 * @returns {{required: string[], preferred: string[], sawRequired: boolean, sawPreferred: boolean, hasAlternativeRequirements: boolean}}
 */
function extractJdSkillsByClass(jdText) {
  const scan = scanJd(jdText);
  return {
    required: scan.required,
    preferred: scan.preferred,
    sawRequired: scan.sawRequiredSection,
    sawPreferred: scan.sawPreferredSection,
    hasAlternativeRequirements: scan.hasAlternativeRequirements,
  };
}

// ── Word-boundary text matching (same technique as Resume-Matcher's
//    _skill_mentioned_in_text — prevents "Java" matching inside "JavaScript") ──

/**
 * Word-boundary, case-insensitive check for whether a skill token appears in text.
 * @param {string} skill
 * @param {string} text
 * @returns {boolean}
 */
function skillMentionedInText(skill, text) {
  const escaped = skill.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  const re = new RegExp(`(?<![\\w])${escaped}(?![\\w])`, 'i');
  return re.test(text);
}

// ── Skills-section split ─────────────────────────────────────────────
//
// Line-scan instead of a single regex: JS regex has no `\Z`-style
// end-of-string anchor (unlike Python, where this pattern was designed),
// so a lookahead built on `\Z` either fails to match a trailing Skills
// section at all or matches a literal "Z" character later in the text.
// Scanning line-by-line for the next heading avoids the anchor entirely.

const ANY_HEADING_RE = /^#{1,6}\s/;

// Which headings open a named skills section (#4879). The heading is read
// through lib/cv-markdown.mjs first, so `## **[Skills]{.smallcaps}**` counts.
// "Skills" or "Competencies" anywhere in the heading counts at any level
// ("Technical Skills", "Core Competencies", the title build-cv-html.mjs
// renders for the competency grid). "Tools" / "Technologies" / "Tech Stack" only count on a
// level-1 or level-2 heading: at level 3 they would also match an employer
// such as "### Acme Technologies — Remote" and promote that job's prose into
// named skills.
//
// The Spanish words are the ones a Spanish cv.md actually uses: "Aptitudes y
// Habilidades" and "Competencias Técnicas". Without them a Spanish cv.md had
// no named-skills section at all, so every skill it listed was reported as a
// gap — the check's own "already in Skills section" bucket stayed empty.
//
// The Chinese words are the ones generate-pdf.mjs's SECTION_ALIASES maps to
// `skills`, in both scripts: 技能 (also inside 专业技能), 专长, 技术能力 and
// 技术栈. They sit outside the `\b` group because a word boundary does not
// exist between two Han characters, so `\b技能\b` never matches 专业技能.
// Because they match inside a longer name, they count at any level except on
// an entry heading (`### 技能培训有限公司 — 上海`, the `### Company — Location`
// shape parseCompanyHeading() reads), so that job's bullets stay resume prose.
// Under a level-2 skills section the same shape is a sub-heading
// (`### 专业技能 — 后端`) and still counts.
const SKILLS_WORD_RE = /\b(?:skills|competenc(?:y|ies)|aptitudes|habilidades|competencias)\b/i;
const TOOLS_WORD_RE = /\b(?:tools|technologies|tech\s+stack)\b/i;
const ZH_SKILLS_WORD_RE = /技能|专长|專長|技术能力|技術能力|技术栈|技術棧/;
// The Polish, Portuguese and Italian skills and competencies names, the ones
// SECTION_ALIASES maps for modes/pl, modes/pt and modes/it: Umiejętności,
// Kompetencje, Competências, Conhecimentos Técnicos, Competenze, Conoscenze
// tecniche, Capacità tecniche. `\b` only knows ASCII letters, so it cannot end
// a word such as "capacità"; Unicode lookarounds bound these instead. Like the
// Chinese words, they do not count on an entry heading ("### Competenze S.r.l.
// — Milano"), only under a skills section or on a heading that is not an
// entry, so an employer named after one keeps its bullets in resume prose.
const PL_PT_IT_SKILLS_WORD_RE = /(?<![\p{L}\p{N}])(?:umiej[ęe]tno[śs]ci|kompetencje|compet[êe]ncias|conhecimentos\s+t[ée]cnicos|competenze|conoscenze\s+tecniche|capacit[àa]\s+tecniche)(?![\p{L}\p{N}])/iu;
// Every other language reads the section-title table itself: a heading the
// PDF build maps to `skills` (Kenntnisse, Compétences techniques,
// Vaardigheden, スキル, 기술 스택, Навыки…) is a skills heading here too, on the
// same terms as the words above. The title must match an entry whole, so this
// adds no match inside a longer heading.
const TOP_HEADING_RE = /^#{1,2}(?!#)\s*\S/;

/**
 * @param {string} line
 * @param {boolean} [underSkillsSection] the enclosing level-1/2 heading is a skills heading
 */
function isSkillsHeading(line, underSkillsSection = false) {
  // `\s*` rather than `\s+` keeps the historical `#Skills` (no space) form.
  const m = String(line).match(/^(#{1,6})(?!#)\s*(.+?)\s*$/);
  if (!m) return false;
  // NFC, so a heading written with combining accents ("Compete\u0302ncias")
  // reads as the precomposed word the patterns spell.
  const text = toPlainText(normalizePandocLine(m[2]).replace(/\s*\{[^}]*\}\s*$/, '')).normalize('NFC');
  if (SKILLS_WORD_RE.test(text) || (m[1].length <= 2 && TOOLS_WORD_RE.test(text))) return true;
  return (ZH_SKILLS_WORD_RE.test(text) || PL_PT_IT_SKILLS_WORD_RE.test(text) || aliasSectionKey(text) === 'skills')
    && (underSkillsSection || !parseCompanyHeading(normalizePandocLine(line)));
}

/**
 * Split cv.md into its named skills sections (if any) and the remaining
 * prose, without relying on a Python-style end-of-string regex anchor. Every
 * skills heading contributes its section, up to the next heading of any
 * level, so a CV with both "## Core Skills" and "## Technical Platforms &
 * Tools" counts both.
 * @param {string} cvText
 * @returns {{namedSkillsText: string, proseText: string}}
 */
function splitSkillsSection(cvText) {
  const named = [];
  const prose = [];
  let inSkills = false;
  let underSkillsSection = false;
  for (const line of cvText.split('\n')) {
    const skillsHeading = isSkillsHeading(line, underSkillsSection);
    if (TOP_HEADING_RE.test(line)) underSkillsSection = skillsHeading;
    if (skillsHeading || ANY_HEADING_RE.test(line)) {
      inSkills = skillsHeading;
      // A skills heading itself belongs to neither side.
      if (!skillsHeading) prose.push(line);
      continue;
    }
    (inSkills ? named : prose).push(line);
  }
  return { namedSkillsText: named.join('\n'), proseText: prose.join('\n') };
}

// ── Classification ───────────────────────────────────────────────────

/**
 * Classify each JD skill against cv.md into existing / supportedByResume / gap.
 * @param {string[]} jdSkills
 * @param {string} cvText
 * @returns {{existing: string[], supportedByResume: string[], gap: string[]}}
 */
function classifySkillGaps(jdSkills, cvText) {
  // Only what a reader of the CV sees is evidence: a link's text, not its target,
  // the rule verify-cv-facts.mjs applies (#6606). "[infrastructure modules](
  // https://github.com/jane/terraform-modules)" says nothing about Terraform, but
  // its URL put Terraform in supportedByResume, which modes/pdf.md offers to the
  // tailored CV's Skills section.
  const { namedSkillsText, proseText } = splitSkillsSection(collapseMarkdownLinks(cvText));

  // Canonical skill sets present in each CV region. Folding BOTH the JD token
  // and the CV text through skill-extract.mjs's canonicalize() is what closes
  // the alias gap this file was reported for (#1896): a CV that writes "k8s"
  // and a JD that says "Kubernetes" resolve to the same canonical name instead
  // of being reported as a false gap. This is the shared tokenizer upskill.mjs
  // already promised — three parallel copies used to disagree.
  const namedCanon = extractSkills(namedSkillsText);
  const proseCanon = extractSkills(proseText);

  const existing = [];
  const supportedByResume = [];
  const gap = [];

  for (const skill of jdSkills) {
    const canon = canonicalize(skill);
    // "Known" = skill-extract reads this token as its own canonical skill. For
    // known skills the canonical-set lookup is authoritative and alias-safe.
    // Unknown/free tokens canonicalize to themselves and fall through to the
    // word-boundary heuristic below, which is byte-for-byte the prior behavior
    // — jd-skill-gap keeps its own heuristics for free tokens (#1896 answer 2).
    // A known skill must not reach that heuristic: it matches the JD's spelling
    // anywhere, including the prose skill-extract declines to count ("go the
    // extra mile", "a safe environment", "Fine-tuning the funnel"). Containing
    // a skill is not being one: "React.js" extracts as React, never as itself,
    // so it stays a free token and the heuristic still finds it in a CV.
    const known = extractSkills(skill).has(canon);

    if (known && namedCanon.has(canon)) {
      existing.push(skill);
    } else if (known && proseCanon.has(canon)) {
      supportedByResume.push(skill);
    } else if (!known && skillMentionedInText(skill, namedSkillsText)) {
      existing.push(skill);
    } else if (!known && skillMentionedInText(skill, proseText)) {
      supportedByResume.push(skill);
    } else {
      gap.push(skill);
    }
  }

  return { existing, supportedByResume, gap };
}

// ── CLI ──────────────────────────────────────────────────────────────

const args = process.argv.slice(2);
args.includes('--summary');
args.includes('--self-test');
args.find(a => !a.startsWith('--'));

// @ts-check
// Shared free-text salary parsing: one reading of an amount or range string
// ("80-90k", "$123,684—$254,644 USD", "45.000,00") for every caller that turns
// written compensation into numbers — salary-gap.mjs's observation log and the
// providers whose payload carries salary only as free text. Files prefixed
// with _ are never loaded as providers (see _registry.mjs).

/**
 * Rewrite a number's separators into a form parseFloat reads correctly.
 *
 * Both separators mean different things in different markets: Spain, Germany,
 * Italy, the Netherlands and Brazil group thousands with a period ("35.000" is
 * 35000) and write cents after a comma ("45.000,00" is 45000), the US and UK
 * the other way round. Which separator means what has to be decided BEFORE
 * either is touched — deleting every comma first turns "45.000,00" into
 * "45.00000", which reads as 45.
 *
 * @param {string} numStr - The numeric run, currency already stripped.
 * @returns {string} The same number with `.` as its only separator.
 */
function canonicalizeSeparators(numStr) {
  const lastComma = numStr.lastIndexOf(',');
  const lastDot = numStr.lastIndexOf('.');

  // Both present: the LAST one is the decimal separator and the other is
  // grouping. True in both conventions, which is what makes it decidable —
  // "45.000,00" and "123,684.50" are the same shape written two ways, and
  // nothing else has to be guessed.
  if (lastComma !== -1 && lastDot !== -1) {
    const decimal = lastComma > lastDot ? ',' : '.';
    const grouping = decimal === ',' ? '.' : ',';
    return numStr.split(grouping).join('').replace(decimal, '.');
  }

  // Only one separator, so its role is genuinely ambiguous and is inferred
  // from what follows it: exactly three digits and not a fourth reads as
  // grouping ("35.000", "123,684"), anything else as a decimal point ("82.5",
  // "45000,50").
  //
  // A three-place decimal ("1.250") stays ambiguous without knowing the
  // document's locale; reading it as grouped remains the safer default for a
  // salary field, in both directions.
  const sep = lastComma !== -1 ? ',' : lastDot !== -1 ? '.' : null;
  if (sep === null) return numStr;
  const grouped = new RegExp(`(\\d)\\${sep}(?=\\d{3}(?!\\d))`, 'g');
  return numStr.replace(grouped, '$1').replace(sep, '.');
}

const ISO_4217_CODES = new Set(Intl.supportedValuesOf('currency'));

/**
 * Canonical ISO-4217 currency code for a token (mapping RMB to CNY), or null.
 *
 * @param {unknown} token
 * @returns {string | null}
 */
function canonicalCurrencyCode(token) {
  const upper = String(token ?? '').toUpperCase();
  if (upper === 'RMB') return 'CNY';
  return ISO_4217_CODES.has(upper) ? upper : null;
}

// Chinese spellings: 万/萬 (x10,000), "N薪" (months of pay per year), the
// 年薪 / 月薪 period words, 税前 (gross) and the 人民币 / 元 currency words.
const ZH_HINT_RE = /[万萬薪元]|人民币|人民幣|[税稅][前后後]|[\/／]\s*[年月]|每[年月]/;
const ZH_MONTHS_RE = /[\s·•*×xX,]*(\d+)\s*薪/g;
const ZH_ANNUAL_RE = /年薪|\/\s*年|每年/;
const ZH_MONTHLY_RE = /月薪|\/\s*月|每月/;
const ZH_UNIT = /** @type {Record<string, number>} */ ({ k: 1000, K: 1000, 万: 10000, 萬: 10000 });

/**
 * The one "N薪" month count a text states, undefined when it states none, NaN
 * when it states two different ones.
 *
 * @param {string} text
 * @returns {number | undefined}
 */
function zhMonthCount(text) {
  const counts = new Set([...text.matchAll(ZH_MONTHS_RE)].map((m) => Number(m[1])));
  if (counts.size > 1) return NaN;
  return counts.size === 1 ? [...counts][0] : undefined;
}

/**
 * parseAmount() for a string written the Chinese way ("25-40K·15薪",
 * "年薪 60-80 万人民币"). The result is always an annual figure: a 年薪 amount
 * is taken as written, and an amount with a month count is that count of
 * monthly pay ("25-40K·15薪" is 375,000-600,000). A monthly amount with no
 * month count stays unparseable, for the reason parseAmount() gives for "per
 * month": the multiplier is not in the string. So does 税后 (net pay), and so
 * does anything with words left over once the known tokens are removed
 * ("35k 起", "50 万用户").
 *
 * A parenthetical is a note, not part of the figure: it is read for the
 * period words, and for a month count when the text outside it states none
 * ("25-40K（15薪）").
 *
 * @param {string} raw
 * @returns {{min: number, max: number, mid: number} | null}
 */
function parseChineseAmount(raw) {
  const text = raw.normalize('NFKC');
  if (/[税稅][后後]/.test(text)) return null;
  const notes = [...text.matchAll(/\(([^()]*)\)/g)].map((m) => m[1]).join(' ');
  let s = text.replace(/\([^()]*\)/g, ' ');

  const months = zhMonthCount(s) ?? zhMonthCount(notes);
  // A count outside 12-24 ("0薪", "3薪") is not months of pay per year.
  if (months !== undefined && !(months >= 12 && months <= 24)) return null;
  // The period words count wherever they stand: "25-40K（月薪）" is monthly.
  const annual = ZH_ANNUAL_RE.test(text);
  const monthly = ZH_MONTHLY_RE.test(text);
  if (annual && monthly) return null;
  if (monthly && months === undefined) return null;

  s = s
    .replace(ZH_MONTHS_RE, ' ')
    .replace(/年薪|月薪|[税稅]前|每[年月]|\/\s*[年月]/g, ' ')
    .replace(/人民[币幣]|[€$£¥元]/g, ' ')
    .replace(/(?<![A-Za-z])([A-Z]{3}|rmb|cny)(?![A-Za-z])/g, (token, code) => (canonicalCurrencyCode(code) ? ' ' : token))
    .replace(/\s+/g, ' ')
    .trim();

  const bounds = s.match(/^(\d[\d.,]*)\s*([kK万萬])?(?:\s*(?:[-–—~]|至|到)\s*(\d[\d.,]*)\s*([kK万萬])?)?$/);
  if (!bounds) return null;
  const toNum = (numStr, unit) => {
    // "2.5万" is a decimal, never period-grouped thousands.
    const n = /[万萬]/.test(unit ?? '')
      ? (/^\d+(?:\.\d+)?$/.test(numStr) ? parseFloat(numStr) : NaN)
      : parseFloat(canonicalizeSeparators(numStr));
    return Number.isNaN(n) ? null : n * (unit ? ZH_UNIT[unit] : 1);
  };
  const lo = toNum(bounds[1], bounds[2] || bounds[4]); // "60-80 万": 万 applies to both
  const hi = bounds[3] === undefined ? lo : toNum(bounds[3], bounds[4] || bounds[2]);
  if (lo === null || hi === null) return null;
  const factor = annual ? 1 : months ?? 1;
  const min = Math.min(lo, hi) * factor, max = Math.max(lo, hi) * factor;
  return { min, max, mid: (min + max) / 2 };
}

/**
 * Parse a written amount or range into numbers. Annual suffixes and currency
 * tokens are stripped, never interpreted: the currency is the caller's to
 * read, and a non-annual period ("/hr", "per month") leaves the string
 * unparseable, so it returns null rather than a figure in the wrong unit.
 * Chinese spellings are read by parseChineseAmount() above.
 *
 * @param {unknown} raw
 * @returns {{min: number, max: number, mid: number} | null}
 */
function parseAmount(raw) {
  let s = String(raw ?? '').trim();
  if (!s || s === '?' || s === '-' || /^(n\/?a|null)$/i.test(s)) return null;
  if (ZH_HINT_RE.test(s)) return parseChineseAmount(s);
  // Decided on the whole string, before any label, bullet suffix or note is
  // cut away: "Monthly salary: 5,000 USD" and "5,000 USD • per month" lose
  // their period with the text around the number, and would read as annual.
  const period = compensationPeriod(s);
  if (period && period !== 'annual') return null;
  // Strings copied verbatim from a JD carry a leading label ("Annual Salary
  // Range: $165,000 - $190,000") and a trailing bullet suffix ("$204.4K -
  // $352K • Offers Equity"). Both are dropped before anything below reads the
  // number, so the separator logic only ever sees the amount itself. Only a
  // colon BEFORE the first digit is a label: one after it belongs to a note
  // ("$150,000 (note: negotiable)"), and cutting there would drop the amount.
  const firstDigit = s.search(/\d/);
  const labelColon = firstDigit === -1 ? -1 : s.lastIndexOf(':', firstDigit);
  if (labelColon !== -1) s = s.slice(labelColon + 1).trim();
  s = s.split('•')[0].trim();
  // A bracketed magnitude ("80–100 USD (in thousands)") scales the figure, so
  // it is read before the note strip below, which would drop it and leave
  // thousands read as units.
  let scale = 1;
  const magnitude = s.match(/\s*\(\s*(?:in\s+)?(thousands?|k|millions?|mm|mn)(?:\s+[A-Za-z]{3})?\s*\)\s*$/i);
  if (magnitude) {
    scale = /^(?:thousands?|k)$/i.test(magnitude[1]) ? 1000 : 1_000_000;
    s = s.slice(0, magnitude.index).trim();
  }
  // A trailing parenthetical with no digits is a note ("(note: negotiable)",
  // "(Spain)"), never part of the figure.
  s = s.replace(/\s*\([^()\d]*\)\s*$/, '').trim();
  // Keep period recognition separate from amount parsing, but allow an explicit
  // annual suffix to coexist with the numeric value.
  // It may appear on either side of a trailing currency token ("60k CAD per
  // year" or "60k per year CAD"), so strip annual/currency/annual in that
  // order. Other periods remain unparseable because callers must annualize them
  // from the JD's own inputs before treating them as annual gross.
  const stripAnnual = (value) => value.replace(/\s*(?:\/\s*(?:year|yr)|per\s+(?:year|annum)|annual(?:ly)?|yearly)\s*$/i, '').trim();
  s = stripAnnual(s);
  // Nordic spellings (#6620): a "kr"/"kr." marker or an upper-case ISO code in
  // front of a bound ("kr 1.100.000 – 1.400.000", "NOK 2 000 000-2 600 000"),
  // a trailing "kr" ("650 000 kr"), the ",-" that ends a whole-kroner amount
  // ("650 000,-"), and a space as the thousands separator. Only a single space
  // (or a no-break / thin space) followed by exactly three digits and no fourth
  // is grouping, so "80 - 90k" and other spaced ranges keep their meaning.
  s = s
    .replace(/(^|[\s–—-])(?:([Kk][Rr]\.?)|([A-Z]{3}))\s*(?=\d)/g, (token, lead, kr, code) => (kr || canonicalCurrencyCode(code) ? lead : token))
    .replace(/\s*[Kk][Rr]\.?$/, '')
    .replace(/,-(?=\s|$|[–—-])/g, '')
    .replace(/(\d)[    ](?=\d{3}(?!\d))/g, '$1')
    .trim();
  // Strip currency symbols anywhere (US pay-transparency ranges often repeat the
  // symbol on both bounds: "$123,684—$254,644 USD") and a trailing ISO-4217
  // code (any case — "450k SEK", "80-90k eur"). Only a real code is stripped:
  // any three letters would turn "100k tax" into 100k, a qualifier read as
  // salary data. RMB is not an ISO code but is the usual spelling of CNY, so
  // it counts. A three-letter token also never eats the lone "k" magnitude
  // suffix ("80k").
  s = s.replace(/[€$£¥]/g, '')
    .replace(/\s*([A-Za-z]{3})\s*$/, (token, code) => (canonicalCurrencyCode(code) ? '' : token))
    .trim();
  s = stripAnnual(s);
  const toNum = (numStr, kFlag) => {
    const n = parseFloat(canonicalizeSeparators(numStr));
    // "80k (in thousands)" names two magnitudes; neither reading is safe.
    if (Number.isNaN(n) || (kFlag && scale !== 1)) return null;
    return n * (kFlag ? 1000 : scale);
  };
  const range = s.match(/^([\d.,]+)\s*(k)?\s*[-–—]\s*([\d.,]+)\s*(k)?$/i);
  if (range) {
    const lo = toNum(range[1], range[2] || range[4]); // "80-90k": k applies to both
    const hi = toNum(range[3], range[4] || range[2]);
    if (lo === null || hi === null) return null;
    const min = Math.min(lo, hi), max = Math.max(lo, hi);
    return { min, max, mid: (min + max) / 2 };
  }
  const single = s.match(/^([\d.,]+)\s*(k)?$/i);
  if (single) {
    const v = toNum(single[1], single[2]);
    return v === null ? null : { min: v, max: v, mid: v };
  }
  return null;
}

/**
 * The pay period a compensation string names, or null when it names none.
 *
 * @param {unknown} raw
 * @returns {'annual' | 'monthly' | 'weekly' | 'daily' | 'hourly' | null}
 */
function compensationPeriod(raw) {
  const value = String(raw ?? '');
  // Chinese: 年薪 is annual, and so is an amount with an "N薪" month count,
  // because parseAmount() annualizes it. 月薪 alone is monthly.
  const zh = value.normalize('NFKC');
  if (ZH_ANNUAL_RE.test(zh) || /\d\s*薪/.test(zh)) return 'annual';
  if (ZH_MONTHLY_RE.test(zh)) return 'monthly';
  if (/(?:\/\s*(?:year|yr)\b|\bper\s+(?:year|annum)\b|\bannual(?:ly)?\b|\byearly\b)/i.test(value)) return 'annual';
  if (/(?:\/\s*(?:month|mo)\b|\bper\s+month\b|\bmonthly\b)/i.test(value)) return 'monthly';
  if (/(?:\/\s*(?:week|wk)\b|\bper\s+week\b|\bweekly\b)/i.test(value)) return 'weekly';
  if (/(?:\/\s*day\b|\bper\s+day\b|\bdaily\b)/i.test(value)) return 'daily';
  if (/(?:\/\s*(?:hour|hr)\b|\bper\s+hour\b|\bhourly\b)/i.test(value)) return 'hourly';
  return null;
}

// Symbols that name exactly one currency. `$` does not (USD, CAD, AUD…).
const CURRENCY_SYMBOLS = /** @type {Record<string, string>} */ ({ '€': 'EUR', '£': 'GBP' });
const CURRENCY_CODE_RE = /(?<![A-Za-z])[A-Z]{3}(?![A-Za-z])/g;

/**
 * The currency a compensation string names: its one upper-case three-letter
 * code ("USD"), else its one unambiguous symbol (€, £). `undefined` when it
 * names none, a bare `$` included, so the caller may fall back to another
 * source; `''` when it names more than one, so no fallback overrides the text.
 *
 * @param {unknown} raw
 * @returns {string | undefined}
 */
function compensationCurrency(raw) {
  const text = String(raw ?? '');
  const codes = new Set((text.match(CURRENCY_CODE_RE) || []).map(canonicalCurrencyCode).filter(Boolean));
  const symbols = new Set([...text].map((c) => CURRENCY_SYMBOLS[c]).filter(Boolean));
  if (codes.size === 1) return [...codes][0];
  if (codes.size === 0 && symbols.size === 1) return [...symbols][0];
  if (codes.size === 0 && symbols.size === 0) return undefined;
  return '';
}

/**
 * role-matcher.mjs - Shared fuzzy role-title matching for tracker scripts.
 *
 * Both `merge-tracker.mjs` and `dedup-tracker.mjs` decide whether two
 * same-company tracker rows describe the same opening. Keeping this logic in
 * one module prevents the merge path from preserving rows that the later dedup
 * path would silently delete with weaker matching rules.
 */


// Tokens that almost every role shares must not count as strong matching
// signal. This set covers seniority, work mode, contract shape, locations, and
// other words that frequently appear in titles without identifying the opening.
const ROLE_STOPWORDS = new Set([
  // seniority / level
  'junior', 'mid', 'middle', 'senior', 'staff', 'principal', 'lead', 'head',
  'chief', 'associate', 'intern', 'entry', 'level',
  // contract / mode
  'remote', 'hybrid', 'onsite', 'contract', 'contractor', 'freelance',
  'fulltime', 'parttime', 'permanent', 'temporary', 'intern', 'internship',
  // generic job words
  'role', 'position', 'opportunity', 'team', 'based',
  // reposting/tracking annotations — meta noise, never part of the job itself
  'repost', 'reposted', 'relisted',
  // very common locations
  'bangalore', 'bengaluru', 'mumbai', 'delhi', 'hyderabad', 'pune', 'chennai',
  'london', 'berlin', 'paris', 'madrid', 'barcelona', 'amsterdam', 'dublin',
  'york', 'francisco', 'seattle', 'boston', 'austin', 'chicago', 'toronto',
  'tokyo', 'singapore', 'sydney', 'melbourne', 'lisbon', 'warsaw',
  // regions / countries
  'europe', 'emea', 'apac', 'latam', 'americas', 'india', 'spain', 'germany',
  'france', 'italy', 'canada', 'brazil', 'mexico', 'japan',
  // prepositions leaking through the length filter
  'with', 'from', 'into', 'over', 'this', 'that',
]);

// Generic role-level descriptors. Two titles whose only overlap is in this set
// are not the same opening; they are merely written at the same role altitude.
const BASELINE_TOKENS = new Set([
  'software', 'engineer', 'developer', 'manager', 'architect',
  'analyst', 'designer', 'consultant', 'specialist',
  'platform', 'systems', 'services',
  'backend', 'frontend', 'full', 'stack', 'fullstack',
  // 'product' alone cannot identify an opening: "Product Manager - Marketplace"
  // and "Product Manager - AI" must stay separate applications ("ai" is dropped
  // by the tokenizer, leaving only [product, manager] to match on).
  'product',
]);

/**
 * Lowercase a title and fold accented Latin letters onto their ASCII base.
 *
 * Every rule below matches against ASCII vocabulary, so an accent used to act
 * as a word separator rather than a letter: "Sênior" became ["s", "nior"],
 * leaving a phantom "nior" token that no stopword list covers. Folding first
 * keeps the accented spelling in the same vocabulary as the plain one.
 *
 * Only accents that NFD decomposes are folded. Letters with no canonical
 * decomposition (ø, ł, ß, đ) still reach the ASCII filter unchanged, exactly
 * as before.
 *
 * `\p{Mn}` (nonspacing mark), not `\p{Diacritic}`: the latter also matches
 * standalone characters such as "·", "^" and "`", which are separators in a
 * title. Deleting those would glue neighbouring words into one token.
 *
 * @param {unknown} value - Raw title, possibly not a string.
 * @returns {string} Lowercased, accent-folded text.
 */
function normalizeTitle(value) {
  const text = typeof value === 'string' ? value : String(value ?? '');
  return text
    .toLowerCase()
    .normalize('NFD')
    // Only marks sitting on an ASCII Latin base, the whole run of them ("ế"
    // decomposes to e + two marks). Stripping EVERY \p{Mn} also
    // reached marks that carry meaning in other scripts: Devanagari matras
    // (कंपनी and कपनी became one token), Cyrillic breve (Йогурт -> иогурт) and
    // Japanese dakuten (バックエンド -> ハックエント, voiced kana folded onto
    // unvoiced). Latin accent-folding — the reason this function exists, per
    // the Sênior case — is unchanged, because those marks always follow an
    // ASCII base once the title is lowercased.
    .replace(/(?<=[a-z])\p{Mn}+/gu, '')
    .normalize('NFC');
}

// ── Weights and threshold ────────────────────────────────────────────
//
// The four weights sum to 1.0, so a perfect posting scores 5.0 and the
// all-unknown posting scores 4.0. They are literal constants and are NOT
// renormalized at runtime: renormalizing would quietly absorb an edit to comp's
// weight, which is the one number the weight inequality depends on.
// tests/prescore.test.mjs pins both the sum and that inequality.
const WEIGHTS = Object.freeze({
  title: 0.35,
  requirements: 0.35,
  domain: 0.10,
  comp: 0.20,
});

/**
 * Default gate threshold, borrowed from the band this repo already uses.
 *
 * `modes/_brief.template.md`'s Quick Scoring Guide and the two-pass triage gate
 * in `config/profile.example.yml` agree on one boundary: a score below 3.0 is
 * the FAIL band, "does not clear the bar — filtered", and it is the only band
 * filtered silently (3.0 up to the triage threshold is MARGINAL and is shown to
 * the user). The pre-score uses the same numeric boundary without assuming
 * agreement with triage's
 * separate evaluation. Scores are rounded to 0.1 before comparison.
 *
 * RFC #494 proposed 4.0. That was written for a scale where a missing signal is
 * neutral. Here four unknown signals total 4.0 and proceed at a 4.0 gate;
 * a missing salary alone is not negative evidence.
 */
const DEFAULT_THRESHOLD = 3.0;

/** The score every signal takes when it has no evidence to work with. */
const UNKNOWN_SCORE = 4;

/**
 * Tie-break order for `dominantNegative` when two signals lose the same
 * weighted score. Fixed and explicit so the reason a posting was skipped is
 * reproducible: title and requirements share a weight, so `title: 1` and
 * `requirements: 1` both lose exactly 1.4 and the winner cannot be left to
 * object key order.
 */
const SIGNAL_PRIORITY = Object.freeze(['title', 'requirements', 'domain', 'comp']);

/** Score rounding: one decimal, half away from zero, same as triage. */
const roundScore = (n) => Math.round(n * 10) / 10;

/**
 * Dash-like Unicode characters (figure dash, en dash, em dash, horizontal bar)
 * normalized to a plain hyphen. Every evidence string interpolates untrusted JD
 * or profile text (a title, a comp range, a target-role name), and real job
 * titles routinely carry one ("Software Engineer — Backend"), so the "no
 * em-dashes anywhere" promise `summaryLine` makes has to be enforced here.
 */
const DASH_RE = /[\u2012-\u2015]/g;

/** Collapse text to one field-safe line (the discard log is TSV; JDs are untrusted). */
function sanitizeField(text) {
  return String(text ?? '').replace(DASH_RE, '-').replace(/[\t\r\n]+/g, ' ').replace(/\s{2,}/g, ' ').trim();
}

// ── Role-title normalization ─────────────────────────────────────────

/**
 * Alias table, applied as ordered phrase rewrites so both spellings of one
 * concept land on the same tokens.
 *
 * Deliberately NOT `canonicalize()` from skill-extract.mjs: that maps SKILL
 * tokens ("k8s" -> "Kubernetes") and knows nothing about title vocabulary, and
 * running a title through it would silently rewrite words that mean something
 * else in a job title.
 *
 * Direction matters and is chosen per concept. "swe" expands to "software
 * engineer" because both halves are `GENERIC_TITLE_NOUNS` (defined below, near
 * `scoreTitle`) and must stay generic: the shared-token tier would otherwise
 * treat "swe" as a discriminating overlap. "machine learning" contracts to
 * "ml" for the mirror reason: it IS discriminating, and one token is easier to
 * match than two.
 *
 * Longest phrases first; each rewrite runs once over the space-joined tokens.
 */
const TITLE_ALIASES = Object.freeze([
  ['site reliability', 'sre'],
  ['artificial intelligence', 'ai'],
  ['machine learning', 'ml'],
  // After the two above, so "machine learning ops" has already become "ml ops".
  ['ml ops', 'mlops'],
  ['back end', 'backend'],
  ['front end', 'frontend'],
  ['full stack', 'fullstack'],
  ['dev ops', 'devops'],
  ['swe', 'software engineer'],
]);

/**
 * Function words that survive `ROLE_STOPWORDS` because they are not job
 * vocabulary at all. "Head of Data" and "Director of Sales" share "of", and
 * without this a shared "of" would read as role overlap.
 */
const FUNCTION_WORDS = new Set(['of', 'in', 'on', 'at', 'to', 'for', 'and', 'the', 'a', 'an', 'or', 'with', 'per', 'via']);

/**
 * Fold a value for comparison against ANOTHER arbitrary display string: a JD
 * title against a target role, a scraped company heading against `--company`.
 *
 * Neither side is known to be ASCII the way a hostname or an ATS slug is, so
 * this is not `asciiFold` (lib/ascii-fold.mjs), which deletes every letter
 * outside Latin script: under it a Cyrillic title folds to `''`, and a title
 * that mixes a non-Latin occupation with one Latin token ("Врач AI", "Инженер
 * AI") folds to just that token, so two different occupations compare as
 * identical. `normalizeTitle` from role-matcher.mjs is the fold this repo
 * already uses for title-against-title comparison: lowercase, Latin accents
 * stripped, every other script kept whole (including the combining marks that
 * carry meaning in Devanagari or kana). This adds only the separator collapse,
 * so `/`, `&`, `,` and `-` all become one space; marks are not separators.
 *
 * @param {string} value
 * @returns {string} Non-empty only when `value` has letter or digit content.
 */
function foldForCompare(value) {
  return normalizeTitle(value).replace(/[^\p{L}\p{M}\p{N}]+/gu, ' ').trim();
}

/**
 * Normalize a role title into a comparable phrase and its content tokens.
 *
 * Fold, expand the alias table, then drop seniority / mode / location noise.
 * `text` is space-padded so `includes` is a word-boundary test: " ml engineer "
 * never matches inside "engineering".
 *
 * Reuses `ROLE_STOPWORDS` from role-matcher.mjs, the vocabulary this repo
 * already curates for seniority/mode/location noise, but NOT `roleTokens()`
 * itself, whose `length > 3` filter is calibrated for tracker dedup, where a
 * short token like "ai" or "ml" caused false merges. Here those two are the
 * most discriminating tokens a target role can carry. Nor `BASELINE_TOKENS`
 * as-is: see `GENERIC_TITLE_NOUNS`, near `scoreTitle`.
 *
 * @param {string} title
 * @returns {{text: string, tokens: string[]}} `text` is padded with single
 *   spaces; `tokens` excludes stopwords and function words.
 */
function normalizeRoleTitle(title) {
  let text = foldForCompare(title);
  if (!text) return { text: '', tokens: [] };

  for (const [from, to] of TITLE_ALIASES) {
    text = ` ${text} `.split(` ${from} `).join(` ${to} `).trim();
  }

  const tokens = text
    .split(' ')
    .filter((w) => w.length >= 2 && !ROLE_STOPWORDS.has(w) && !FUNCTION_WORDS.has(w));

  return { text: ` ${text} `, tokens };
}

// ── Title detection ──────────────────────────────────────────────────

// A labelled title line, which is what the scraped-JD captures in `jds/` and
// most ATS text exports carry. Checked before the markdown heading because a
// capture often opens with the COMPANY as its `# ` heading and states the role
// on a labelled line below it.
const TITLE_LABEL_RE = /^\s*(?:job\s+)?(?:title|role|position)\s*[:\-]\s*(.+)$/im;
// The same shape for the company and the posting URL, read when `--company`
// and `--url` are not given. The three labels let `modes/pipeline.md` hand the
// script the pipeline row's Role, Company and URL inside the JD file, so no
// external text is ever placed on a command line.
const COMPANY_LABEL_RE = /^\s*company\s*[:\-]\s*(.+)$/im;
const URL_LABEL_RE = /^\s*url\s*[:\-]\s*(\S+)/im;
const MD_HEADING_RE = /^\s*#{1,6}\s+(.+?)\s*#*\s*$/;

/**
 * Occupation nouns, software and otherwise, that make a line read as a JOB
 * TITLE rather than a company name or a section header.
 *
 * Deliberately occupation-agnostic and independent of the user's profile. The
 * question this answers is "which line is the title", not "is this a good fit":
 * ranking candidate lines by how well they match `target_roles` would turn title
 * detection into a search for the most flattering reading of the posting, which
 * is the one thing a gate must never do.
 */
const ROLE_NOUN_RE = /\b(?:engineer|engineering|developer|programmer|architect|scientist|analyst|designer|manager|director|lead|head|principal|specialist|consultant|coordinator|administrator|technician|researcher|officer|representative|associate|assistant|intern|apprentice|nurse|physician|surgeon|dentist|pharmacist|practitioner|therapist|counselor|teacher|professor|driver|chef|cook|cashier|barista|accountant|bookkeeper|paralegal|attorney|lawyer|receptionist|janitor|electrician|plumber|welder|carpenter|mechanic|machinist|recruiter|writer|editor|marketer|strategist|advisor|auditor|controller|supervisor|operator|clerk|steward|guard|agent|sre|swe)\b/i;

/** Headings that structure a posting rather than name the job. */
const SECTION_HEADING_RE = /^\s*(?:about|overview|summary|benefits?|perks?|compensation|salary|requirements?|qualifications?|responsibilities|what\s+we|what\s+you|who\s+we|who\s+you|why\s+|our\s+|the\s+team|the\s+role|how\s+we|how\s+to\s+apply|to\s+apply|equal\s+opportunity|job\s+description|role\s+description)\b/i;

/**
 * Common ATS metadata headings ("## Location: Berlin", a Greenhouse and Lever
 * staple). Used for metadata labels in the preamble and `detectTitle`'s
 * residual fallback, never by `looksLikeTitle`: "Location" is also a real job
 * title ("Location Manager", film and TV production), and folding it into `SECTION_HEADING_RE` would
 * reject that title outright. The fallback has no such risk, because it never
 * runs while a title-shaped heading exists.
 */
const POSTING_METADATA_HEADING_RE = /^\s*(?:location|department|employment\s+type|job\s+type|seniority(?:\s+level)?|reports\s+to|start\s+date|contract\s+type|work\s+arrangement|schedule)\b/i;
// These values describe how the job is worked, not its occupation.
const WORK_ARRANGEMENT_VALUE_RE = /^(?:(?:fully|100%)\s+)?(?:remote|hybrid|on[- ]?site|full[- ]?time|part[- ]?time|contract|permanent|temporary)$/i;
const GLOBAL_LOCATION_VALUE_RE = /^(?:worldwide|anywhere)$/i;
const METADATA_SEPARATOR_RE = /[,;/|&]| [-–—] |\b(?:and|or)\b/i;
const PREAMBLE_WRAPPER_RE = /^(?:(?:job|role) description|overview|summary)$/i;
const MAX_PREAMBLE_LINES = 8;
const MAX_PREAMBLE_FRAGMENT_WORDS = 6;

/** A job title is short. Twelve words is generous for the decorated ones. */
const MAX_TITLE_WORDS = 12;

/**
 * Is this line shaped like a job title rather than a company or a section?
 *
 * @param {string} line
 * @returns {boolean}
 */
const isTitleLength = (line) => line.trim().split(/\s+/).length <= MAX_TITLE_WORDS;

function looksLikeTitle(line) {
  return isTitleLength(line)
    && !SECTION_HEADING_RE.test(line)
    && ROLE_NOUN_RE.test(line);
}

/** Normalize balanced brackets in one scan; keep malformed text intact. */
function bracketText(value, { keepContents = false } = {}) {
  const parts = [];
  const stack = [];
  let start = 0;
  for (let i = 0; i < value.length; i++) {
    const char = value[i];
    if (char === '(' || char === '[') {
      if (keepContents || stack.length === 0) parts.push(value.slice(start, i));
      if (keepContents) start = i + 1;
      stack.push(char);
    } else if (char === ')' || char === ']') {
      if (stack.pop() !== (char === ')' ? '(' : '[')) return value;
      if (keepContents) parts.push(value.slice(start, i));
      if (keepContents || stack.length === 0) start = i + 1;
    }
  }
  if (stack.length > 0) return value;
  parts.push(value.slice(start));
  return parts.join(keepContents ? ',' : ' ');
}

function isWorkArrangementValue(value, allowUnclassifiedSuffix = false) {
  // Normalize only for comparison; genuine titles retain their original text.
  // Collapsing whitespace before splitting also avoids a quadratic separator
  // search on a long space run with no separator after it.
  const normalized = value.replace(/\s+/g, ' ').trim();
  const first = normalized.split(METADATA_SEPARATOR_RE, 1)[0].split(/[([]/, 1)[0].trim();
  if (!WORK_ARRANGEMENT_VALUE_RE.test(first)) return false;
  if (allowUnclassifiedSuffix) return true;
  // Bracket contents may name the occupation ("Remote (QA)"), so explicit
  // labels compare every field rather than discarding that text.
  const fields = bracketText(normalized, { keepContents: true }).split(METADATA_SEPARATOR_RE)
    .map((field) => field.trim()).filter(Boolean);
  return fields.length > 0 && fields.every((field) => WORK_ARRANGEMENT_VALUE_RE.test(field) || GLOBAL_LOCATION_VALUE_RE.test(field));
}

function isPreambleFragment(line) {
  return line.split(/\s+/).length <= MAX_PREAMBLE_FRAGMENT_WORDS
    && !SECTION_HEADING_RE.test(line)
    && !/^(?:[-*+•]|\d+[.)])\s/.test(line)
    && !/[.!?。！？]$/.test(line)
    && !/^(?:we|you|our|your|this role|join us|help us)\b/i.test(line);
}

/** Read labels in the opening metadata block, before any body section or prose. */
function preambleLabels(lines) {
  let title = null;
  let company = null;
  let url = null;
  let sawHeading = false;
  let nonblankLines = 0;
  let ambiguousPosition = false;
  for (const raw of lines) {
    const line = raw.trim();
    if (!line) continue;
    if (++nonblankLines > MAX_PREAMBLE_LINES) break;
    const heading = MD_HEADING_RE.exec(line);
    if (heading) {
      // A capture may begin with a company or role heading. A second heading
      // starts the body, including section names outside our English lists.
      const wrapper = /^#\s/.test(line) && PREAMBLE_WRAPPER_RE.test(heading[1]);
      if (sawHeading || (SECTION_HEADING_RE.test(heading[1]) && !wrapper)) break;
      sawHeading = true;
      continue;
    }
    const labelled = TITLE_LABEL_RE.exec(line);
    if (labelled && labelled[1].trim() && isTitleLength(labelled[1])) {
      const value = labelled[1].trim();
      // Position commonly describes a work arrangement with an arbitrary
      // location suffix. Title/Job Title/Role remain authoritative: a title
      // such as "Remote, QA" or "Remote, Ingénieur" must retain its meaning.
      const position = /^(?:job\s+)?position\s*[:\-]/i.test(line);
      if (isWorkArrangementValue(value, position)) {
        if (position) ambiguousPosition = true;
        continue;
      }
      title ??= value;
      continue;
    }
    const companyLabel = COMPANY_LABEL_RE.exec(line);
    if (companyLabel) { company ??= companyLabel[1].trim(); continue; }
    const urlLabel = URL_LABEL_RE.exec(line);
    if (urlLabel) { url ??= urlLabel[1]; continue; }
    const metadata = POSTING_METADATA_HEADING_RE.exec(line);
    if (metadata && /^\s*[:\-]/.test(line.slice(metadata[0].length))) continue;
    // ATS captures may put a bare location, date or Apply now between labels.
    // Permit short fragments inside the line budget; prose and bullets end it.
    if (isPreambleFragment(line)) continue;
    break;
  }
  return { title, company, url, ambiguousPosition: title ? false : ambiguousPosition };
}

// Residual guesses remain useful to display, but cannot supply negative evidence.
function detectTitleWithConfidence(jdText, explicit = null, company = null) {
  if (typeof explicit === 'string' && explicit.trim()) return { title: explicit.trim(), confident: true };
  const text = String(jdText ?? '');

  // A preamble label is trusted only at title length. A capture whose
  // whitespace was collapsed to one line ("Job Title: Senior Engineer Apply
  // now About us ...") would otherwise hand the rest of the posting back as
  // the title, and the title signal would become a body-text search.
  const lines = text.split('\n');
  const { title: labelled, ambiguousPosition } = preambleLabels(lines);
  if (labelled) return { title: labelled, confident: true };

  const companyFolded = foldForCompare(company);
  const isCompanyLine = (line) => Boolean(companyFolded) && foldForCompare(line) === companyFolded;
  const isTitleCandidate = (line) => !isCompanyLine(line) && looksLikeTitle(line);

  const headings = [];
  // Only the opening company/role pair can supply negative evidence. Later
  // title-shaped headings can be related postings, even in a short capture.
  const openingHeadings = new Set();
  const plainLines = [];
  let beforeBody = true;
  let nonblankLines = 0;
  for (const line of lines) {
    if (line.trim() && ++nonblankLines > MAX_PREAMBLE_LINES) beforeBody = false;
    const heading = MD_HEADING_RE.exec(line);
    if (heading && heading[1].trim()) {
      const title = heading[1].trim();
      headings.push(title);
      if ((SECTION_HEADING_RE.test(title) && !PREAMBLE_WRAPPER_RE.test(title))
        || /^(?:related|similar|other|recommended|more)\s+(?:jobs|roles|opportunities|positions)\b/i.test(title)) beforeBody = false;
      if (beforeBody && headings.length <= 2) openingHeadings.add(title);
    } else if (line.trim()) {
      if (!TITLE_LABEL_RE.test(line)) plainLines.push(line.trim());
      if (!TITLE_LABEL_RE.test(line) && !COMPANY_LABEL_RE.test(line) && !URL_LABEL_RE.test(line)
        && !POSTING_METADATA_HEADING_RE.test(line) && !isPreambleFragment(line.trim())) beforeBody = false;
    }
  }

  if (ambiguousPosition) {
    // Do not turn a company or section heading into a role just because a
    // Position line supplied no reliable title. Require an occupation at the
    // end of the base title, allowing one ATS level suffix; otherwise leave it
    // unknown. Plain exports can supply only their first nonempty line. Explicit
    // labels above accept every language without this conservative check.
    const firstLine = lines.find((line) => line.trim())?.trim() ?? '';
    const firstPlain = firstLine && !MD_HEADING_RE.test(firstLine)
      && !firstLine.includes(':') && isPreambleFragment(firstLine);
    const candidates = firstPlain ? [firstLine, ...headings] : headings;
    const title = candidates.find((heading) => {
      if (isCompanyLine(heading)) return false;
      const base = bracketText(heading).split(/,| [-–—] /, 1)[0].trim()
        .replace(/\s+(?:I{1,3}|IV|V|[1-9])$/i, '');
      const lastWord = base.split(/\s+/).at(-1) ?? '';
      return looksLikeTitle(base) && ROLE_NOUN_RE.test(lastWord);
    }) ?? null;
    return { title, confident: title !== null && (openingHeadings.has(title) || (firstPlain && title === firstLine)) };
  }

  const titledHeading = headings.find(isTitleCandidate);
  if (titledHeading) return { title: titledHeading, confident: openingHeadings.has(titledHeading) };

  if (headings.length > 0) {
    // No heading reads like a job title by the English vocabulary above. Still
    // English-only: a non-English section heading is not recognized here and
    // is the same residual gap as an unrecognized non-English title noun.
    const isKnownNonTitle = (h) => SECTION_HEADING_RE.test(h) || POSTING_METADATA_HEADING_RE.test(h);
    const best = headings.find((h) => !isCompanyLine(h) && !isKnownNonTitle(h));
    if (best) return { title: best, confident: false };
    const other = headings.find((h) => !isCompanyLine(h));
    if (other) return { title: other, confident: false };
    return { title: headings[0], confident: false };
  }

  // No headings at all: a plain-text export. Same preference, bounded to the top
  // of the document so a role noun buried in the body is never mistaken for the
  // title.
  const head = plainLines.slice(0, 5);
  const first = head.find(isTitleCandidate) ?? head[0] ?? null;
  const title = first !== null && isTitleLength(first) ? first : null;
  const firstContent = plainLines.find((line) => !isCompanyLine(line)
    && !COMPANY_LABEL_RE.test(line) && !URL_LABEL_RE.test(line) && !POSTING_METADATA_HEADING_RE.test(line));
  return { title, confident: title !== null && title === firstContent && isTitleCandidate(title) && isPreambleFragment(title) };
}

/**
 * Does either title contain the other as a whole phrase?
 *
 * Reverse containment (the target role contains the JD title) is only accepted
 * when the JD title carries at least two content tokens. Without that guard a
 * posting titled "Engineer" would match "Senior AI Engineer" outright, which is
 * the degenerate case the token tier exists to score as a 3.
 *
 * @param {{text: string, tokens: string[]}} jd
 * @param {{text: string, tokens: string[]}} target
 * @returns {boolean}
 */
function titlesOverlapAsPhrase(jd, target) {
  if (!jd.text || !target.text) return false;
  if (jd.text === target.text) return true;
  if (jd.text.includes(target.text)) return true;
  return target.text.includes(jd.text) && jd.tokens.length >= 2;
}

/**
 * Occupation nouns so generic that sharing ONLY one of them does not count as
 * title overlap (#3680: "drop generic engineer/developer/manager when they are
 * the only overlap").
 *
 * role-matcher.mjs's `BASELINE_TOKENS` is the vocabulary this repo already
 * calibrated for "two titles whose only overlap is in this set are not the same
 * opening": "Financial Analyst" and "Data Analyst", "Sales Architect" and
 * "Solutions Architect" share a job-family suffix and nothing else. Four of its
 * entries are dropped here because for a FIT gate they are real signal, not
 * noise: a posting titled "Backend Developer" against a target of "Senior
 * Backend Engineer" shares exactly the word this gate exists to reward.
 * "software" stays generic, which is what lets `TITLE_ALIASES` expand "swe" to
 * "software engineer" without creating overlap.
 */
const GENERIC_TITLE_NOUNS = new Set(
  [...BASELINE_TOKENS].filter((t) => !['backend', 'frontend', 'platform', 'product'].includes(t)),
);

/**
 * Score the JD title against the user's target roles.
 *
 * 5 = a `target_roles.primary` entry, exactly or as a phrase inside the title.
 * 4 = a `target_roles.archetypes[].name`, same test.
 * 3 = at least one shared CONTENT token, with `GENERIC_TITLE_NOUNS` subtracted
 *     so a shared "engineer" or "manager" alone is not treated as overlap.
 * 1 = no overlap at all.
 * 4 = unknown, when the JD states no title or the profile names no roles.
 *
 * @param {string|null} title - JD title.
 * @param {{primary: string[], archetypes: string[]}} targets
 * @returns {{score: number, evidence: string, unknown: boolean}}
 */
function scoreTitle(title, targets) {
  const primary = (targets?.primary ?? []).filter((t) => typeof t === 'string' && t.trim());
  const archetypes = (targets?.archetypes ?? []).filter((t) => typeof t === 'string' && t.trim());
  const named = [...primary, ...archetypes];

  if (!title) {
    return { score: UNKNOWN_SCORE, evidence: 'the posting states no title', unknown: true };
  }
  if (named.length === 0) {
    return {
      score: UNKNOWN_SCORE,
      evidence: 'config/profile.yml names no target_roles to compare against',
      unknown: true,
    };
  }

  const jd = normalizeRoleTitle(title);

  for (const role of primary) {
    if (titlesOverlapAsPhrase(jd, normalizeRoleTitle(role))) {
      return { score: 5, evidence: `matches target role "${role}"`, unknown: false };
    }
  }
  for (const role of archetypes) {
    if (titlesOverlapAsPhrase(jd, normalizeRoleTitle(role))) {
      return { score: 4, evidence: `matches archetype "${role}"`, unknown: false };
    }
  }

  const jdTokens = new Set(jd.tokens);
  const shared = new Set();
  for (const role of named) {
    for (const token of normalizeRoleTitle(role).tokens) {
      if (jdTokens.has(token) && !GENERIC_TITLE_NOUNS.has(token)) shared.add(token);
    }
  }
  if (shared.size > 0) {
    return {
      score: 3,
      evidence: `partial overlap with target roles on ${[...shared].map((t) => `"${t}"`).join(', ')}`,
      unknown: false,
    };
  }

  return {
    score: 1,
    evidence: `no overlap between "${title}" and target roles (${named.join(', ')})`,
    unknown: false,
  };
}

// ── Requirements coverage ────────────────────────────────────────────

// The shared extractor also reads bare lines. A standalone allowance amount
// is metadata, not a must-have skill named "EUR" or "Stipend". Keep its line
// nonempty (and keep any bullet marker) so paragraph boundaries do not change.
// Independently delimited allowance clauses can also share a requirement line.
// Preserve both the skill clause and the original line/semicolon boundaries.
function requirementsWithoutAllowances(jdText) {
  return String(jdText ?? '').split('\n').map((line) => line.split(';').map((line) => {
    if (!/bonus|budget|stipend|allowance/i.test(line)) return line;
    const figures = extractJdComp(line).annual;
    if (!figures.length || figures.some((figure) => !figure.nonSalary)) return line;
    let label = line;
    for (const figure of figures) label = label.replace(figure.raw, '');
    if (!/^\s*(?:[-*•]\s*)?(?:(?:relocation|signing|sign[- ]on)\s+bonus|training\s+budget|stipend|(?:housing\s+)?allowance)\s*:?\s*[.;]?\s*$/i.test(label)) return line;
    return line.match(/^\s*(?:[-*•]\s*)?/)[0] + '[non-salary]';
  }).join(';')).join('\n');
}

/**
 * Score how much of the JD's MUST-have list cv.md already supports.
 *
 * Required only, via `extractJdSkillsByClass`. A ratio over the flat list would
 * punish a posting for being generous with its nice-to-haves: two must-haves and
 * eight nice-to-haves would score 20% coverage on a perfect must-have match.
 *
 * No must-have block found, including a posting that states only nice-to-haves,
 * is unknown, not zero coverage.
 *
 * @param {string} jdText
 * @param {string} cvText - cv.md contents; empty when the user has no CV yet.
 * @returns {{score: number, evidence: string, unknown: boolean}}
 */
function scoreRequirements(jdText, cvText) {
  if (!String(cvText ?? '').trim()) {
    return { score: UNKNOWN_SCORE, evidence: 'no cv.md to compare against', unknown: true };
  }

  const { required, preferred, hasAlternativeRequirements } = extractJdSkillsByClass(requirementsWithoutAllowances(jdText));
  if (hasAlternativeRequirements) {
    return { score: UNKNOWN_SCORE, evidence: 'requirements include alternatives, not independent must-haves', unknown: true };
  }
  if (required.length === 0) {
    return {
      score: UNKNOWN_SCORE,
      evidence: preferred.length > 0
        ? `the posting names ${preferred.length} nice-to-have(s) and no must-haves`
        : 'no must-have requirements could be extracted from the posting',
      unknown: true,
    };
  }

  const { existing, supportedByResume } = classifySkillGaps(required, cvText);
  const covered = existing.length + supportedByResume.length;
  const coverage = covered / required.length;

  const score = coverage >= 0.75 ? 5
    : coverage >= 0.5 ? 4
      : coverage >= 0.3 ? 3
        : coverage >= 0.15 ? 2
          : 1;

  return {
    score,
    evidence: `cv.md covers ${covered} of ${required.length} must-have requirements (${Math.round(coverage * 100)}%)`,
    unknown: false,
  };
}

// ── Domain ───────────────────────────────────────────────────────────

/**
 * Occupations that are clearly not the software/AI work career-ops targets.
 *
 * Deliberately short, and matched against the TITLE ONLY. Body text is never
 * used: a posting that mentions "accounting software" is a software job, and a
 * denylist run over prose would drop it. Multi-word entries are used wherever
 * the single word is ambiguous in tech ("warehouse associate", not "warehouse",
 * because a Data Warehouse Engineer is squarely on target; "truck driver", not
 * "driver", because device-driver roles exist).
 */
const NON_SOFTWARE_TITLE_TERMS = Object.freeze([
  // healthcare
  'nurse', 'nursing', 'physician', 'surgeon', 'dentist', 'pharmacist',
  'veterinarian', 'paramedic', 'caregiver', 'phlebotomist', 'radiographer',
  // transport / logistics / facilities
  'truck driver', 'delivery driver', 'bus driver', 'courier',
  'warehouse associate', 'warehouse worker', 'forklift operator', 'janitor',
  'custodian', 'housekeeper', 'groundskeeper',
  // food and retail service
  'cashier', 'barista', 'waiter', 'waitress', 'bartender', 'line cook',
  'sous chef', 'head chef', 'retail associate', 'store associate',
  'sales representative', 'sales associate',
  // trades
  'plumber', 'electrician', 'welder', 'carpenter', 'roofer', 'machinist',
  'auto mechanic', 'hvac technician',
  // office / professional services outside software
  'accountant', 'bookkeeper', 'paralegal', 'attorney', 'notary',
  'receptionist', 'security guard', 'flight attendant', 'firefighter',
  'police officer', 'social worker', 'teacher', 'preschool',
]);

/**
 * Occupation nouns that make a posting a software/data role whatever else the
 * title says. When one of these appears the denylist is not consulted at all:
 * "Nurse Scheduling Platform Engineer" is an engineering job, and "Chef" is a
 * kitchen title and also a configuration-management tool.
 *
 * Nouns only, not qualifiers: "software", "data", "cloud" or "security" in a
 * title do not make it a software job ("Software Sales Representative", "Data
 * Entry Clerk", "Security Guard"), and letting them bypass the denylist would
 * hand the sales and guard postings a free pass past it.
 */
const TECH_ROLE_RE = /\b(?:engineer|engineering|developer|programmer|architect|scientist|devops|sre|sdet|mlops)\b/i;

/**
 * Classify the posting as software-adjacent or clearly not, from the title.
 *
 * 5 = the title names a software/data occupation.
 * 1 = the title names a non-software occupation.
 * 4 = neither: no evidence either way, and unknown when there is no title.
 *
 * @param {string|null} title
 * @returns {{score: number, evidence: string, unknown: boolean}}
 */
function scoreDomain(title) {
  if (!title) {
    return { score: UNKNOWN_SCORE, evidence: 'no title to classify', unknown: true };
  }
  if (TECH_ROLE_RE.test(title)) {
    return { score: 5, evidence: 'title names a software/data occupation', unknown: false };
  }
  const { text } = normalizeRoleTitle(title);
  for (const term of NON_SOFTWARE_TITLE_TERMS) {
    if (text.includes(` ${term} `)) {
      return {
        score: 1,
        evidence: `title names a non-software occupation ("${term}")`,
        unknown: false,
      };
    }
  }
  return { score: UNKNOWN_SCORE, evidence: 'title names no non-software occupation', unknown: false };
}

// ── Compensation ─────────────────────────────────────────────────────

const SYMBOL_CURRENCY = Object.freeze({ '$': 'USD', '€': 'EUR', '£': 'GBP', '¥': 'JPY' });

const ISO_CODES = [
  'USD', 'EUR', 'GBP', 'JPY', 'CHF', 'CAD', 'AUD', 'NZD', 'SEK', 'NOK',
  'DKK', 'PLN', 'CZK', 'INR', 'SGD', 'BRL', 'MXN', 'ZAR',
];

const CUR = `[$€£¥]|(?:${ISO_CODES.join('|')})`;
// A number with optional grouping/decimal separators and an optional k suffix.
// `parseAmount` from providers/_salary-text.mjs owns what the separators MEAN (a period is
// thousands grouping in half of Europe); this pattern only has to find the run.
//
// The leading run is unbounded (a plain "150000" must be captured whole), and a
// grouping separator (space, comma or period) counts as part of the SAME number
// only when it is immediately followed by exactly three more digits, the actual
// shape of thousands grouping and the same rule `parseAmount`'s
// `canonicalizeSeparators` applies. Space is a grouping separator in French,
// German and Nordic listings ("75 000 EUR").
// Cap grouped runs: without this bound the trailing-currency scan retries
// every suffix of a long grouped number with no currency, taking quadratic time.
// Five groups already exceed any plausible salary in supported currencies.
const NUM = String.raw`\d+(?:[ ,.]\d{3}){0,5}(?:[.,]\d+)?\s*[kK]?`;

// Range connectors between the two bounds: "-"/"to" in English, "et"/"à" in
// French ("entre 75 000 EUR et 90 000 EUR", "de 50 000 EUR à 70 000 EUR"),
// "bis" in German ("80.000 bis 100.000 EUR"). Each alternative is bounded by
// the mandatory `\s*` on both sides, and if no number follows, the optional
// group backtracks away cleanly ("50,000 et al." never partially matches).
const RANGE_CONNECTOR = '(?:[-–—]|to|et|à|bis)';

// Leading currency: "$120,000 - $150,000", "EUR 80k-100k", "£95,000".
const COMP_LEAD_RE = new RegExp(
  `(${CUR})\\s*(${NUM})(?:\\s*${RANGE_CONNECTOR}\\s*(?:${CUR})?\\s*(${NUM}))?`,
  'gi',
);
// Trailing currency: "80.000 - 100.000 EUR", "1,200,000 JPY". Symbols are not
// accepted trailing: "100 $" is rare, and "$" after a number is more often a
// shell prompt or a code sample than a salary. The ISO code is optional after
// the FIRST bound as well, because French postings repeat it on each ("75 000
// EUR et 90 000 EUR"). Capture groups: 1 = lo, 2 = the code repeated after lo
// (ignored), 3 = hi, 4 = the code that closes the match.
const COMP_TRAIL_RE = new RegExp(
  `\\b(${NUM})\\s*(?:(${ISO_CODES.join('|')}))?(?:\\s*${RANGE_CONNECTOR}\\s*(${NUM}))?\\s*(${ISO_CODES.join('|')})\\b`,
  'gi',
);

// Any cadence that is not "per year". A comp figure sitting next to one of
// these is not an annual band and is treated as no evidence, never compared
// against an annual floor.
const NON_ANNUAL_RE = /(?:\b(?:per\s+hour|an\s+hour|hourly|per\s+day|daily|per\s+diem|per\s+week|weekly|per\s+month|monthly|(?:al|por)\s+(?:hora|día|dia|semana|mes)|mensual(?:es)?|semanal(?:es)?|diari[oa]|par\s+(?:heure|jour|semaine|mois)|mensuel(?:le)?|hebdomadaire|journalier|(?:pro|je)\s+(?:Stunde|Tag|Woche|Monat)|stündlich|täglich|wöchentlich|monatlich)|\/\s*(?:hr|hour|d|day|wk|week|mo|month|hora|día|dia|semana|mes|heure|jour|semaine|mois|Stunde|Tag|Woche|Monat))\b/i;

const CONTEXT_CHARS = 40;

// Bound both sides before splitting: a long line with many amounts must not
// rescan every remaining suffix once per amount. Never borrow a marker from
// another line (e.g. a following CAD requirement or a '+' bullet).
function figureContext(text, index, length) {
  return {
    before: text.slice(Math.max(0, index - CONTEXT_CHARS), index).split(/\r?\n/).at(-1),
    after: text.slice(index + length, index + length + CONTEXT_CHARS).split(/\r?\n/, 1)[0],
  };
}

// Collect cadence on each parenthesis level once, then associate markers with
// adjacent physical figures. Overlapping leading/trailing-currency matches
// describe the SAME figure and must not steal one another's postfix cadence.
// Parenthetical amounts belong to their own level: an allowance inside a
// salary explanation cannot intercept the salary's following "per month".
const ANNUAL_RE = /\b(?:annual(?:ly)?|yearly|per\s+(?:year|annum)|a\s+year|al\s+año|por\s+año|par\s+an|pro\s+Jahr|jährlich)\b|\/\s*(?:yr|year)\b/i;
const CADENCE_RE = new RegExp('(?:' + NON_ANNUAL_RE.source + ')|(?:' + ANNUAL_RE.source + ')', 'gi');
const EXPLICIT_RATE_RE = /^(?:\/|(?:per|al|por|par|pro|je)\b|an\s+hour\b|a\s+year\b)/i;
// Payment complements describe the salary; paid benefit nouns do not.
const PAYMENT_STATE = String.raw`in\s+(?:arrears|advance|full|${ISO_CODES.join('|')})`;
const PAYMENT_METHOD = String.raw`(?:by|via)\s+(?:direct\s+deposit|(?:bank|wire)\s+transfer)`;
const PAYMENT_ACCOUNT = String.raw`to\s+(?:your|the|a)\s+bank\s+account`;
const PAYMENT_QUALIFIER = String.raw`(?:out|gross|net|pro\s+rata|${PAYMENT_STATE}|${PAYMENT_METHOD}|${PAYMENT_ACCOUNT})`;
const SALARY_PAYMENT_RE = new RegExp(String.raw`^\s*(?:is\s+)?paid(?:\s+${PAYMENT_QUALIFIER})*\s*$`, 'i');
// Prefix labels may include modifiers ("monthly home office stipend").
// Stop at conjunctions so a postfix label cannot consume another pay clause.
const CADENCE_PREFIX_TAIL_RE = /^[\s:=-]*(?:(?:(?!(?:and|or|plus|with)\b)[\p{L}\p{M}-]+\s+)*(?:salary|pay|wages?|stipend|allowance|budget|bonus|compensation|rate|ctc|ote)(?:\s+of)?[\s:=-]*)?$/iu;

function nonAnnualFigureLookup(text, matches) {
  const groups = [];
  for (const match of matches.filter((match) => !/[\r\n]/.test(match[0].trim())).sort((a, b) => a.index - b.index)) {
    const end = match.index + match[0].trimEnd().length;
    const previous = groups.at(-1);
    if (previous && match.index < previous.end) {
      previous.end = Math.max(previous.end, end);
      previous.members.push(match);
    } else {
      groups.push({ index: match.index, end, members: [match], type: 'figure' });
    }
  }
  const events = [...groups];
  for (const marker of text.matchAll(CADENCE_RE)) {
    if (/[\r\n]/.test(marker[0])) continue;
    events.push({ index: marker.index, end: marker.index + marker[0].length, nonAnnual: NON_ANNUAL_RE.test(marker[0]), explicitRate: EXPLICIT_RATE_RE.test(marker[0]), type: 'cadence' });
  }
  events.sort((a, b) => a.index - b.index);
  const contexts = [];
  const makeContext = () => {
    const context = { chars: [], events: [] };
    contexts.push(context);
    return context;
  };
  let current = makeContext();
  const stack = [];
  let eventIndex = 0;
  // Each character appears in one context only. Nested details disappear from
  // the outer gap, avoiding full suffix rescans for every salary on a long line.
  for (let i = 0; i < text.length; i++) {
    const char = text[i];
    if (char === '\r' || char === '\n') {
      stack.length = 0;
      current = makeContext();
    } else if (char === '(') {
      current.chars.push(' ');
      const parent = current;
      stack.push(parent);
      current = makeContext();
      current.parent = parent;
      current.parentOffset = parent.chars.length - 1;
      current.parentPrefixStart = Math.max(parent.lastEventEnd ?? 0, parent.lastChildEnd ?? 0);
      current.parentHadFigure = Boolean(parent.hasFigure);
    } else if (char === ')') {
      if (stack.length) current.closed = true;
      const childHasFigure = current.hasFigure;
      current = stack.pop() ?? current;
      current.hasFigure ||= childHasFigure;
      current.chars.push(' ');
      current.lastChildEnd = current.chars.length;
    } else if (char === ';' && stack.length === 0) {
      current = makeContext();
    } else {
      while (eventIndex < events.length && events[eventIndex].index === i) {
        const event = events[eventIndex++];
        event.offset = current.chars.length;
        event.offsetEnd = event.offset + event.end - event.index;
        current.events.push(event);
        current.lastEventEnd = event.offsetEnd;
        if (event.type === 'figure') current.hasFigure = true;
      }
      current.chars.push(char);
    }
  }
  // Bare figure/cadence wrappers are transparent: "Monthly salary ($40k)"
  // and "$40k (per month)" associate exactly as their unwrapped forms. Work
  // inside out so doubled wrappers remain transparent too. A figure with its
  // own cadence, or prose such as "including a $200 allowance", stays isolated.
  for (const context of contexts) context.surface = context.chars.join('');
  const proxies = [];
  for (let i = contexts.length - 1; i >= 0; i--) {
    const context = contexts[i];
    const event = context.events[0];
    const parentGap = context.parent ? context.parent.surface.slice(context.parentPrefixStart, context.parentOffset) : '';
    const prefix = parentGap.split(/\b(?:and|or|plus|with)\b|,/i).at(-1).trim();
    const newPayHead = prefix && CADENCE_PREFIX_TAIL_RE.test(prefix);
    if (context.parent && context.closed && context.events.length === 1
      && !context.surface.slice(0, event.offset).trim()
      && ((event.type === 'figure' ? /^[\s+]*$/ : /^\s*$/).test(context.surface.slice(event.offsetEnd))
        || (event.type === 'cadence' && event.explicitRate && !newPayHead))) {
      context.events.pop();
      event.offset = context.parentOffset;
      event.offsetEnd = context.parentOffset + 1;
      context.parent.events.push(event);
    } else if (context.parent && context.closed) {
      context.events.sort((a, b) => a.offset - b.offset);
      const target = context.events.find((item) => item.type === 'figure');
      const first = context.events[0];
      // An isolated standalone amount still occupies a physical owner slot in
      // its parent. A pay head also opens a slot: "monthly stipend ($200 for
      // equipment)". Explanations after an existing amount ("$40k (including
      // a $200 allowance) per month") do not open a competing slot.
      const standalone = first && !context.surface.slice(0, first.offset).trim()
        && (!context.parentHadFigure || /[,]|\b(?:and|or|plus|with)\b/i.test(parentGap));
      if (target && (standalone || newPayHead)) {
        const proxy = { type: 'figure', target, offset: context.parentOffset, offsetEnd: context.parentOffset + 1 };
        context.parent.events.push(proxy);
        proxies.push(proxy);
      }
    }
  }
  const excluded = new Set();
  for (const context of contexts) {
    const surface = context.surface;
    context.events.sort((a, b) => a.offset - b.offset);
    let previous = null;
    let markers = [];
    const attach = (next) => {
      const last = markers.at(-1);
      // "monthly stipend $200" prefixes the next figure; "per year, plus
      // $200" remains a postfix of the previous one. Only the final marker in
      // a gap can prefix its next figure, so every gap is examined once.
      const tail = next && last ? surface.slice(last.offsetEnd, next.offset).replace(new RegExp('(?:' + CUR + ')\\s*$', 'i'), '') : '';
      const prefixesNext = next && last && CADENCE_PREFIX_TAIL_RE.test(tail);
      let bridgeEnd = previous?.offsetEnd ?? 0;
      let conjunction = false;
      let comma = false;
      let independentPayClause = false;
      // null is outside an exclusion; a boolean records whether it names a pay item.
      let excludedPayClause = null;
      for (let i = 0; i < markers.length; i++) {
        const marker = markers[i];
        const bridge = surface.slice(bridgeEnd, marker.offset);
        bridgeEnd = marker.offsetEnd;
        conjunction ||= /\b(?:and|or|plus|with|excluding)\b/i.test(bridge);
        comma ||= bridge.includes(',');
        // Keep excluded items separate from paid additions. A comma or
        // "and paid" returns the rate to salary; "or per month" does not.
        const clauses = bridge.split(/(\b(?:and|or|plus|with|excluding|except|without)\b|,)/i);
        for (let j = 0; j < clauses.length; j += 2) {
          const separator = clauses[j - 1]?.toLowerCase();
          const clause = clauses[j];
          // Accept payment qualifiers, not benefits such as paid leave or training.
          const salaryPayment = SALARY_PAYMENT_RE.test(clause);
          if (/^(?:excluding|except|without)$/.test(separator ?? '')) {
            excludedPayClause = false;
          } else if (separator === ',' || /^(?:plus|with)$/.test(separator ?? '')
            || (/^(?:and|or)$/.test(separator ?? '') && salaryPayment)) {
            excludedPayClause = null;
          }
          const payItem = /\b(?:stipend|allowance|budget|bonus|sign[- ]on)\b/i.test(clause);
          if (excludedPayClause !== null) excludedPayClause ||= payItem;
          else if (separator && payItem) independentPayClause = true;
        }
        const owner = !previous || (marker === last && prefixesNext) ? next : previous;
        if (!owner) continue;
        // A separately named pay item owns its following rate even without
        // an amount: "plus a stipend paid weekly or per month". Retain that
        // owner through every cadence marker until the next physical figure.
        if (owner === previous && (independentPayClause || excludedPayClause)) continue;
        const continuation = surface.slice(marker.offsetEnd, markers[i + 1]?.offset ?? next?.offset ?? surface.length)
          .trim().replace(/[.!?]+$/, '').trim();
        // An adjectival cadence in a separate clause describes that clause,
        // even when it has no amount ("plus a monthly stipend"). Commas also
        // separate unrelated prose, while "$40k, monthly salary" remains a
        // pay label and "$40k, per month" remains an explicit rate.
        if (owner === previous && !marker.explicitRate && /[\p{L}\p{M}]/u.test(continuation)
          && (conjunction || (comma && !CADENCE_PREFIX_TAIL_RE.test(continuation)))) continue;
        const distance = marker.offset < owner.offset ? owner.offset - marker.offsetEnd : marker.offset - owner.offsetEnd;
        if (owner.cadenceDistance === undefined || distance < owner.cadenceDistance) {
          owner.cadenceDistance = distance;
          owner.nonAnnual = marker.nonAnnual;
        }
      }
      markers = [];
    };
    for (const event of context.events) {
      if (event.type === 'cadence') markers.push(event);
      else {
        attach(event);
        previous = event;
      }
    }
    attach(null);
  }
  // Local explicit cadence wins. Only otherwise may an enclosing owner slot
  // supply it; process outer proxies first to support nested wrappers.
  for (let i = proxies.length - 1; i >= 0; i--) {
    const proxy = proxies[i];
    if (proxy.cadenceDistance !== undefined && proxy.target.cadenceDistance === undefined) {
      proxy.target.cadenceDistance = proxy.cadenceDistance;
      proxy.target.nonAnnual = proxy.nonAnnual;
    }
  }
  for (const group of groups) {
    if (group.nonAnnual) for (const member of group.members) excluded.add(member);
  }
  return (match) => excluded.has(match);
}

function isOpenLowerBound(before, after, hi) {
  return /^\s*\+/.test(after)
    || (!hi && /\b(?:from|starting\s+at|starts?\s+at|at\s+least)\s*$/i.test(before.trimEnd()));
}

// An explicit bonus, stipend or budget is not an annual pay band, even when
// it exceeds the magnitude heuristic below. Choose the nearest label within
// the same short clause so "Base $150k, bonus $50k" keeps its actual salary.
// Unlabelled bands and localized salary wording remain accepted: requiring an
// English salary keyword would turn ordinary non-English disclosures unknown.
const COMP_KIND_RE = /\b(?:(bonus|stipend|allowance|budget|sign[- ]on)|salary|base(?:\s+pay)?|wages?|annual\s+pay|ctc|ote)\b/gi;
function isNonSalaryFigure(text, index, length) {
  const before = text.slice(Math.max(0, index - CONTEXT_CHARS), index).split(/\n|[;!?]|\.\s/).at(-1);
  const after = text.slice(index + length, index + length + CONTEXT_CHARS).split(/\n|[;!?]|\.\s/, 1)[0];
  const context = before + ' '.repeat(length) + after;
  let closest = Infinity;
  let nonSalary = false;
  for (const match of context.matchAll(COMP_KIND_RE)) {
    if (match.index >= before.length + length
      && /\b(?:plus|and|with)\b/i.test(context.slice(before.length + length, match.index))) continue;
    const distance = match.index < before.length
      ? before.length - match.index - match[0].length
      : match.index - before.length - length;
    if (distance < closest) {
      closest = distance;
      nonSalary = Boolean(match[1]);
    }
  }
  return nonSalary;
}

/**
 * India's de-facto annual-comp notation: "12 LPA", "22-28 LPA", "CTC 18 LPA"
 * (Lakhs Per Annum; 1 lakh = 100,000). Matched on its own because a posting or
 * a profile floor written this way virtually never also carries a currency
 * symbol or ISO code: "LPA" already implies INR and an annual cadence.
 *
 * Four digits is more lakhs than any posting states, and the second bound is
 * reached only through a connector, so a long digit run cannot make the two
 * number groups backtrack against each other.
 */
const LPA_NUM = String.raw`\d{1,4}(?:\.\d+)?`;
const LPA_RE = new RegExp(`\\b(${LPA_NUM})(?:\\s*(?:[-–—]|to)\\s*(${LPA_NUM}))?\\s*lpa\\b`, 'gi');
/** The same notation in a single profile value, where one match is all that is wanted. */
const LPA_FLOOR_RE = new RegExp(LPA_RE.source, 'i');
const LPA_MULTIPLIER = 100_000;

/**
 * A stated annual figure smaller than this fraction of the user's own floor is
 * not the salary the user is reading: it is a signing bonus, a learning budget,
 * a stipend, or a funding round captured at the wrong magnitude ("$10 million"
 * matches as 10). Whatever it is, it is not evidence about pay for the role, so
 * `scoreComp` ignores it rather than scoring it as a lowball.
 */
const PLAUSIBLE_FLOOR_FRACTION = 0.25;

/**
 * Normalize a captured currency token to an ISO-4217-style code.
 *
 * @param {string|undefined} token
 * @returns {string|null}
 */
function toCurrencyCode(token) {
  if (!token) return null;
  const trimmed = String(token).trim();
  return SYMBOL_CURRENCY[trimmed] ?? (/^[A-Za-z]{3}$/.test(trimmed) ? trimmed.toUpperCase() : null);
}

/**
 * Hand a captured numeric run (or pair) to providers/_salary-text.mjs's `parseAmount`.
 *
 * `parseAmount` is anchored and accepts `-`, `–` and `—` between the bounds but
 * not the word "to", so the pair is rejoined with a hyphen here. Whitespace
 * inside a run ("120 k") is removed for the same reason.
 *
 * @param {string} lo
 * @param {string|undefined} hi
 * @returns {{min: number, max: number, mid: number}|null}
 */
function parseCapturedRange(lo, hi) {
  const clean = (s) => String(s ?? '').replace(/\s+/g, '');
  const loText = clean(lo);
  if (!loText) return null;
  const hiText = clean(hi);
  return parseAmount(hiText ? `${loText}-${hiText}` : loText);
}

/**
 * Every stated compensation figure in a JD, in document order.
 *
 * A currency marker (or the LPA notation) is required, which is what keeps
 * years, headcounts and version numbers out. A figure sitting next to an
 * hourly/daily/weekly/monthly cadence word is reported separately as
 * `nonAnnual`: that is evidence the posting stated comp, and evidence that it
 * cannot be compared with an annual floor, so `scoreComp` treats it as unknown
 * rather than as a match. Choosing between several annual figures is
 * `scoreComp`'s job, because it needs the user's floor to do it.
 *
 * @param {string} jdText
 * @returns {{annual: Array<{min: number, max: number, open: boolean, currency: string|null, raw: string, nonSalary: boolean}>,
 *            nonAnnual: {raw: string}|null}} `open` marks a lower bound with no top ("$100k+").
 */
function extractJdComp(jdText) {
  const text = String(jdText ?? '');
  const leading = [...text.matchAll(COMP_LEAD_RE)];
  const trailing = [...text.matchAll(COMP_TRAIL_RE)];
  const lpa = [...text.matchAll(LPA_RE)];
  const hasNonAnnualCadence = nonAnnualFigureLookup(text, [...leading, ...trailing, ...lpa]);
  const annual = [];
  let nonAnnual = null;

  const consider = (match, currencyToken, lo, hi) => {
    // A currency or second bound on another line may belong to a requirement.
    if (/[\r\n]/.test(match[0].trim())) return;
    const parsed = parseCapturedRange(lo, hi);
    if (!parsed) return;
    const { before, after } = figureContext(text, match.index, match[0].trimEnd().length);
    if (hasNonAnnualCadence(match)) {
      nonAnnual ??= { raw: match[0].trim() };
      return;
    }
    // "$100k+": a lower bound with no top. Kept apart so a floor above it is
    // read as "no top to compare", never as "top of band below floor".
    const currencyPrefix = new RegExp('\\b(' + ISO_CODES.join('|') + ')\\s*$', 'i').exec(before)?.[1] ?? '';
    const currencySuffix = new RegExp('^\\s*(' + ISO_CODES.join('|') + ')\\b', 'i').exec(after)?.[1] ?? '';
    // Explicit currency text wins over an ambiguous dollar symbol. Keep the
    // context local to this figure so a second salary cannot relabel it.
    const currencyText = currencyPrefix.toUpperCase() + ' ' + match[0] + ' ' + currencySuffix.toUpperCase();
    const currency = compensationCurrency(currencyText) ?? toCurrencyCode(currencyToken);
    const lowerBoundPrefix = before.replace(new RegExp('(?:' + CUR + ')\\s*$', 'i'), '').trimEnd();
    const open = isOpenLowerBound(lowerBoundPrefix, after, hi);
    annual.push({
      index: match.index,
      min: parsed.min,
      max: parsed.max,
      open,
      currency: currency || null,
      raw: match[0].trim() + (/^\s*\+/.test(after) ? '+' : ''),
      nonSalary: isNonSalaryFigure(text, match.index, match[0].length),
    });
  };

  for (const m of leading) consider(m, m[1], m[2], m[3]);
  for (const m of trailing) consider(m, m[4], m[1], m[3]);
  for (const m of lpa) {
    if (hasNonAnnualCadence(m)) {
      nonAnnual ??= { raw: m[0].trim() };
      continue;
    }
    const lo = Number(m[1]);
    const hi = m[2] !== undefined ? Number(m[2]) : lo;
    if (!Number.isFinite(lo) || !Number.isFinite(hi)) continue;
    const { before, after } = figureContext(text, m.index, m[0].trimEnd().length);
    annual.push({
      index: m.index,
      min: Math.min(lo, hi) * LPA_MULTIPLIER,
      max: Math.max(lo, hi) * LPA_MULTIPLIER,
      open: isOpenLowerBound(before, after, m[2]),
      currency: 'INR',
      raw: m[0].trim() + (/^\s*\+/.test(after) ? '+' : ''),
      nonSalary: isNonSalaryFigure(text, m.index, m[0].length),
    });
  }

  annual.sort((a, b) => a.index - b.index);
  return {
    annual: annual.map(({ index, ...figure }) => figure),
    nonAnnual,
  };
}

/**
 * The user's walk-away number, from `compensation.minimum`.
 *
 * Absent is `null`. Present but unreadable ("TBD", "competitive", a negative
 * number) is returned with `value: null` and the raw text, so `scoreComp` can
 * say which it was: "no floor configured" and "the floor could not be read"
 * call for different fixes in config/profile.yml.
 *
 * @param {object|null} profile - Parsed config/profile.yml.
 * @returns {{value: number|null, currency: string|null, raw: string}|null}
 */
function profileFloor(profile) {
  const comp = profile?.compensation;
  const raw = comp?.minimum;
  if (raw === undefined || raw === null || String(raw).trim() === '') return null;
  const rawText = String(raw).trim();
  const declared = comp?.currency ? String(comp.currency).trim().toUpperCase() : null;

  // "18 LPA": `parseAmount` would strip "LPA" as a generic trailing 3-letter
  // code and read the floor as a bare 18, a number no posting fails to clear.
  const lpa = LPA_FLOOR_RE.exec(rawText);
  if (lpa) {
    const lo = Number(lpa[1]);
    if (Number.isFinite(lo)) {
      return { value: lo * LPA_MULTIPLIER, currency: declared ?? 'INR', raw: rawText };
    }
  }

  const parsed = parseAmount(rawText);
  const symbol = rawText.match(/[$€£¥]/)?.[0];
  return { value: parsed ? parsed.min : null, currency: declared ?? toCurrencyCode(symbol), raw: rawText };
}

/**
 * Score the posting's stated comp against the user's floor.
 *
 * Every path that cannot make a like-for-like comparison scores 4 (unknown):
 * no floor configured or none readable, no figure in the posting, only an
 * hourly/monthly figure, a different currency, or no figure large enough to be
 * an annual salary. There is no FX conversion here and there should not be: a
 * cross-currency comparison would be a guess wearing a number.
 *
 * Explicit bonuses, stipends and budgets are excluded before comparison.
 * Among the remaining comparable figures the LARGEST is the band; when it is
 * the top of a total-comp band, that top is what the tiers below compare.
 * Picking the largest can only err toward proceed. An
 * open-ended band ("$100k+") clears the floor when its start does and is
 * otherwise unknown: there is no top to call "below floor".
 *
 * @param {ReturnType<typeof extractJdComp>} comp
 * @param {ReturnType<typeof profileFloor>} floor
 * @returns {{score: number, evidence: string, unknown: boolean}}
 */
function scoreComp(comp, floor) {
  if (!floor) {
    return { score: UNKNOWN_SCORE, evidence: 'config/profile.yml states no compensation.minimum', unknown: true };
  }
  if (floor.value === null) {
    return {
      score: UNKNOWN_SCORE,
      evidence: `compensation.minimum "${floor.raw}" in config/profile.yml is not a figure this gate can compare against`,
      unknown: true,
    };
  }
  const figures = comp?.annual ?? [];
  const annual = figures.filter((f) => !f.nonSalary);
  if (figures.length > 0 && annual.length === 0) {
    return { score: UNKNOWN_SCORE, evidence: `the posting states only bonuses or other non-salary figures ("${figures[0].raw}")`, unknown: true };
  }
  if (annual.length === 0) {
    if (comp?.nonAnnual) {
      return {
        score: UNKNOWN_SCORE,
        evidence: `the posting states a non-annual rate ("${comp.nonAnnual.raw}"), not comparable with an annual floor`,
        unknown: true,
      };
    }
    return { score: UNKNOWN_SCORE, evidence: 'the posting states no compensation', unknown: true };
  }

  const comparable = annual.filter((f) => f.currency && floor.currency && f.currency === floor.currency);
  if (comparable.length === 0) {
    return {
      score: UNKNOWN_SCORE,
      evidence: `posting comp "${annual[0].raw}" is not in the profile currency (${floor.currency ?? 'unset'})`,
      unknown: true,
    };
  }

  const plausible = comparable.filter((f) => f.max >= floor.value * PLAUSIBLE_FLOOR_FRACTION);
  if (plausible.length === 0) {
    return {
      score: UNKNOWN_SCORE,
      evidence: `no stated figure ("${comparable[0].raw}") is large enough to be an annual salary against the ${floor.value} ${floor.currency} floor`,
      unknown: true,
    };
  }

  const band = plausible.reduce((best, f) => (f.max > best.max ? f : best));
  // One closed regional band cannot close an alternative with no comparable
  // maximum. A known option that clears the floor remains positive evidence.
  if (!band.open && band.max < floor.value && (comp?.nonAnnual
    || annual.some((f) => f.currency !== floor.currency)
    || comparable.some((f) => f.open))) {
    return {
      score: UNKNOWN_SCORE,
      evidence: 'the posting includes an alternative with no comparable annual maximum',
      unknown: true,
    };
  }
  if (band.open) {
    if (band.min >= floor.value) {
      return { score: 5, evidence: `stated band ("${band.raw}") starts at or above the ${floor.value} ${floor.currency} floor`, unknown: false };
    }
    return {
      score: UNKNOWN_SCORE,
      evidence: `the posting states only a lower bound ("${band.raw}") below the ${floor.value} ${floor.currency} floor, with no top to compare`,
      unknown: true,
    };
  }
  if (band.max < floor.value) {
    return {
      score: 1,
      evidence: `top of the stated band ("${band.raw}") is below the ${floor.value} ${floor.currency} floor`,
      unknown: false,
    };
  }
  if (band.max < floor.value * 1.1) {
    return {
      score: 3,
      evidence: `top of the stated band ("${band.raw}") is within 10% of the ${floor.value} ${floor.currency} floor`,
      unknown: false,
    };
  }
  return {
    score: 5,
    evidence: `stated band ("${band.raw}") clears the ${floor.value} ${floor.currency} floor`,
    unknown: false,
  };
}

// ── Profile and brief reading ────────────────────────────────────────

/**
 * Read the target roles a profile declares.
 *
 * @param {object|null} profile
 * @returns {{primary: string[], archetypes: string[]}}
 */
function profileTargets(profile) {
  const roles = profile?.target_roles;
  const primary = Array.isArray(roles?.primary)
    ? roles.primary.filter((r) => typeof r === 'string' && r.trim()).map((r) => r.trim())
    : [];
  const archetypes = Array.isArray(roles?.archetypes)
    ? roles.archetypes.map((a) => a?.name)
      .filter((name) => typeof name === 'string' && name.trim()).map((name) => name.trim())
    : [];
  return { primary, archetypes };
}

/**
 * Is this company on the priority override list?
 *
 * Case- and accent-insensitive, in any script. An entry also matches when it
 * appears as a whole phrase inside the supplied company ("Northwind Labs"
 * matches "Northwind Labs, Inc."), but never the reverse: a one-word
 * `--company` must not match a longer entry it merely prefixes.
 *
 * @param {string|null} company
 * @param {string[]} overrides
 * @returns {string|null} The matching entry, or null.
 */
function matchPriorityOverride(company, overrides) {
  const folded = foldForCompare(company);
  if (!folded) return null;
  const padded = ` ${folded} `;
  for (const entry of overrides ?? []) {
    const entryFolded = foldForCompare(entry);
    if (!entryFolded) continue;
    if (entryFolded === folded || padded.includes(` ${entryFolded} `)) return entry;
  }
  return null;
}

/**
 * Read `pipeline.prescore.gate_threshold`, saying whether it is usable.
 *
 * A score can only ever be 0-5, so a configured gate outside that range is not
 * a strict setting but a broken one that silently repurposes the gate: 6 skips
 * every posting that has evidence against it however slight, and -1 proceeds
 * on everything while the flag reads as enabled. The whole string has to be a
 * number: `Number.parseFloat("4.5garbage")` would read 4.5 and turn a typo into
 * a different gate with no warning. `--threshold` rejects an unusable value
 * loudly (it is a per-run typo); a config value falls back to the default
 * instead, because failing a whole pipeline run over one profile key would be
 * worse, but the CLI says so.
 *
 * @param {object|null} profile
 * @returns {{raw: unknown, value: number|null, valid: boolean}} `value` is null
 *   when the key is absent (valid) or unusable (invalid).
 */
function configuredThreshold(profile) {
  const raw = profile?.pipeline?.prescore?.gate_threshold;
  if (raw === undefined || raw === null || (typeof raw === 'string' && raw.trim() === '')) {
    return { raw: null, value: null, valid: true };
  }
  if (typeof raw !== 'number' && typeof raw !== 'string') {
    return { raw, value: null, valid: false };
  }
  const text = String(raw).trim();
  const parsed = typeof raw === 'number'
    ? raw
    : (/^\d+(?:\.\d+)?$/.test(text) ? Number(text) : NaN);
  if (!Number.isFinite(parsed) || parsed < 0 || parsed > 5) {
    return { raw, value: null, valid: false };
  }
  return { raw, value: parsed, valid: true };
}

/**
 * The gate threshold in force: `--threshold` > `pipeline.prescore.gate_threshold`
 * > DEFAULT_THRESHOLD.
 *
 * @param {object|null} profile
 * @param {number|null} [override]
 * @returns {number}
 */
function resolveThreshold(profile, override = null) {
  if (typeof override === 'number' && configuredThreshold({ pipeline: { prescore: { gate_threshold: override } } }).valid) return override;
  return configuredThreshold(profile).value ?? DEFAULT_THRESHOLD;
}

// ── Assembly ─────────────────────────────────────────────────────────

/**
 * Run one signal, turning any exception into an unknown rather than a crash.
 *
 * Fail-open is the design, and it has to survive a bug too: a regex that throws
 * on one pathological posting must not take the whole pipeline run with it, and
 * must not silently score that posting toward a skip either.
 *
 * @param {string} name
 * @param {() => {score: number, evidence: string, unknown: boolean}} fn
 * @param {string[]} warnings - Collected, printed once by the CLI.
 * @returns {{score: number, evidence: string, unknown: boolean}}
 */
function safeSignal(name, fn, warnings) {
  try {
    return fn();
  } catch (err) {
    const detail = err?.message ?? String(err);
    warnings.push(`the ${name} signal could not be computed (${detail}), scored as unknown`);
    return { score: UNKNOWN_SCORE, evidence: `signal failed: ${detail}`, unknown: true, failed: true };
  }
}

/**
 * Score one posting.
 *
 * @param {object} input
 * @param {string} input.jdText - Raw JD text.
 * @param {string} [input.cvText] - cv.md contents.
 * @param {object|null} [input.profile] - Parsed config/profile.yml.
 * @param {string|null} [input.title] - `--title` override.
 * @param {string|null} [input.company] - `--company`, for the priority list;
 *   a `Company:` line in the JD is the fallback.
 * @param {string[]} [input.priorityCompanies] - From `modes/_brief.md`.
 * @param {number|null} [input.threshold] - `--threshold` override.
 * @param {string[]} [input.warnings] - Pre-seeded fail-open warnings.
 * @returns {object} See the header for the shape.
 */
function prescore({
  jdText,
  cvText = '',
  profile = null,
  title = null,
  company = null,
  priorityCompanies = [],
  threshold = null,
  warnings = [],
}) {
  const notes = [...warnings];
  const jd = String(jdText ?? '');
  const knownCompany = (typeof company === 'string' && company.trim())
    ? company.trim()
    : preambleLabels(jd.split('\n')).company;

  // Title detection feeds two signals, so its own failure is handled here rather
  // than inside safeSignal: a null title makes both title and domain unknown,
  // which is the correct fail-open reading of "we could not tell what this
  // posting is for".
  let detected = null;
  let confidentTitle = false;
  let titleFailed = false;
  try {
    ({ title: detected, confident: confidentTitle } = detectTitleWithConfidence(jd, title, knownCompany));
  } catch (err) {
    titleFailed = true;
    notes.push(`the posting title could not be detected (${err?.message ?? err}), so title and domain scored as unknown`);
  }

  let hasTargets = false;
  const signals = {
    // profileTargets() is read INSIDE the guard, not hoisted above it: a profile
    // whose shape surprises us must degrade this one signal to unknown, not take
    // the whole run down.
    title: {
      ...safeSignal('title', () => {
        const targets = profileTargets(profile);
        hasTargets = targets.primary.length + targets.archetypes.length > 0;
        return scoreTitle(confidentTitle ? detected : null, targets);
      }, notes),
      weight: WEIGHTS.title,
    },
    requirements: { ...safeSignal('requirements', () => scoreRequirements(jdText, cvText), notes), weight: WEIGHTS.requirements },
    domain: { ...safeSignal('domain', () => scoreDomain(confidentTitle ? detected : null), notes), weight: WEIGHTS.domain },
    comp: {
      ...safeSignal('comp', () => scoreComp(extractJdComp(jdText), profileFloor(profile)), notes),
      weight: WEIGHTS.comp,
    },
  };

  let raw = 0;
  for (const signal of Object.values(signals)) raw += signal.weight * signal.score;
  const score = roundScore(raw);

  let gate = DEFAULT_THRESHOLD;
  try {
    gate = resolveThreshold(profile, threshold);
    if (threshold !== null && threshold !== undefined
      && (typeof threshold !== 'number' || !configuredThreshold({ pipeline: { prescore: { gate_threshold: threshold } } }).valid)) {
      notes.push('the threshold override is not a score between 0 and 5; using the configured or default threshold');
    }
  } catch (err) {
    notes.push(`the configured gate threshold could not be read (${err?.message ?? err}), using ${DEFAULT_THRESHOLD}`);
  }

  // Signals that actually argue against the posting: evidence, and below the
  // no-evidence-against baseline of 4.
  const negatives = SIGNAL_PRIORITY.filter((name) => !signals[name].unknown && signals[name].score < UNKNOWN_SCORE);

  // The dominant negative is the signal that cost the most weighted score, so a
  // skip line names the reason a human would have given. Ties break by
  // SIGNAL_PRIORITY, which is the iteration order here, and the comparison is
  // strictly `>` so the earlier signal keeps the slot.
  let dominantNegative = null;
  let worstLoss = 0;
  for (const name of negatives) {
    const loss = signals[name].weight * (5 - signals[name].score);
    if (loss > worstLoss) {
      worstLoss = loss;
      dominantNegative = { signal: name, reason: sanitizeField(signals[name].evidence) };
    }
  }

  // Verdict. The overrides below are rules on the VERDICT, not consequences of
  // the weights, so they hold at any threshold a user configures.
  const priorityHit = matchPriorityOverride(knownCompany, priorityCompanies);
  // The two inputs that define what "fit" MEANS here. Without a profile the gate
  // does not know which roles the user wants; without a CV it cannot tell which
  // requirements they already meet. Missing either is an operational failure, not
  // evidence against a posting, so the gate declines to filter at all rather than
  // filtering on the half it can still see.
  const missingInputs = [];
  if (!profile) missingInputs.push('config/profile.yml');
  // Targeting can live in modes/_profile.md instead. This gate has no parser
  // for that prose, so an empty YAML target list cannot authorize a skip.
  else if (!hasTargets) missingInputs.push('target_roles in config/profile.yml');
  if (!String(cvText ?? '').trim()) missingInputs.push('cv.md');

  let verdict;
  let override = null;
  let overrideReason = null;

  if (missingInputs.length > 0) {
    verdict = 'proceed';
    override = 'not-configured';
    overrideReason = `no usable ${missingInputs.join(' or ')}`;
  } else if (profile.pipeline?.prescore?.enabled !== true) {
    // Off by default, enforced here and not only in modes/pipeline.md: a gate
    // that filters when nobody opted in is the one outcome the flag exists to
    // rule out. The score and signals are still reported for inspection.
    verdict = 'proceed';
    override = 'disabled';
    overrideReason = 'gate disabled: pipeline.prescore.enabled is not true';
  } else if (priorityHit) {
    verdict = 'proceed';
    override = 'priority-list';
    overrideReason = `priority list: ${sanitizeField(priorityHit)}`;
  } else if (titleFailed || Object.values(signals).some((signal) => signal.failed)) {
    verdict = 'proceed';
    override = 'signal-failed';
    overrideReason = 'a signal could not be computed';
  } else if (score >= gate) {
    verdict = 'proceed';
  } else if (dominantNegative === null) {
    // Rule 1: a skip requires evidence. Every signal is unknown, so there is
    // nothing to skip on however low the arithmetic came out.
    verdict = 'proceed';
    override = 'no-evidence';
    overrideReason = 'no evidence against';
  } else if (negatives.length === 1 && negatives[0] === 'comp') {
    // Rule 2: comp cannot veto. It is the only signal arguing against this
    // posting, and posted comp is not reliable enough to end an evaluation.
    verdict = 'proceed';
    override = 'comp-only';
    overrideReason = 'comp cannot veto';
  } else {
    verdict = 'skip';
  }

  return {
    score,
    threshold: gate,
    verdict,
    title: detected,
    company: knownCompany,
    signals,
    dominantNegative,
    override,
    overrideReason,
    warnings: notes,
    discardLogged: false,
  };
}

export { prescore };
export { extractJdSkillsByClass, requirementsWithoutAllowances, classifySkillGaps, extractSkills, canonicalize, skillMentionedInText, collapseMarkdownLinks };
