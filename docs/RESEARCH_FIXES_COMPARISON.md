# Research fixes: five reports before and after

The five reports were generated on 12 Dec 2026 between 00:06 and 00:30 ("before", methodology 2026-12-11.3). They were re-run on the same day with the exact saved inputs ("after", methodology 2026-12-12.1). All runs used the live pipeline (Gemini, Groq, Tavily, GitHub, OpenAlex and Semantic Scholar) and the same budgets, caches and limits.

## Summary of the changes

| Area | Before | After |
|---|---|---|
| Cross-section contradictions | GCACE said S56 "lacks formal confidence-sequence guarantees", although S56's title is "…Confidence-Sequence Attribution…" | A deterministic check compares each "X lacks Y" claim with the cited source's title, its abstract and the report's other sections. A contradicted claim is rewritten as a hypothesis that names the source and says it was read from title and abstract only. |
| Claims about papers | Read from abstracts but worded as fact | A claim about what a paper proves, guarantees or does methodologically, when only the abstract was read, is downgraded and says so. Paper explanations say "Judged from the title and abstract only". |
| Novelty | "is novel", "uniquely combines", "fills the gap" | Novelty can only be a hypothesis: "…was not found in the sources searched, which is not evidence that it is new". It names the closest work and what to check against it. |
| Original idea and business model | Velnora MVP changed the money flow ("refunds half of the learner fee to the mentor after a verified first sale") and invented a "30-day guarantee" | The submitter's own money and constraint sentences are kept word for word under "From your submission". A recommendation that adds model words or figures the submitter did not use is marked "Extension beyond your submission: … (your own plan is unchanged)". |
| Unit economics | Velnora's ₹0 retained revenue not mentioned | A deterministic parser reads prices and payouts from the submission. If the business keeps ₹0 or less per payment, this appears in the executive summary, the final assessment, a high-severity risk and a "Unit economics" feasibility factor. |
| Business, service and social-impact ideas | Treated like software | A business lens covers financial sustainability, unit economics, operational feasibility, accessibility and customer acquisition. It is folded into the existing synthesis prompt; there is no extra call. |
| Research ideas | Guarantees conflated ("Type-I error control" for a method the submitter gave an ARL guarantee) | Each method's stated guarantee (ARL, Type I, confidence-sequence, coverage, FDR, unbiasedness) is read per clause. A sentence that gives a method a different guarantee gets a "(Check: …)" note, and a recommendation to keep them distinct is added. |
| Statement kinds | Not distinguished | Summary statements carry "From your submission:", "Evidence:", "Assumption:" or "Recommendation:". An assumption is always UNVERIFIED. The existing labels and UI are unchanged. |
| Papers | Ordered and selected largely by citations. Off-topic 6G, watermarking and federated papers were kept; the foundational DRE paper (web result S22) was excluded | One ranked pool across providers, with scholarly web results moved into it. Rank = relevance to the idea's components and domain; citations only break ties within 0.05. The best paper for each component is kept. A paper sharing only the method is "background". |
| Feasibility triggers | "datasets" set off custom model training; "category ai_ml" always meant language-model features | Training needs training intent (train, fine-tune, build a classifier or forecasting model). Negations are ignored. An AI/ML idea that predicts or classifies counts as model training, otherwise as a hosted language model. |
| Confidence | "high" whenever the searches succeeded | Weighted on component coverage .25, source quality .20, independence .15, relevance .15, consistency .10, full text read .10 and searches .05. Capped at medium when under half the idea's components are covered, and at low under a quarter. |

## Before and after, per report

✓ = present, — = absent. "Silent plan changes" are recommendations that change the submitter's model without being marked as extensions. The issue rows come from the same checks the regression tests use, run over the stored report JSON.

### Velnora (social impact)

