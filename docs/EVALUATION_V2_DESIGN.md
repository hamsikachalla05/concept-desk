# Evaluation Engine V2: design

Status: design written 12 Dec 2026 on branch `eval-v2`, then implemented on the same branch at the owner's request,
without a separate approval step. Every choice the specification left open is listed under
"Decisions made without approval" so it can be reviewed and reversed.

Nothing here is a validated measurement. Ratings are judgements against written anchors; weights,
thresholds and caps are unvalidated heuristics. Reports say so next to every number.

## Contents

1. Technical design
2. Rating anchors (generated from `backend/app/research/rubrics.py`, see appendix)
3. Mapping to modules and schemas
4. Cache and report migration
5. Offline test plan
6. API and token overhead
7. Known methodological limitations
8. Decisions made without approval
9. Edge cases and where each is tested
10. Open questions

---

## 1. Technical design

### 1.1 What changes, in one paragraph

Today five scores are computed from counts (competitors found, papers kept, keyword-triggered difficulties).
V2 replaces them with five independent dimensions (**Novelty, Similarity, Differentiation, Feasibility,
Potential**), each a fixed list of weighted criteria rated 0–4 against criterion-specific anchors, or marked
*insufficient evidence*. A language model supplies the ratings with reasons, source ids, an evidence status and
limitations; Python validates them and computes every number. Research relevance stops being a score; the
literature section and coverage analysis stay. There is no overall score.

### 1.2 Data flow (the three calls are kept)

```
submission ──► 1 understand (LLM) ──► profile + essential contributions C1..Cn + targeted searches
                                       │
             search (web, GitHub, OpenAlex, Semantic Scholar) within today's query budgets
                                       │
            ──► 2 interpret (LLM) ──► per retrieved solution: kind + overlap ratings on the five
                                       similarity criteria + which contributions it covers
                                       │
            Python: per-solution similarity, closest supported match, distributed coverage,
                    direct/indirect re-check, search coverage
                                       │
            ──► 3 synthesise (LLM) ──► report text (as today) + criterion assessments for novelty,
                                       differentiation, feasibility (MVP and full) and potential
                                       │
            Python: validate assessments, apply caps, weighted scores, coverage gate,
                    confidence per dimension, scored / provisional / withheld, next actions
```

Where each dimension is rated:

| Dimension | Rated in | Why there |
|---|---|---|
| Similarity | call 2 (interpret), per solution | Call 2 already reads every source next to the idea; rating overlap per source there costs ~40 output tokens a source and keeps comparisons independent of each other. |
| Novelty, Differentiation, Feasibility, Potential | call 3 (synthesise) | Call 3 already receives the evidence digest; it now also receives the per-solution comparisons and the rubrics. |

No fourth call is added. Section 6 gives the cost.

### 1.3 Contribution decomposition and targeted retrieval

Call 1 returns 2–6 **contributions**, each `{text, kind (problem | method | capability | application | outcome | integration),
essential, query}`. Python numbers them C1…Cn, keeps at least one essential (the first, if the model marks none),
and adds the named methods found deterministically in the submission (`components.py`, introduced with the PDF fixes).

Targeted searches stay inside today's budgets (6 web, 4 GitHub, 4 academic): for a research idea the academic
queries are one per essential contribution first, then the model's other queries; for other ideas, one web query per
essential contribution replaces the generic "best … tools" style queries, keeping the title query. No budget rises.

### 1.4 Per-solution comparison (similarity)

For every competitor, paper and repository it keeps, call 2 returns `overlap = {problem, contribution, methodology,
capability, outcomes}` (each 0–4 or null = unclear from the source) and `covers = [C ids]`.

Python then:

* computes each solution's whole-idea overlap with the similarity weights (null criteria excluded, never zero);
* the **closest supported match** is the solution with the highest whole-idea overlap whose essential criterion
  (core contribution overlap) is rated; the similarity score is that solution's overlap. More solutions can never
  raise the score unless one of them is closer;
* **distributed component overlap** = share of essential contributions covered by at least one solution, with the
  solutions per contribution. It is reported beside the score and feeds novelty's integration check, but is not
  added into similarity;
* re-checks "direct": a product stays direct only with problem ≥ 3 and (contribution ≥ 2 or capability ≥ 2); a
  paper only with contribution ≥ 2 or methodology ≥ 3. Otherwise it is shown as indirect / background, so sharing a
  domain is not enough.

### 1.5 Criterion assessment (call 3) and validation (Python)

Per criterion the model returns `{criterion, rating 0–4 | null, rating_full (feasibility only), status
(supported | submission_only | insufficient), reasoning, source_ids, quote, contradicting_source_ids,
benefit (proposed | demonstrated | n/a)}`, and per dimension `limitations` and `next_action`.

Validation, in order:

1. Unknown criterion keys are dropped; missing criteria become *insufficient*; ratings outside 0–4 or non-integers
   become *insufficient* (a broken rating is not trusted, and never becomes 0).
2. Source ids not in the report's registry are removed and logged as a validation flag; a "supported" criterion left
   with no valid source becomes `submission_only` if its basis allows a submission-only rating, else *insufficient*.
3. Basis rules: `comparison` criteria need at least one compared solution (else insufficient); `evidence_only`
   criteria need a valid source (else insufficient); `evidence` criteria rated from the submission keep the
   dimension provisional; `judgement` criteria may rest on the submission.