| | Before | After |
|---|---|---|
| ₹0 retained per ₹100 payment stated | — | ✓ Executive summary: "Of each ₹100 … ₹50 returned as cashback and ₹50 compensates the mentor, so the business keeps ₹0 per payment before payment-processing fees, content, support and other running costs (calculated from your own figures)". Also in final assessment, a high risk and a "Unit economics: high" factor. |
| Feasibility factors | Mentor matching, regional content, cashback processing | Unit economics (high), Financial sustainability (high), Operational feasibility, Accessibility for audience, Customer acquisition |
| Silent plan changes | 4 (MVP refund flow, 50% cashback to mentor, revenue share, "30-day guarantee") | 0. The guarantee is now "Extension: 30-Day First-Customer Guarantee". The MVP keeps the ₹50 cashback and mentor payout as submitted. |
| Unhedged novelty | 1 | 0 |
| Confidence (similarity, differentiation) | high, high | low, low (components covered 0.2) |
| Statement kinds | none | 8 submission, 3 assumption, 1 evidence, 1 recommendation |

### GCACE (research)

| | Before | After |
|---|---|---|
| Contradiction with S56's own title | 1 | 0 (S56 was not retrieved in the live re-run; the replay of the recorded run shows the rewrite: "any difference from 'Who Drifted…' (S56) still has to be shown. An earlier draft said it lacks formal confidence-sequence guarantees, but its title mentions 'Confidence-Sequence'…") |
| Unhedged novelty ("is novel", "fills the gap") | 2 | 0 |
| ARL vs Type I conflations without warning | 2 | 0. The stack and a differentiation item still say "type-I error control" for Page-Hinkley detectors, but now carry "(Check: Your submission states average run length…)", and the final assessment says to keep the guarantees distinct. |
| Custom model training triggered by "probe datasets" | ✓ | — |
| Papers | Included 6G drift, watermarking, federated kernel tests | DRE and e-value papers; no 6G, watermarking or federated papers. Foundational DRE paper: see limitations. |
| Confidence | high, high, high | medium, medium, medium |

### PEAK Sentinel (research, geospatial)

| | Before | After |
|---|---|---|
| Unhedged novelty ("uniquely combines") | 1 | 0 |
| Papers | Two direct (both GLOF studies) | MSI glacial-lake segmentation (S5), lake-ice MSI method, MSI geosciences review as direct; GLOF modelling, inventory and flood segmentation as background |
| Confidence | medium, medium, high (research) | low throughout (components covered 0.4, no full text) |
| Statement kinds | none | 4 submission, 6 evidence, 1 assumption |

The live PEAK run was made while "geospatial" was briefly removed from the maps rule. It has since been restored, so PEAK triggers "Location and maps" again, as before.

### Predictive food-waste management (AI/ML)

| | Before | After |
|---|---|---|
| Feasibility rule from category ai_ml | Language-model features (wrong: it is a forecasting model) | Custom model training |
| Novelty | UNVERIFIED, worded as found | NOT_FOUND, "No source explicitly describes…" |
| Papers | Four "direct", including general forecasting papers | Two direct (cafeteria and food-demand forecasting); the rest background; a 155-citation review sits below more relevant papers |
| Confidence | high, high, medium, high | high, medium, medium, medium |

### Concept Desk (software)

| | Before | After |
|---|---|---|
| Issues found by the checks | none | none |
| Papers | One background (marketing AI review, 1,797 citations) | Seven background (literature-review automation, startup prediction); none direct, which fits a product idea |
| Confidence | high, high (similarity, differentiation) | high, high; components covered 0.67, full text read 0.71, so the evidence supports it |

## Usage: tokens, API calls and time

There are still 3 successful LLM calls per report (understand, interpret, synthesise), so no LLM calls were added. Gemini's synthesis model was out of its daily quota in every run, before and after, so synthesis used Groq.

| Report | Tokens before | Tokens after | Change | Time before | Time after |
|---|---|---|---|---|---|
| Concept Desk | 13,229 | 15,265 | +15% | 30 s | 28 s |
| Food waste | 14,070 | 14,954 | +6% | 32 s | 26 s |
| PEAK | 14,430 | 16,248 | +13% | 30 s | 29 s |
| Velnora | 12,051 | 14,145* | +17% | 29 s | 147 s first attempt (failed synthesis), 14 s retry |
| GCACE | 14,687 | 16,691* | +14% | 30 s | 146 s first attempt (failed synthesis), 15 s retry |
| **Total** | **68,467** | **77,303** | **+13%** | | |