4. Double counting: within one dimension, the same `(source, quote)` may support only one criterion; later
   criteria lose that support (and are re-classified as in step 2).
5. Caps: a proposed (not demonstrated) benefit caps *improvement over closest alternatives* and hardware
   *performance benefits* at 2. Novelty *core contribution* is capped at `5 − max contribution overlap` of any
   compared solution (overlap 4 → at most 1; 3 → at most 2), and at 3 when fewer than 75% of the relevant searches
   worked. Each cap is shown on the criterion.
6. Contradictions: a criterion with contradicting sources, or a cap from step 5 that lowered a rating by 2 or more,
   counts as an unresolved contradiction for confidence.
7. Quotes: a quote is checked against the cited source's text. "Source exists" (the URL or index record was
   retrieved) and "claim checked" (the quote was found in it) are shown separately.

### 1.6 Deterministic scoring

For a dimension with criteria i, weights wᵢ and valid ratings rᵢ ∈ {0..4}:

```
coverage = Σ wᵢ over rated criteria              (insufficient criteria are excluded, never counted as 0)
score    = round(100 × Σ wᵢ·rᵢ / (4 × Σ wᵢ))     over rated criteria only
```

This is monotone (raising any rating never lowers the score), bounded 0–100, independent of criterion order,
and identical inputs give identical outputs. Displayed as a whole number.

### 1.7 Scored, provisional, withheld

| State | Rule (thresholds configurable, unvalidated) |
|---|---|
| **withheld** | an essential criterion is insufficient, or coverage < 0.40 (`EVAL_PROVISIONAL_COVERAGE`), or (novelty only) fewer than half of the relevant searches worked |
| **provisional** | not withheld, and any of: coverage < 0.60 (`EVAL_MIN_COVERAGE`); an essential `evidence` criterion rated from the submission only; novelty judged from abstracts only; 50–74% of relevant searches worked |
| **scored** | everything else |

A provisional score shows its number, the word *provisional*, which criteria were and were not assessed, and what
would change it. Withheld scores show no number, only why and what evidence would allow one.

### 1.8 Confidence (per dimension, independent of the score)

Weighted mean of six parts, each 0–1, over the sources the dimension's criteria cite (the compared solutions for
similarity):

| Part | Weight | Measure |
|---|---|---|
| Core contribution coverage | 30% | share of essential contributions those sources cover |
| Source quality | 20% | mean of the existing source-quality table (paper in two indexes 1.0 … unreachable 0.1) |
| Direct relevance | 20% | mean relevance, full marks at 0.6 |
| Source independence | 10% | distinct owners (sites, repository owners, first authors), full marks at 4 |
| Inspection depth | 10% | full text 1.0, opened page 0.6, abstract only 0.5, excerpt 0.3 |
| Evidence consistency | 10% | 1 − share of criteria with unresolved contradictions |

High ≥ 0.75, medium ≥ 0.5, else low. Caps (each can only lower it):

* novelty or similarity judged on abstracts only (no paper or page read in full) → at most medium;
* contribution coverage < 0.5 → at most medium; < 0.25 → low;
* missing critical evidence (an essential criterion rated from the submission only) → low;
* relevant search failures: any → one level lower; under half worked → low;
* any unresolved contradiction → low;
* provisional state → at most medium; no sources at all → low.

Failed retrieval is never evidence of novelty: it lowers confidence and can withhold novelty, and it never raises a
rating.

### 1.9 Feasibility, MVP and full vision

Every feasibility criterion is rated twice (`rating` for the MVP, `rating_full` for the full vision). Both get a
score and state; the headline is the MVP, the full vision is shown beside it. Keyword triggers (the `feasibility.py`
rules) no longer change any score; they are kept only as hints in the digest and the evidence-only text.

### 1.10 Potential by category

`rubrics.CATEGORY_RUBRIC`: research → research; hardware → hardware; social impact → social; SaaS and consumer →
startup; software and AI/ML → software; *other* → from the idea type (service and consumer product → startup). The
person's own category is never overridden. If the submission's structure says something else (for example a research
proposal filed as software, detected with the PDF-upload rules), the report says so and names the rubric used.
Potential never reads another dimension's score.

### 1.11 Next actions