\* Understand and interpret come from the first attempt; synthesis comes from the retry. The added tokens come from the longer prompts (ground rules, business lens, research guide) and the new digest fields (the submitter's commitments, unit economics, guarantees stated, components covered).

**Failed first attempts (recorded separately).**
- Velnora and GCACE: Groq returned "answer did not match the expected structure", then 429; OpenRouter timed out. Each report fell back to the template.
- I suspected the extra per-claim `kind` field I had added to the synthesis schema. I removed it (kinds are assigned deterministically anyway). The 90-second-spaced retries then succeeded first time.

**Unplanned extra usage.**
- Removing that field changed the synthesis cache key.
- A final no-cost pass to re-apply the last deterministic fixes therefore re-synthesised Concept Desk, Food waste and PEAK through OpenRouter: 14,500, 18,333 and 20,283 tokens, plus one Gemini interpret call of 6,862 tokens.
- Groq's daily quota is now used up for today. Those three OpenRouter reports are not used in this comparison.

**Searches per report (after; before in brackets).**

| Report | Tavily (web) live / cached | GitHub | OpenAlex | Semantic Scholar |
|---|---|---|---|---|
| Concept Desk | 4 / 3 (5 / 2) | 3 (2) | 3 (2 + 1 cached) | 1 failed (429), 2 skipped (same) |
| Food waste | 5 / 1 (4 / 0) | 2 + 1 cached (3) | 3 (3) | 1 failed, 2 skipped (same) |
| PEAK | 5 / 2 (6 / 0) | 3 (3) | 3 (3) | 1 failed, 2 skipped (same) |
| Velnora | 4 / 1 (6 / 0) | 3 (3) | 3 (3) | 1 failed, 2 skipped (same) |
| GCACE | 3 / 1 (4 / 0) | 2 + 1 cached (3) | 3 (3) | 1 ok, 1 failed, 1 skipped (1 failed, 2 skipped) |

Query budgets are unchanged (4 web, 3 GitHub, 3 academic, 3 official-site lookups, 8 full pages). Cached hits come from the 24-hour search cache, because some queries were identical to the before-runs.

## Regression tests

`backend/tests/test_research_fixes.py` runs offline. It replays the five recorded runs (`tests/fixtures/five_reports_20261212.json.gz`: saved searches and model answers) through today's pipeline and asserts general properties for every report, never one report's wording. The properties:
- No claim says a source lacks what its own title or abstract states.
- Novelty is only a hypothesis.
- The submitter's money and constraint sentences are kept verbatim, and any change to the plan is marked.
- A zero or negative margin is stated in the summary, the risks and the factors.
- Every summary statement has a kind; evidence has sources; an assumption is UNVERIFIED.
- No method's guarantee is replaced without a warning.
- The best paper for each component is kept.
- A more-cited but clearly less relevant paper never comes first.
- Confidence is not "high" when fewer than half the components are covered.
- Feasibility rules do not fire on datasets.

**Unseen examples.** These are made-up ideas and sources that no rule was written against:
- Unit economics in $, €, Rs and percentages, including a loss and a funding figure that must be ignored.
- Contradiction from a title and from another section.
- Paper claims read from the abstract only.
- Five novelty phrasings.
- ARL vs Type I vs coverage.
- Plan changes vs harmless additions.
- Citation ties.
- A foundational paper among look-alikes.
- Scholarly web pages joining the paper pool.
- Six training/no-training sentences.
- Confidence caps when every search succeeds but nothing covers the idea.
- Statement kinds.
- A full end-to-end social venture ("ShareCart": ₹40 = ₹30 + ₹10, so it keeps ₹0) with a model that tries to change the price.

Results: **backend 391 passed** (317 before this work, plus 74 new). **Frontend 10 passed**. `npm run build` succeeds. No existing test needed changing. The demo report was rebuilt under the new rules.

## Remaining limitations

1. **Search variance decides what can be checked.** The live GCACE re-run did not retrieve S56 ("Who Drifted…") or the foundational DRE paper, because the new per-method academic queries returned different results. The checks only work on what was retrieved, so a missing closest paper still means a weaker novelty comparison. The report now says that limit explicitly.
2. **Semantic Scholar is rate-limited (429) on almost every run** without an API key, so OpenAlex is effectively the only paper index.
3. **Papers are judged from title and abstract.** No PDF or full text of papers is read. Claims about methods, proofs or guarantees are therefore downgraded rather than confirmed.
4. **Relevance is lexical.** Domain and component matching use word stems, not embeddings. An off-topic paper that shares many words can still rank as background (in the recorded GCACE run the 6G paper scored 0.58 on domain).
5. **Statement kinds and novelty are detected from wording.** Unusual phrasing can slip through, although the tests cover many phrasings. LLM output varies from run to run, so the same idea can give different scores (food-waste similarity went 70 → 30 between runs).
6. **The unit-economics parser reads simple stated flows** ("pay ₹100 … ₹50 to …"). Multi-tier pricing, subscriptions with variable usage and costs stated only in prose are not modelled; the report then shows no economics claim rather than a wrong one.
7. **Groq synthesis occasionally fails schema validation.** Two of the first five runs failed this way. The fallback is the template report, and retries succeeded. This existed before (the prompt is long), but it is worth watching.
8. **Gemini's synthesis quota was exhausted all day**, so every synthesis, before and after, came from Groq. That makes the before/after comparison fair, but neither set shows Gemini's synthesis.

## Pre-merge verification (offline, no live AI or search calls)

### 1. Why food-waste similarity went from 70 to 30

The cause was the model's labels, not the scoring code.
- I fed the before-run's own evidence into today's scoring code. It gives 70 again.
- In the after run, the interpret step (Gemini) labelled HungerBox "indirect" instead of "direct". HungerBox's own page shows 3 of the 6 key features: predicting consumption, attendance and academic schedules.
- The model also left FoodLoop (S5, "Smart Hostel Food Management & Waste Reduction") out of the competitor list, although the search retrieved it. MealPe was not retrieved at all.
- With no direct competitor, the old rule fell to 30. Differentiation rose to 70, because the run also found one stated need, and opportunity followed it.

**Fix.** A competitor counts as close when its own page shows at least half of the key features, whatever the model calls it. Re-scoring the saved after run with the fix gives similarity 70, differentiation 50 and opportunity 50. That is consistent with the before run, and the one stated need explains the difference.

### 2. Determinism

The same recorded evidence and model answers, run three times through the full offline pipeline (food waste and GCACE), give identical scores, levels, confidence, labels, statement text and paper choice. The same holds for five repeats of the scoring alone. I found no source of randomness: nothing in the code reads the clock, uses random numbers, or depends on set or dict order. Run-to-run differences come only from live searches and from model answers.

### 3. Are novelty, differentiation and opportunity independent?

They are not fully independent.

| Score | Inputs | Category criteria |
|---|---|---|
| Similarity | Software, business, social impact, hardware and consumer: number of direct, indirect and close competitors (page text). Research: number of directly related papers. | Two rule sets only: research vs everything else |
| Differentiation | The same competitor (or paper) counts as similarity, read the other way round, plus one level if a source states an unmet need. Capped at 70. | Same two sets |
| Opportunity | Differentiation, capped at 30 if feasibility < 50. Only scored if a source states an unmet need. | Same for all |
| Novelty (text only, no number) | A hypothesis checked against the closest paper (research) or closest competitor (other categories) | Research vs other |

Two places double count:
- **Differentiation mirrors similarity.** Both come from the same competitor counts.
- **Opportunity counts a stated need twice.** The need decides whether opportunity is scored at all, and it already raised differentiation by one level.

Business, social-impact and consumer ideas use the same numeric rules as software. Their category-specific criteria (unit economics, sustainability, operations, accessibility, acquisition) appear in the feasibility factors and the text, not in these numbers. I have not changed any of this; it is a design decision for you.

### 4. Incomplete retrieval

**Before the fix**, failed searches could raise differentiation. With fewer competitors found, the absence of competitors pushed differentiation up, and confidence barely moved: the searches part weighs only 5%.

**Fixed:**
- If any planned search behind a score failed, confidence drops one level, and drops to low if fewer than half worked.
- Differentiation above 30 rests on not finding close competitors, so it is withheld if fewer than three quarters of the searches worked. The report says that closer products may have been missed.
- For research, one paper index that completed in full counts as a full search for differentiation.
- Similarity and research confidence are still lowered when Semantic Scholar fails, which is every run without a key.

Tests compare full evidence, half the searches failing, and nothing found. Differentiation never goes up and confidence always goes down.

### 5. Provider failures and template fallbacks

What was already in place:
- The report's first summary line and first limitation say when it is evidence-only.
- The PDF cover and every page footer say "EVIDENCE ONLY".
- The UI header shows the mode.

Problems I fixed:
- The reason was vague ("no configured language model could complete this step"). It now names each provider and why it failed, for example "gemini: daily quota used up; groq: temporarily rate limited; openrouter: request timed out". No keys appear; a test checks this.
- When only the writing step failed, the notice wrongly said that products and papers "were picked by simple rules". It now says that a language model chose them and only the summary, assessment, plan and advice come from templates.
- The UI label now reads "Evidence only: the AI writing step did not run (see the first line of the summary)".

Saved reports work this out from their own record of model calls.

**One gap remains:** the per-step record of model calls (which provider was used and why one failed) is stored with each report but not shown in the UI.

## Potential scoring: a stated need counts once, with category-aware criteria (methodology 2026-12-12.2)

This follows your decision to count a stated need only once.

- **Differentiation** comes only from how close the competitors are (for studies, how close the papers are). Stated needs no longer raise it.
- **Potential** (the `opportunity` score) no longer builds on differentiation.
  - **Commercial ideas** (software, hardware, consumer, services, social impact, business): potential comes from needs quoted from retrieved, independent sources, counting each site or author once. It is capped at 30 when technical feasibility is below 50, or when the submitter's own figures leave the business nothing per sale (Velnora's ₹0 of ₹100).
  - **Research ideas**: potential needs a retrieved paper that states the problem is unresolved. It reaches 70 only when papers from two or more author groups say so and at least three related papers were kept, which shows the question's significance. It is capped at 30 when methodological feasibility is below 50. Web demand does not count for a study.
- **What never counts as demand:** a need written only in the submission, or quoted from a page selling a solution. With no independent source, potential is not scored, and the report says why.

### Scores before and after

Scores are shown as value/confidence; "–" means not scored because the evidence was insufficient.

**The five recorded runs, replayed offline.** These are the same evidence and model answers at each commit. None of them contains a need quoted from an independent source, so potential stays unscored and nothing changes between the previous commit and today's.

| Report | Similarity | Differentiation | Feasibility | Research | Potential |
|---|---|---|---|---|---|
| Concept Desk | 70/med | 30/med | 50/med | 10/low | – |
| Food waste | 70/med | 30/med | 50/med | 50/low | – |
| PEAK | 70/med | 30/med | 50/med | 70/med | – |
| Velnora | 30/low | 50/low | 50/med | 50/med | – |
| GCACE | 70/med | 30/med | 50/med | 70/med | – |

**The live re-runs from this morning, re-scored offline from their saved evidence.** The arrow goes from the scores as the run produced them to the scores under today's rules.

| Report | Similarity | Differentiation | Potential | Why |
|---|---|---|---|---|
| Food waste | 30 → 70 | 70 → 30 | 70/med → 50/low | HungerBox counts as close. The one stated need now counts once, under potential only. |
| PEAK | 70 | 50 → 30 | 50 → – | Three direct papers give 30. The need came from a web page, not from a paper stating that the problem is unresolved. |
| Concept Desk, Velnora, GCACE | unchanged | unchanged | – | No independent need was quoted, so potential is not scored. |

### Tests

`tests/test_potential_scoring.py` uses unseen examples (a tutoring marketplace and a drift-detection study). It checks that:
- one stated need changes only potential, and potential never reads differentiation;
- a need that cites no retrieved source gives no credit;
- three pages from one site count as one source;
- no evidence means no score and low confidence, and failed searches lower confidence;
- a crowded market with proven demand can score similarity 90 and potential 70;
- a novel but hard idea gets potential capped at 30;
- a ₹0 margin caps commercial potential;
- research potential needs papers stating the problem is unresolved, and web demand does not count;
- the same evidence is judged differently for a study and a product.