Each dimension shows one recommended next action: the model's, if valid, otherwise a deterministic one built from
the state (withheld → "find evidence for: …", provisional → the unassessed criteria, scored → the lowest-rated
criterion's question).

### 1.12 Version flag

`EVALUATION_ENGINE=v2` (default on this branch) or `v1`. V1 code is unchanged and still runs with `v1`, so the
switch is reversible without a deploy of different code.

## 2. Rating anchors

All 45 criteria with their five anchors are in the appendix, generated from the code so the document and the
engine cannot drift apart. Insufficient evidence is used when: the basis needs compared solutions and none was
compared; an `evidence_only` criterion has no valid source; the source text does not let the model tell (similarity
criteria per source); or the model's rating is invalid.

## 3. Mapping to modules and schemas

| Area | File | Change |
|---|---|---|
| Rubrics and anchors | `backend/app/research/rubrics.py` (new) | criteria, weights, bases, anchors, category → rubric |
| Scoring engine | `backend/app/research/evaluation.py` (new) | validation, caps, weighted scores, coverage gate, confidence, next actions, per-solution similarity |
| V1 scoring | `backend/app/research/scoring.py` | unchanged; used when `EVALUATION_ENGINE=v1` |
| LLM call 1 | `backend/app/llm/prompts.py` `LLMProfile` | `contributions: list[LLMContribution]` (default empty) |
| LLM call 2 | `LLMCompetitor`, `LLMPaperNote`, `LLMRepoNote` | `overlap: LLMOverlap | None`, `covers: list[str]` |
| LLM call 3 | `LLMSynthesis` | `assessment: LLMAssessment | None` |
| Pipeline | `backend/app/research/pipeline.py` | contribution queries, store per-solution overlaps, V2 scores before and after synthesis |
| Schemas | `backend/app/schemas.py` | `Score` gains optional `engine, state, coverage, criteria_detail, confidence_parts, limitations, next_action, variants, closest_match, distributed`; `Report` gains `evaluation: Evaluation | None` (contributions, comparisons, literature coverage, rubric used, engine and schema version) |
| Settings | `backend/app/config.py` | `evaluation_engine`, `eval_min_coverage` (0.6), `eval_provisional_coverage` (0.4) |
| Notices | `backend/app/report/notices.py` | V1 reports flagged as earlier-engine results |
| PDF export | `backend/app/report/pdf.py` | per-score criterion table, weights, evidence, confidence, limitations, next action, state |
| Web report | `frontend/src/components/ReportView.tsx`, `lib/types.ts` | V2 score cards with breakdown; V1 rendering kept for old reports |

All new fields are optional with defaults, so stored V1 reports still load.

## 4. Cache and report migration

* `METHODOLOGY` becomes `2026-12-12.v2`. It is part of `PROMPT_VERSION`, so every cached model answer from V1 is a
  cache miss: no V1 answer can be read as a V2 assessment.
* Stored reports are never rewritten. A report whose `methodology` differs (or whose scores carry no `engine: v2`)
  shows the existing "earlier method" banner, now naming the engine, and the rerun button.
* The web report and the PDF render both: V2 cards when `score.engine == "v2"`, the V1 layout otherwise.
* Search caches are unaffected (they hold retrieved results, not judgements).
* With `EVALUATION_ENGINE=v1`, METHODOLOGY stays the V1 value, so switching back does not flag V1 reports.

## 5. Offline test plan

No test touches the network. Model answers are recorded or written into the test.

* **Engine unit tests** (`tests/test_evaluation_v2.py`): weights sum to 1; monotonicity (raising any one rating never
  lowers the score, property-checked over random rating vectors); weighting correctness (hand-computed cases);
  identical assessments → identical scores; criterion order does not matter; unknown ≠ zero; state thresholds at
  the boundaries; caps (proposed vs demonstrated, core-contribution overlap, search failures); invented source ids
  removed; double counting removed; contradictions lower confidence; confidence caps.
* **Scenario tests** (synthetic evidence + assessments): high similarity and high potential; high novelty and low
  feasibility; low novelty and high differentiation; research without commercial demand; missing or failed searches;
  many irrelevant competitors; one highly overlapping solution; separate sources covering different components;
  contradictory evidence; incorrect category; proposed vs demonstrated benefits; unsupported claims and invented ids;
  insufficient evidence; old report and cache compatibility. Each asserts a relation (for example "similarity is the
  closest match, not a count"), never a target number.
* **Edge cases** (section 9).
* **Pipeline replays**: the five recorded reports (Concept Desk, GCACE, PEAKWATCH, Velnora, food waste) run
  through the whole pipeline with V2. Their recorded searches are real; their V2 model fields did not exist when they
  were recorded, so the replays add stand-in model answers written by hand from the recorded evidence. Those test the
  mechanics (validation, gating, rendering) and are labelled as stand-ins; they say nothing about model quality.
  A check asserts most dimensions per fixture come out scored or provisional, not withheld.
* Existing V1 tests run with `EVALUATION_ENGINE=v1`; faithfulness tests also run with V2.

## 6. API and token overhead

Recorded runs (stored reports and fixtures, 11–12 Dec 2026):

| Call | Input tokens | Output tokens |
|---|---|---|
| understand | 740–1,060 (Gemini), 2,050 (Groq) | 430–610 |
| interpret | 4,650–6,430 | 1,000–2,020 |
| synthesise | 2,930–3,650 | 1,760–5,850 |
| **total per report** | | **≈ 13,000–19,000** |

V2 estimate per report:

| Addition | Tokens |
|---|---|
| call 1: contributions (input +150, output +250) | +400 |
| call 2: overlap per solution (~40 output × up to 20 solutions) + instructions (+350 input) | +900 to +1,150 |
| call 3: rubrics and comparisons in the prompt | +2,000 input |
| call 3: ~20 criteria × ~70 tokens + feasibility full-vision ratings + next actions | +1,600 to +2,000 output |
| **total** | **≈ +4,900 to +5,550 (≈ +30–35%)** |

Calls stay at three (plus the existing fallbacks). The daily model budget (`LIMIT_LLM_TOKENS_PER_DAY`, 250,000) is
unchanged, so roughly 13 full reports a day instead of 16 before reports become evidence-only. No budget is raised;
raising it is the owner's decision.

## 7. Known methodological limitations

* Ratings are a language model's judgement against anchors. Anchors make them checkable, not correct; two runs can
  rate differently. Python makes the arithmetic deterministic, not the judgement.
* Weights and the 60%/40% thresholds come from the specification and from judgement, not from data.
* Papers are mostly read as abstracts; most product pages as excerpts. Novelty and similarity rest on what the
  searches returned: a small, keyword-driven sample.
* Search results vary between runs, so the closest match can change.
* Contribution decomposition is done by the model; a wrong decomposition skews coverage and confidence.
* "Proposed vs demonstrated" relies on the model reading the submission's claims; the cap only applies where it says
  proposed.
* Confidence measures evidence completeness and consistency, not the probability that a rating is right.
* Stand-in answers in the fixture replays test the engine, not the model.

## 8. Decisions made without approval

| # | Decision | Rationale | To reverse |
|---|---|---|---|
| D1 | Similarity is rated per solution in call 2, other dimensions in call 3 | keeps three calls; per-source comparisons are independent | move overlap into call 3 |
| D2 | Similarity score = the closest supported match; distributed overlap reported, not scored | spec: more competitors must not raise similarity | `evaluation.similarity()` |
| D3 | Three states: scored, provisional, withheld; provisional from 40% coverage | owner: not every score may be withheld | `EVAL_PROVISIONAL_COVERAGE` |
| D4 | Essential criteria: novelty core contribution; similarity core contribution overlap; differentiation meaningfulness of advantages; feasibility technical implementability; potential the first criterion of each rubric | the criterion with the highest weight that a dimension cannot be judged without | `essential=` in `rubrics.py` |
| D5 | Criterion bases (comparison / evidence / evidence_only / judgement) | lets a reasoned judgement of the submission count while keeping evidence claims honest | `basis=` in `rubrics.py` |
| D6 | "Evidence of customer/user/unmet need" and research "unresolved limitations" need sources (evidence_only) | a need stated only by the submitter is not evidence | `basis=` |
| D7 | Proposed benefits cap at 2 on improvement and hardware performance | spec: distinguish proposed and demonstrated benefits | `proposed_cap=` |
| D8 | Novelty core contribution capped at 5 − max overlap; at 3 with under 75% of searches; withheld with under 50% | failed retrieval is not novelty; a near-identical solution bounds originality | `evaluation.novelty_caps()` |
| D9 | Feasibility headline = MVP; full vision shown beside it | an MVP is what a submitter can act on first | swap in `evaluation.py` |
| D10 | Category mapping in 1.10; SaaS and consumer use the startup rubric; AI/ML uses software | closest fit of the five rubrics | `CATEGORY_RUBRIC` |
| D11 | Keyword feasibility rules kept as hints only | spec: remove keyword complexity triggers from scoring | — |
| D12 | Invalid model ratings become insufficient, never 0 and never clamped | unknown must not be treated as a value | `evaluation.validate()` |
| D13 | V2 default on this branch, `EVALUATION_ENGINE=v1` reverts | reversible without code changes | config |
| D14 | Abstract-only inspection depth = 0.5 | an abstract states the contribution but not the details | `DEPTH` in `evaluation.py` |

## 9. Edge cases and where each is tested

| Case | Handling | Test |
|---|---|---|
| Empty or failed retrieval | comparison criteria insufficient; novelty withheld under 50% searches; confidence low | `test_failed_searches_*` |
| All criteria insufficient | withheld with the list of what is missing | `test_all_insufficient_is_withheld` |
| Weights after exclusions | renormalised over rated criteria; coverage reported | `test_weights_renormalise` |
| Model omits criteria | insufficient, not zero | `test_missing_criteria_are_not_zero` |
| Invented source ids | removed, flagged, status downgraded | `test_invented_ids_*` |
| Contradictory ratings | contradiction counted, confidence low | `test_contradiction_*` |
| Category mismatch | rubric from the person's category, note in limitations | `test_category_mismatch_is_noted` |
| Old reports and caches | V1 layout and banner; cache key changes | `test_old_reports_*` |
| Provider fallback mid-report | calls 2 and 3 from different models noted in limitations | `test_mixed_providers_noted` |
| Abstract-only evidence | novelty provisional, confidence ≤ medium | `test_abstract_only_*` |
| Duplicate sources across providers | merged before rating; one owner counted once | `test_duplicate_owner_counts_once` |
| Very long or very short ideas | contributions ≥ 1 always; prompt sizes bounded | `test_short_and_long_ideas` |
| Non-English text | arithmetic and gating are language-independent | `test_non_english_assessment` |
| Model returns no assessment (synthesis failed) | similarity still from call 2; others withheld with the reason | `test_synthesis_failure_*` |
| Ratings out of range or not integers | insufficient | `test_invalid_ratings` |

## 10. Open questions

1. Should consumer *services* use the startup rubric (current) or the software rubric?
2. Are the essential criteria in D4 right, especially *meaningfulness of advantages* (a judgement) for differentiation?
3. Should a user-confirmed category that the document contradicts be asked about before the run, instead of noted after?
4. Should the daily model budget rise by ~30% to keep the same number of full reports per day?
5. Should the full-vision feasibility, not the MVP, be the headline for research proposals?

---

## Appendix: rating anchors

(Generated from `backend/app/research/rubrics.py`.)

### Novelty

Higher means: more original than the solutions found. Rated in call 3 (synthesise).

* Failed or missing searches never raise novelty: without on-topic sources the comparison criteria are insufficient evidence.
* A rating is capped when a compared solution already overlaps the core contribution (see similarity).

| Criterion | Weight | Basis | 0 | 1 | 2 | 3 | 4 |
|---|---|---|---|---|---|---|---|
| **Core contribution originality** (essential)<br>How original is the idea's core contribution compared with the retrieved sources? | 35% | comparison | A retrieved source already delivers the same core contribution for the same problem. | Retrieved sources deliver the core contribution with only minor variations (parameters, interface, packaging). | The core contribution exists in retrieved sources, but in a different setting or with a clearly narrower scope. | Only parts of the core contribution appear in retrieved sources; the central claim or combination does not. | No retrieved source addresses the core contribution, although the searches worked and returned on-topic sources. |
| **Methodological originality**<br>How original is the method or approach compared with the retrieved sources? | 25% | comparison | The same method is established practice for this problem in the retrieved sources. | An established method with a routine adaptation. | A known method transferred from a neighbouring field, with precedent in the sources. | A substantive modification, or a combination of methods no retrieved source uses together. | A method not represented in the retrieved sources in any form. |
| **Non-trivial integration**<br>Does the idea combine its components in a way that needs real design work and gives more than the parts? | 20% | comparison | No integration: the components are used separately, as they are. | Components bundled side by side with no interaction between them. | Components connected through standard interfaces, as retrieved solutions already do. | Components adapted to work together; the design choices are not described in the retrieved sources. | The integration gives a capability no component has alone, and the sources treat the components only separately. |
| **Application originality**<br>How new is the application domain or audience for this kind of solution? | 10% | comparison | The same domain and audience are already served by retrieved solutions. | A closely related domain or audience is served. | A domain where the approach appears only rarely in the sources. | A domain where the retrieved sources show no use of the approach. | An application the retrieved sources explicitly describe as open. |
| **Capability originality**<br>Does the idea offer a capability the retrieved solutions do not? | 10% | comparison | Every capability is offered by retrieved solutions. | One minor capability is not seen in retrieved solutions. | An incremental capability beyond retrieved solutions. | A capability that retrieved sources show is missing or limited today. | A capability retrieved sources describe as not currently possible. |

### Similarity

Higher means: closer to an existing solution. Rated in call 2 (interpret), per solution.

* Each retrieved solution is rated on its own. The score is the closest supported match, so finding more solutions never raises it.
* Distributed overlap (different solutions covering different components) is reported separately and does not change the score.

| Criterion | Weight | Basis | 0 | 1 | 2 | 3 | 4 |
|---|---|---|---|---|---|---|---|
| **Core problem overlap**<br>Does the solution address the same problem? | 15% | comparison | A different problem. | A neighbouring problem. | The same problem area, but a different specific problem. | The same problem in a different setting or for a different audience. | The same problem for the same audience. |
| **Core contribution overlap** (essential)<br>Does the solution deliver the idea's core contribution? | 30% | comparison | None of the core contribution. | Touches one minor component of it. | Delivers a significant part of it. | Delivers most of it, differing in one significant aspect. | Delivers the same core contribution. |
| **Methodology overlap**<br>Does it use the same method or approach? | 25% | comparison | A different approach. | The same broad family of techniques. | The same main technique, with different key steps. | The same method with minor variations. | The same method. |
| **Functional capability overlap**<br>Does it offer the idea's key capabilities? | 20% | comparison | None of the key capabilities. | One key capability. | Some key capabilities (under half). | Most key capabilities. | All key capabilities. |
| **Intended outcomes overlap**<br>Does it aim at the same outcomes? | 10% | comparison | Different outcomes. | Related outcomes. | Partly the same outcomes. | The same outcomes, measured differently or at another scale. | The same intended outcomes. |

### Differentiation

Higher means: more clearly set apart from the alternatives found. Rated in call 3 (synthesise).

* Proposed benefits are capped below demonstrated ones: 'improvement over closest alternatives' cannot exceed 2 unless the benefit is demonstrated.

| Criterion | Weight | Basis | 0 | 1 | 2 | 3 | 4 |
|---|---|---|---|---|---|---|---|
| **Meaningfulness of proposed advantages** (essential)<br>How much do the idea's stated advantages matter to its audience? | 30% | judgement | No advantage is stated beyond what alternatives offer. | Cosmetic advantages only (branding, layout, small conveniences). | A convenience or efficiency gain of modest consequence. | An advantage that changes an important outcome for the audience. | An advantage that removes a key barrier that sources describe. |
| **Improvement over closest alternatives** (cap 2 if only proposed)<br>How much better than the closest retrieved alternative is the idea on what matters? | 25% | comparison | No better, or worse, than the closest alternative on the stated dimension. | A marginal improvement is claimed. | A proposed improvement on a dimension that matters, not yet demonstrated. | An improvement demonstrated (measured results or source evidence) on one dimension. | Demonstrated improvement on several dimensions, or a large demonstrated improvement. |
| **Addressing existing limitations**<br>Does the idea address limitations that sources document in existing solutions? | 25% | evidence | It addresses no limitation of existing solutions. | It addresses a limitation that no retrieved source documents. | It addresses a limitation one retrieved source states. | It addresses a limitation independent sources state. | It directly addresses a central limitation independent sources call unresolved. |
| **Distinctiveness of approach**<br>How different is the approach from the closest alternatives? | 20% | comparison | The same approach as the closest alternative. | A minor variation of it. | Different in one significant design choice. | A different approach to the same problem. | A fundamentally different approach. |

### Feasibility

Higher means: easier to carry out. Rated in call 3 (synthesise).

* Rated twice: for a minimal first version (MVP) and for the full vision. The headline number is the MVP.
* Keyword triggers no longer change this score; difficulties are judged per criterion.

| Criterion | Weight | Basis | 0 | 1 | 2 | 3 | 4 |
|---|---|---|---|---|---|---|---|
| **Technical implementability** (essential)<br>Can it be built with known techniques? | 30% | judgement | It depends on something not known to be possible. | It requires unsolved research problems to be solved first. | Possible, but needs significant R&D or rare specialist expertise. | Buildable with known techniques and moderate effort. | Buildable with standard tools and components. |
| **Data and resource availability**<br>Are the data, materials and resources it needs available? | 20% | evidence | Essential data or resources are unavailable. | They must be created at high cost. | Obtainable with significant effort or partnerships. | Mostly available; some collection needed. | Readily available. |
| **Implementation complexity**<br>How many hard, interacting parts does it have? (4 = simplest) | 15% | judgement | Many tightly coupled parts that are each hard. | Several hard parts. | Moderate complexity. | A few well-understood parts. | Simple. |
| **Cost and time**<br>What would it take in money and time? (4 = cheapest and fastest) | 15% | judgement | Far beyond a small team's means. | Large funding or years of work. | Months of a small team, with some spending. | Weeks to a few months, little spending. | Days to weeks, almost no cost. |
| **External dependencies**<br>How much does it rely on outside parties, platforms or approvals? (4 = least) | 10% | evidence | It depends on parties unlikely to cooperate, or on rules that block it. | Critically dependent on a single provider or approval. | Several external dependencies, with alternatives. | Few dependencies, all replaceable. | No significant external dependency. |
| **Validation feasibility**<br>Can it be tested whether it works? | 10% | judgement | No feasible way to test whether it works. | Testing needs a large-scale deployment. | Testable with significant effort. | Straightforward tests or pilots. | Can be validated quickly with existing benchmarks or users. |

### Potential (research)

Higher means: more worth pursuing as research. Rated in call 3 (synthesise).

* Commercial demand is not part of research potential.

| Criterion | Weight | Basis | 0 | 1 | 2 | 3 | 4 |
|---|---|---|---|---|---|---|---|
| **Problem significance** (essential)<br>How significant is the research problem? | 30% | evidence | Not recognised as relevant. | A niche, minor concern. | A recognised problem in a subfield. | An important problem cited by independent works. | A central problem the field or practitioners name as major. |
| **Proposed contribution value**<br>What would the contribution add? | 25% | judgement | Nothing beyond existing work. | An incremental confirmation. | A useful extension of existing work. | A substantive advance on a recognised question. | A contribution that would change practice or open a direction. |
| **Unresolved limitations**<br>Do sources show the problem is still open? | 20% | evidence_only | The sources show it solved. | Mostly solved, minor gaps. | Partly solved; one source acknowledges gaps. | Open, according to independent sources. | Widely described as open and important. |
| **Scientific or practical impact**<br>Who would benefit if it succeeds? | 15% | judgement | No one beyond the authors. | A narrow group. | A subfield or a group of practitioners. | A field or sector broadly. | Several fields or sectors, transformatively. |
| **Experimental validation value**<br>How informative would the planned tests be? | 10% | judgement | Untestable. | Results would be hard to interpret. | Testable with a clear outcome. | Well-designed tests that inform either way. | Decisive tests that also leave reusable artefacts (benchmarks, datasets). |

### Potential (startup)

Higher means: more promising as a venture. Rated in call 3 (synthesise).

* It does not forecast demand or success.

| Criterion | Weight | Basis | 0 | 1 | 2 | 3 | 4 |
|---|---|---|---|---|---|---|---|
| **Problem severity** (essential)<br>How painful is the problem for the audience? | 25% | evidence | Not a real problem for them. | A mild annoyance. | A recurring inconvenience with some cost. | A costly problem, documented by sources. | A severe, frequent problem independent sources document. |
| **Evidence of customer need**<br>Do sources show people want this? | 25% | evidence_only | Sources show people do not want it. | Indirect hints only. | One source states the need. | Independent sources state the need. | Independent sources show people paying for or actively seeking a solution. |
| **Value proposition**<br>How clear and strong is the offer? | 20% | judgement | No clear value. | Vague value. | Clear value, modest gain. | Clear value with a significant gain. | Compelling value that is hard to get elsewhere. |
| **Adoption potential**<br>How easily would the audience take it up? | 15% | evidence | Major barriers to adoption. | Significant switching costs. | Some barriers. | Few barriers. | Fits existing behaviour with almost no barrier. |
| **Economic sustainability**<br>Can it sustain itself on the submitter's own figures? | 15% | judgement | Loses money per sale on the submitter's figures. | Unclear path to revenue. | Plausible revenue, unproven margins. | Positive margins on the submitter's figures. | Strong margins with recurring revenue on the submitter's figures. |

### Potential (software)

Higher means: more useful and wanted. Rated in call 3 (synthesise).


| Criterion | Weight | Basis | 0 | 1 | 2 | 3 | 4 |
|---|---|---|---|---|---|---|---|
| **Usefulness** (essential)<br>How useful is it to its users? | 30% | judgement | Not useful. | Rarely useful. | Useful for occasional tasks. | Useful for frequent, important tasks. | Essential for its users' core work. |
| **Evidence of user need**<br>Do sources show users need this? | 25% | evidence_only | Sources show users do not need it. | Indirect hints only. | One source states the need. | Independent sources state the need. | Independent sources show strong, active demand. |
| **Workflow improvement**<br>How much does it improve how users work? | 20% | judgement | No improvement. | A minor convenience. | Saves noticeable time or effort. | Removes a significant step or failure. | Changes the workflow substantially for the better. |
| **Adoption potential**<br>How easily would users take it up? | 15% | evidence | Major barriers. | Significant switching costs. | Some barriers. | Few barriers. | Almost none. |
| **Extensibility**<br>Can it grow beyond the first version? | 10% | judgement | A dead end. | Little room to grow. | Some extensions. | Clear extensions. | A platform others could build on. |

### Potential (social impact)

Higher means: more likely to do good. Rated in call 3 (synthesise).


| Criterion | Weight | Basis | 0 | 1 | 2 | 3 | 4 |
|---|---|---|---|---|---|---|---|
| **Problem severity** (essential)<br>How serious is the problem for those affected? | 30% | evidence | Not serious. | Minor. | Moderate harm to some people. | Serious harm, documented by sources. | Severe, widespread harm independent sources document. |
| **Beneficiary impact**<br>How much would it improve beneficiaries' lives? | 25% | judgement | No improvement. | Marginal. | Noticeable for some. | Significant for many. | Transformative for many. |
| **Accessibility**<br>Can the people who need it actually reach and use it? | 20% | judgement | Out of reach for them. | Reachable by few. | Reachable with effort. | Readily reachable. | Designed around their constraints (cost, language, connectivity, ability). |
| **Evidence of unmet need**<br>Do sources show the need is unmet? | 15% | evidence_only | Sources show it is met. | Indirect hints only. | One source states it. | Independent sources state it. | Independent sources show it is unmet at scale. |
| **Sustainability**<br>Could it keep running? | 10% | judgement | Cannot continue. | Depends on one-off effort. | Needs continuing support. | A plausible funding or operating model. | A self-sustaining model. |

### Potential (hardware)

Higher means: more worth building. Rated in call 3 (synthesise).


| Criterion | Weight | Basis | 0 | 1 | 2 | 3 | 4 |
|---|---|---|---|---|---|---|---|
| **Problem significance** (essential)<br>How significant is the problem? | 25% | evidence | Not significant. | Minor. | Recognised by some users. | Important, documented by sources. | Major, documented by independent sources. |
| **Performance benefits** (cap 2 if only proposed)<br>How much better would it perform than what exists? | 25% | evidence | No better. | Marginal. | A proposed, plausible gain. | A demonstrated gain on one measure. | Demonstrated gains on several measures. |
| **Deployment usefulness**<br>How useful would it be once deployed in the field? | 20% | judgement | Not usable in practice. | Usable in narrow conditions. | Usable with support. | Usable widely. | Robust across intended conditions. |
| **Adoption potential**<br>How easily would users take it up? | 15% | evidence | Major barriers. | Significant barriers (cost, certification). | Some barriers. | Few barriers. | Almost none. |
| **Lifecycle sustainability**<br>Maintenance, repair, energy and end of life? | 15% | judgement | Unsustainable. | Costly to maintain. | Manageable. | Designed for maintenance. | Designed for repair, low energy and reuse. |


## 11. Changes after the first two live runs (12 Dec 2026)

**Where the scoring call's tokens went.** In the two live runs the third call reported 15.7k and 16.3k
output tokens. The answers themselves (saved in the local answer cache) were about 20.7k and 10.4k
characters, roughly 5.2k and 2.6k tokens; the criterion assessment was 8–9.5k characters of that,
of which per-criterion reasoning was the largest part (about 3k characters), then quotes, statuses,
dimension limitations and next actions. The other 10–13k output tokens were the fallback model's
hidden reasoning, billed as output. Gemini's own call (a thinking model with no thinking limit and no
output cap) ran out of time twice in a row, each time after the full 60-second timeout, because a
timeout was retried once.

**What changed.**

| Area | Before | Now |
|---|---|---|
| Criterion answer | criterion, rating, rating_full, status, reasoning (1-2 sentences), source_ids, quote (20 words), contradicting_source_ids, benefit; plus limitations and next action per dimension | id, rating, src, quote (15 words, evidence criteria only), why (25 words), against, benefit, full; status is derived (no rating = insufficient, sources = supported, else submission only); limitations, anchor text and next actions are generated in code |
| Contributions | a flat list with an "essential" flag (a model marked all six of GCACE's essential; a cap of three was a stop-gap) | core contributions, each with supporting components (C1, C1.1 ...); no fixed limit; coverage = mean over core contributions, a core one counting fully when a source addresses it, otherwise its components count for at most half of it |
| Required fields | overlap ratings, covers, contributions and the assessment were optional, so a model could skip them | required in the schema and in validation (null still allowed); an answer that leaves them out is repaired once or the next model is asked |
| Method overlap | the comparison call alone decided | when a source's own retrieved text names the idea's key components, its methodology and capability overlap cannot stay below 2 (one named) or 3 (two or more), and the contributions containing those components count as covered; it only raises, and the reason is shown |
| Paper text in the comparison call | best 450 characters | best 600 characters plus the idea's components the paper names |
| Output limits | none | per task: 2,048 / 4,096 / 8,192 tokens; Groq's cap is lowered to fit its 8,000-token request limit |
| Thinking | unlimited (Gemini); OpenRouter default | Gemini thinkingLevel low; OpenRouter reasoning effort low; dropped once if a model refuses the setting |
| Timeouts | 60 s for every call, retried once after a timeout | 30 / 45 / 60 s per task; a timeout is not retried (a quick 5xx still is) |
| Truncated answers | parsed as invalid, then a repair retry that would be cut off again | recognised from the finish reason and passed to the next model at once |
| Requests too big for a model | sent, refused (Groq HTTP 413) | estimated first and not sent |
| Excerpt-only evidence | capped confidence for novelty and similarity only | caps confidence at medium in every dimension |

These change no weights, cut-offs or anchors. The new confidence cap and the method check move
some numbers: GCACE's similarity from 52 to 69 in the live replay, because S44's own text names
two of GCACE's key components. Before/after tables are printed by
`pytest tests/test_evaluation_v2_live_replay.py -s` and `pytest tests/test_evaluation_v2_replay.py -s`.

## 12. Novelty calibration (13 Dec 2026)

**Diagnosis.** The second live Velnora run scored novelty 61: core contribution 3 ("combining 30-day
customer acquisition with a cashback split is not in sources"), methodological 2, integration 3 (from
the submission alone), application 1, capability 2. Several anchors rewarded absence rather than
difference: core 3 was "the central claim or combination does not appear", core 4 "no retrieved source
addresses it", integration 3 "design choices not described in the sources", application 3 "no use of the
approach in the sources". Any unseen bundle of familiar features met them, and integration could reach 3
on the submission alone. Weights were not the cause. The same pattern appears in the recorded stand-in
answers (PEAK, GCACE and Velnora rated core originality 3 for combinations).

**Changes.**
- Anchors at 3 and 4 now need a new mechanism, method or capability named against cited closest sources.
  Combinations of established features, incremental improvements and audience adaptations are described
  at 1-2. The core question and the prompt say an exact combination not found is not evidence.
- Each novelty criterion carries a novelty type from the model (new_mechanism, incremental, combination,
  adaptation, unclear; missing = unclear), with a per-criterion ceiling in Python: 2 for incremental,
  combination and unclear (1 for a combination's capability), 1 for adaptation (2 for application).
- A rating of 3 or 4 needs supported evidence citing a compared solution, and at least two on-topic
  compared solutions (same problem area or closer); otherwise it is capped at 2.
- Fewer than two on-topic compared solutions, or none addressing any core contribution, makes novelty
  provisional with confidence capped at low. Failed searches still withhold it.
- These are rules, not contradictions: they do not mark evidence as conflicting.

Tests: `tests/test_novelty_calibration.py` (commonplace mixes, adaptations, incremental changes, a new
mechanism with a baseline, unnamed kinds, submission-only and uncited high ratings, thin and off-topic
retrieval, monotonicity when sources are removed).

## 13. Novelty in two families (13 Dec 2026; methodology 2026-12-13.v2, evaluation schema 3)

Approved after the review in `docs/NOVELTY_RUBRIC_FINDINGS.md`, with the owner's modifications. It
replaces the shared novelty rubric and the novelty-type ceilings of 12 Dec in one change.

- **Families.** Research (advance over the closest existing work; methodological, theoretical or
  mathematical, data/benchmark/tool and non-trivial integration axes) and commercial and social
  (advance over the closest alternatives; product or capability, service or delivery, business-model
  axes). A category that names the kind of contribution decides (research → research; SaaS, consumer,
  social impact, hardware → commercial). Software, AI/ML and other use the understand call's
  `contribution_kind` (knowledge or offering), and failing that the idea type. The chosen rubric and
  the reason are shown with the score; a submission that reads otherwise is pointed out.
- **Aggregation.** 40% advance + 45% strongest axis + 15% one additional axis about an independent
  contribution (one tied to other contribution ids than the strongest). An axis the idea makes no
  contribution on is `applies: false` and left out; if no additional independent contribution
  applies, the 15% is shared proportionally. If one applies but could not be rated, the 15% stays
  unrated: coverage 85%, the score is provisional. Initial, unvalidated weights.
- **Two assessments.** Evidence-supported originality (the headline; ratings above 1 need cited
  sources, above 2 compared solutions showing what exists and at least two on-topic comparisons;
  overlap and failed-search caps; thin retrieval makes it provisional with low confidence; failed
  searches withhold it) and proposed originality (the same criteria rated "if the claims hold";
  never below the evidence-supported rating; not affected by retrieval). Both support insufficient
  evidence. The word "established" is not used.
- **Concrete claims.** The assessment carries `novelty_claim`: the contribution, how it differs from
  named existing approaches, and how it could be tested. If any is missing, every novelty rating
  on both assessments is capped at 1. Complexity, terminology, ambition, an unseen combination and a
  new audience alone are named in the anchors and prompt as not novelty; there is no audience axis.
- **Significance.** No "unresolved question" in novelty: it belongs to potential (research
  "unresolved limitations"), so it is not counted twice.
- **Research maturity** (concept, design, preliminary, validated) is a descriptive label from the
  submission, with what publication would still need. It changes no number.
- **Compatibility.** Saved reports keep their own scores and render as before; reports made with
  2026-12-12.v2 are marked as made with an earlier method. Cached model answers are keyed by the
  methodology, so old answers are not reused. An answer in the old novelty format is not mapped onto
  the new criteria: novelty is withheld and the unknown criteria are flagged.
- **Tests.** `tests/test_novelty_calibration.py`: the 13 calibration ideas (printed with -s) and
  unseen cases (focused mathematical contribution, substantive integration vs plumbing, business
  model with simple technology, ordinary bundles, unsupported claims, sparse literature), plus
  family selection, maturity, independence, proposed ≥ supported, monotonicity and retrieval.
