# Novelty rubric review: does one shared rubric tell contributions apart?

13 Dec 2026. Analysis only: no engine code changed, no live API calls. Scoring patches are paused.

> **Outcome:** approved with modifications and implemented the same day; see `docs/EVALUATION_V2_DESIGN.md` section 13. The implemented version differs from this proposal: 40/45/15 aggregation, "evidence-supported" and "proposed" originality (not "established"), no audience or unresolved-question axes, and a concrete-claim rule.

## 1. Summary

Yes, the shared novelty rubric fails to separate types and depths of contribution. On the
evidence recorded for them, GCACE (a statistical research proposal with a real methodological
question) and Velnora (an outcome-focused mentoring platform built from familiar parts) both
land at roughly 40-50. The causes are structural, not a matter of tuning:

1. One novelty taxonomy with one ceiling. Since commit 5893cff, "combination" is capped at 2 on
   every criterion. A bundle of app features and a synthesis of statistical methods that needs new
   theory are both "combinations", so both stop at the same ceiling.
2. One model label moves the score by about 20 points. GCACE scores 43 if the model calls it a
   combination and 65 if it calls it a new mechanism. Its contribution sits between the two.
3. The criteria are about methods and techniques. Commercial and social innovation (business
   model, delivery, service design) has no criterion of its own, so it lands in "integration" or
   "capability", or is classed as an "adaptation" and capped at 1.
4. A weighted sum over five criteria rewards breadth and penalises focus. A single strong new
   method with a proof sketch reaches only 60, because it scores low on "integration" and
   "application". A bundle of features scores something on every criterion.
5. One number mixes what the idea claims with what the evidence shows. An unsupported,
   jargon-heavy research idea can still reach 48 (provisional).

The proposal below uses two rubric families, research and commercial/social, with software and
hardware folded into commercial. Each family has one essential "advance over the closest work"
criterion plus four innovation axes, and only the two strongest axes count. It reports
**established** novelty (what the retrieved evidence supports) separately from **claimed**
novelty (what the idea would be if its claims hold). In the manual evaluation it separates GCACE
(58 established, 75 claimed) from Velnora (41 established, 50 claimed), and puts all 13 ideas
within or next to the range a careful reviewer would expect. It does not fix everything: see
section 6.

## 2. Method

- **The 13 ideas.**
  - Five recorded ideas: GCACE, Velnora, PEAKWATCH, food waste and Concept Desk. For these I used
    the stored evidence (live fixtures and recorded reports).
  - Eight unseen ideas chosen to probe failure modes. For these I state the closest existing work I
    assumed, from my general knowledge, not from retrieved sources.
- **Current rubric:** the rubric as on eval-v2 (5893cff).
  - Weights: core 35, method 25, integration 20, application 10, capability 10.
  - Novelty-type ceilings: incremental, combination and unclear 2; adaptation 1, but 2 for
    application; a combination's capability 1.
  - Ratings of 3 or 4 need a cited, compared baseline.
  - I rated each idea as a careful reviewer would, not as a generous model would. Where a generous
    model would reach a different number, I give that too.
- **Expert expectation:** my own judgement as a reviewer of where the idea's originality sits.
  It is a reference point, not ground truth. Nothing here was tuned to reach it.
- **Arithmetic:** score = weighted mean rating ÷ 4 × 100, the same as the engine.

## 3. Proposed category-specific novelty rubrics

### Common rules (both families)

- **Essential criterion: advance over the closest work (35%).** This is the gap between the idea
  and the closest work actually found. It cannot be rated above 1 without cited sources showing
  that work (the baseline).
- **Four innovation axes.** All four are rated and shown, but the score uses the mean of the two
  highest (65%). A focused contribution does not need to be new on every axis, and a bundle cannot
  add up many middling axes.
  - Score = 0.35 × advance + 0.65 × mean of the two highest axes.
  - This is deterministic, and it never goes down when any single rating rises.
  - Coverage: advance must be rated and at least two axes must be rated; otherwise the score is
    withheld.
- **Established vs claimed.**
  - Established novelty: a rating above 1 needs cited sources showing the baseline, and a rating
    above 2 needs, in addition, the new element named against that baseline. This is the main score.
  - Claimed novelty: the same ratings without the evidence requirement, labelled "if the
    proposal's claims hold". It is shown beside the main score, like the first-version vs
    full-vision split in feasibility.
- **Stated in every probe set:**
  - Technical complexity is not novelty.
  - An exact combination not found in the sources is not evidence of originality.
  - Failed or thin retrieval gives uncertainty, never originality (same rules as now: provisional
    or withheld, low confidence).
- **Research maturity** is reported as a label, not scored as novelty: concept / design with
  evaluation plan / preliminary results / validated results or proofs. It feeds potential (the
  research "experimental validation value" criterion) and differentiation (proposed vs
  demonstrated). It never raises novelty. This separates research potential from demonstrated
  publication readiness.

### 3.1 Research (category research; also research-type ideas in other categories, see section 6)

| Criterion | 0 | 1 | 2 | 3 | 4 |
|---|---|---|---|---|---|
| **Advance over cited prior work** (essential, 35%) | The closest cited work already does this. | A routine extension: new data, setting or parameters for a known method. | A clear but modest step: a known approach made to work where cited work says it does not, or a meaningful synthesis with partial precedent. | A substantive advance: cited work shows the limitation, and the idea names how it goes beyond it. | Opens a direction: cited work treats the question as unsolved or out of reach, and the idea gives a concrete way in. |
| *Axis* Methodological or resource contribution | Uses established methods as they are. | A routine adaptation of a method, or a small dataset of a familiar kind. | A non-routine modification, or a new dataset or benchmark that measures something not measured before. | A new method, estimator or procedure with properties the cited methods lack, or a benchmark with ground truth the field lacks. | A method family or resource that changes how the problem is studied. |
| *Axis* Theoretical or conceptual contribution | None. | Restates known theory. | A new formal framing or model of the problem. | New guarantees, bounds or identifiability results, at least as a precise claim with a route to proof. | A general result that applies beyond this problem. |
| *Axis* Unresolved question addressed | The question is answered in the cited literature. | A question of local interest only. | A question the sources mention but do not prioritise. | A question cited sources name as open or as a limitation. | A recognised central open problem. |
| *Axis* Non-trivial integration | None. | Methods used one after another without interaction (plumbing). | Methods connected with some adaptation; no specific obstacle named. | A specific technical obstacle in combining them is named (e.g. a validity, identifiability or compatibility issue) and a way through it is given. | The integration produces a property no component has, and its necessity is argued against cited work. |

### 3.2 Commercial and social impact (also software, SaaS, AI/ML products, consumer, hardware)

| Criterion | 0 | 1 | 2 | 3 | 4 |
|---|---|---|---|---|---|
| **Advance over closest alternatives** (essential, 35%) | An existing offering already does this for the same users. | The same as existing offerings, with minor differences (price, interface, packaging). | A noticeably different offering, but each difference has precedent. | A difference users would notice that cited alternatives show is missing, with the new element named. | A new category of offering; cited sources show no comparable alternative, and the searches worked. |
| *Axis* Product or capability innovation (including a technical mechanism) | Standard features. | Familiar features in a new mix. | An incremental capability beyond the alternatives. | A capability cited sources show is missing or limited, through a named new mechanism. Complexity alone does not qualify. | A capability cited sources describe as not currently possible. |
| *Axis* Service or delivery innovation | A standard channel and format. | A familiar format with small changes (shorter lessons, another language). | A different delivery design with precedent elsewhere (outcome-based journeys, cohort formats, assisted onboarding). | A delivery model that removes a documented barrier in a way cited alternatives do not. | A delivery model that changes who can be served at all. |
| *Axis* Business-model innovation | None described, or a standard model (subscription, ads, commission). | A known model with different prices. | A known mechanism (deposit-refund, revenue share, shared savings) brought to a market where it is uncommon. | A new way of capturing or sharing value that cited sources show is absent, with incentives that fit together. | A model that makes a previously uneconomic offer viable, argued against cited evidence. |
| *Axis* Audience or market innovation (adaptation, max 2) | The same users as the alternatives. | A closely related segment. | An underserved segment, where serving it needs real changes. | — (an adaptation is capped at 2 on this axis) | — |

### 3.3 Software and hardware: folded into commercial, not a third family

- A software or hardware product's novelty is a product or capability innovation (a new
  mechanism, sensing method or algorithm), a delivery innovation or a business-model innovation.
  The product or capability axis already holds technical mechanisms, and its anchors exclude
  complexity.
- A separate technical-innovation family would need its own anchors and calibration. Its main
  extra criterion would be "technical depth", which is the quantity most likely to be confused
  with novelty.
- Where a software or hardware idea's contribution is knowledge (a new algorithm meant for
  publication), the research family fits better. See the misclassification risk in section 6.

### 3.4 Differentiation

- Differentiation already behaves better than novelty: Velnora 51 vs GCACE 64 on the live evidence.
  Its four criteria apply to both families with category-specific wording.
  - Research: advantage over the closest cited work, limitations of prior work addressed,
    demonstrated vs proposed advantage (maturity), distinctiveness of approach.
  - Commercial: user-visible advantage, improvement over the closest alternatives, documented user
    problems addressed, distinctiveness.
- I would keep its weights and change only the anchor wording. Two rules:
  - Differentiation must not reuse the novelty ratings.
  - The proposed vs demonstrated caps stay as they are.
- The one real problem is overlap: "distinctiveness of approach" and novelty's advance criterion
  can count the same difference twice, across dimensions. That is allowed by the design (the
  dimensions are independent), but the anchors should say that distinctiveness is about how users
  or reviewers would tell the two apart, not how new the idea is.

## 4. Manual evaluation

Ratings are given as criterion=rating.

### 4.1 Recorded ideas (evidence stored)

**GCACE: confidence-sequence, audit-grounded monitoring with LLM judges (research)**
- Closest work: S44, confidence-sequence attribution of system vs judge drift with a human-labelled
  probe set. Also S46 (SPC with CUSUM/EWMA for LLM errors) and S45 (judge bias audit).
- From my general knowledge, not in the evidence: Page-Hinkley detectors already come with average run
  length guarantees (Shin, Ramdas and Rinaldo).
- What is left that is new:
  - treating the judge as a measurement system with Bland-Altman analysis;
  - combining doubly robust correction with sequential Page-Hinkley detectors while the instrument
    drifts and labels are scarce;
  - ShiftSuite, a benchmark with labelled change points.
- That is a real methodological question, partly anticipated by S44. Maturity: design with an
  evaluation plan, no results.
- **Current rubric**, as a combination: core=2, method=2, integration=2, application=0 (S44 serves
  the same domain), capability=1, so **43**. Labelled a new mechanism, the same answer gives
  core=3, method=3, integration=3, capability=2, so **65**.
- **Proposed, research family:**
  - advance=2: S44 covers attribution, and the Bland-Altman analysis and rectification layer is a modest,
    partly anticipated step.
  - method or resource=2: the method and ShiftSuite are not yet shown against a baseline.
  - theory=1: Page-Hinkley detector run-length guarantees exist; guarantees under rectification are only
    claimed.
  - unresolved question=3: S45 and S42 name judge unreliability as open.
  - integration=2: the obstacle (validity under a drifting instrument) is implied but not yet argued
    against S44.
  - Two highest axes (3, 2), so **established 58**. Claimed: advance=3, all axes 3, so **75**.
- **Expert expectation:** 55-65 established, clearly above Velnora. Not 75 until the
  rectified-detector validity argument and ShiftSuite exist.

**Velnora: first paying customer in 30 days (social impact)**
- Closest work: the retrieved sources include the Women Entrepreneurship Platform (S21), Mentorly
  (S13, including paid mentoring for non-profits), SkillSwap and peer-mentorship studies.
- From general knowledge, not in the evidence: outcome-focused bootcamps and accelerators, and
  partly refunded deposits as commitment devices, are known.
- New: a 30-day first-customer journey in regional languages for homemakers, and a ₹100 fee split
  into ₹50 cashback and ₹50 to the mentor.
- **Current rubric:** core=2, method=1, integration=2, application=1, capability=1, so **39**.
  The model's own live answer, replayed, gave **48**; before 5893cff it was 61.
- **Proposed, commercial/social family:**
  - advance=1: like existing mentoring and learning platforms, with an outcome focus.
  - product=1.
  - delivery=2: an outcome-based 30-day journey with precedent in bootcamps.
  - business model=2: deposit-refund and revenue share are known; they are uncommon in
    micro-mentoring. Mentorly shows paid mentoring.
  - audience=2: an underserved segment that needs regional languages and short lessons.
  - **Established 41.** Claimed: advance=2 if the first-customer outcome beats existing programs,
    so **50**.
- **Expert expectation:** 30-45. An incremental social-impact design whose value lies in delivery
  and execution, not invention.

**PEAKWATCH: automated glacial-lake and GLOF monitoring (research, applied)**
- Closest work, from general knowledge: automated Sentinel-2 lake mapping, depth-volume scaling and
  GLOF routing studies exist separately and in several combined pipelines.
- New: an end-to-end, reproducible pipeline with Bootstrap uncertainty carried from segmentation
  through routing.
- **Current rubric:** core=2, method=1, integration=2, application=1, capability=1, so **39**. The
  recorded stand-in answer gives 50.
- **Proposed, research family:** advance=1, method=1, theory=0, question=2 (uncertainty and
  automation are recognised gaps in the problem statement), integration=2, so **established 41**.
  Claimed: advance=2 and integration=3 (the error-propagation obstacle is named), so **58**.
  Theory=0 costs nothing, because only the two highest axes count.
- **Expert expectation:** 30-45. Valuable applied work; its originality is in integration and
  uncertainty propagation.

**Food waste prediction for college messes (AI/ML, so commercial)**
- Closest work, from general knowledge: canteen and cafeteria demand forecasting and food-waste
  measurement products (e.g. Winnow, Leanpath) and academic forecasting studies.
- **Current rubric:** core=1, method=1, integration=1, application=2, capability=1, so **28**.
- **Proposed:** advance=1; product=1, delivery=1, business model=0, audience=1, so **25**.
  Claimed: about **25-31**.
- **Expert expectation:** 15-30.

**Concept Desk: evidence-backed idea validation (software, so commercial)**
- Closest work, from general knowledge: AI idea validators, research agents and competitor-search
  tools.
- New: verified sources, criterion-level scores with honest uncertainty.
- **Current rubric:** core=2, method=1, integration=2, application=1, capability=1, so **39**.
- **Proposed:** advance=1; product=2 (evidence-graded scoring with withheld states is uncommon),
  delivery=1, business model=0, audience=1, so **33**. Claimed: advance=2, so **42**.
- **Expert expectation:** 25-40.

### 4.2 Unseen ideas (closest work assumed from general knowledge)

**Pet-owner to-do app with a mood journal (commonplace feature mix)**
- **Current rubric:** core=1, method=0, integration=1, application=1, capability=1, so **19**.
  A generous model's answer of 2 everywhere is capped to **48**.
- **Proposed:** advance=0; product=1, delivery=0, business model=0, audience=1, so **16**. The
  established ceiling with no baseline is 25.
- **Expert expectation:** 5-20.

**Ride-hailing for auto-rickshaws in tier-3 towns (audience adaptation)**
- **Current rubric:** core=1, method=0, integration=1, application=1, capability=0, so **16**.
- **Proposed:** advance=0; product=0, delivery=1, business model=0, audience=2, so **24**.
- **Expert expectation:** 5-20. The proposal is slightly high, because audience counts as one of
  the two highest axes. See section 6.

**Fine-tuning a known vision transformer on a new regional crop-disease dataset (incremental research)**
- **Current rubric:** core=1, method=1, integration=0, application=2, capability=1, so **22**.
- **Proposed:** advance=1; method or resource=2 (a new dataset), theory=0, question=1,
  integration=0, so **33**.
- **Expert expectation:** 20-35. The dataset is a real but modest contribution, and the current
  rubric has no place to credit it.

**New conformal method valid under feedback-loop dependence, with a cited baseline and a proof sketch (original research)**
- Baseline: weighted and covariate-shift conformal methods assume exchangeability or a known
  shift, and the cited work names feedback loops as open.
- **Current rubric:** core=3, method=3, integration=1, application=1, capability=3, so **60**.
  Integration and application drag a focused contribution down.
- **Proposed:** advance=3; method=3, theory=3, question=3, integration=0, so **75**.
  Maturity: preliminary (proof sketch).
- **Expert expectation:** 70-80.

**Microservices "Slack clone" with Kubernetes, event sourcing and end-to-end encryption (complex but unoriginal)**
- **Current rubric:** core=0, method=1, integration=1, application=0, capability=0, so **11**.
  A generous model that reads complexity as integration is capped to **48**.
- **Proposed:** advance=0; product=1, others 0, so **8**. The anchors state that complexity is not
  novelty.
- **Expert expectation:** 0-10.

**Shared-savings home energy audits: free audit, fee = 20% of metered savings for 12 months (business-model innovation, simple technology)**
- Closest work, from general knowledge: commercial energy service companies' shared-savings
  contracts, and on-bill "pay as you save" programs.
- **Current rubric:** it is an adaptation, so core is capped at 1: core=1, method=1,
  integration=1, application=2, capability=1, so **28**.
- **Proposed:** advance=1; product=1, delivery=2 (metered verification), business model=2 (a
  known mechanism in an uncommon market), audience=2, so **established 41**. Claimed: business
  model=3 and advance=2 if no household shared-savings offer exists, so **58**.
- **Expert expectation:** 35-50.

**Helmet crash sensor that alerts contacts (hardware)**
- Closest work, from general knowledge: consumer crash-detecting helmets and add-on sensors
  already exist.
- **Current rubric:** core=1, method=0, integration=1, application=0, capability=1, so **16**.
- **Proposed:** advance=0; product=1, others 0, so **8**.
- **Expert expectation:** 5-20.

**"Quantum-inspired federated blockchain consensus for LLM evaluation" (jargon-heavy research)**
- **Current rubric:** retrieval is thin, so the score is provisional. A careful reviewer gives 1s,
  so **25**; a generous model is capped to **48** (provisional).
- **Proposed:** advance=1; method=1, theory=0, question=1, integration=1, so **established 25**
  (provisional, low confidence). Claimed could reach 50 or more, but it is labelled "if claims
  hold".
- **Expert expectation:** 5-15.

### 4.3 Comparison

| Idea | Family | Current (careful) | Current (generous model, capped; approximate) | Proposed established | Proposed claimed | Expert |
|---|---|---|---|---|---|---|
| GCACE | research | 43 (65 if "new mechanism") | 43-65 | **58** | 75 | 55-65 |
| Velnora | social | 39 | 48 (live replay) | **41** | 50 | 30-45 |
| PEAKWATCH | research | 39 | 50 | **41** | 58 | 30-45 |
| Food waste | commercial | 28 | 30 | **25** | 31 | 15-30 |
| Concept Desk | commercial | 39 | 36-48 | **33** | 42 | 25-40 |
| Pet to-do + mood | commercial | 19 | 48 | **16** | 25 | 5-20 |
| Auto-rickshaw hailing | commercial | 16 | 30 | **24** | 24 | 5-20 |
| Crop ViT, new dataset | research | 22 | 48 | **33** | 33 | 20-35 |
| Novel conformal method | research | 60 | 60-70 | **75** | 75 | 70-80 |
| Slack clone, microservices | commercial | 11 | 48 | **8** | 8 | 0-10 |
| Shared-savings audits | commercial | 28 | 28 | **41** | 58 | 35-50 |
| Helmet crash sensor | commercial | 16 | 30 | **8** | 8 | 5-20 |
| Jargon research | research | 25 (provisional) | 48 (provisional) | **25** (provisional) | 50+ | 5-15 |

- **Inside the expert range:** 11 of 13 proposed-established scores are inside it, 2 slightly above.
  The current careful scores have 8 of 13 inside, and the outliers are the cases that matter
  (GCACE, conformal, shared savings, jargon; the Slack clone is 1 point above).
- **What the current rubric gives in practice:** a generous model, which is what the live runs
  showed, compresses 8 of 13 ideas into 43-50.

## 5. Where the current method fails, and whether the proposal fixes it

| # | Failure (example) | Fixed by the proposal? |
|---|---|---|
| F1 | One taxonomy and one ceiling: a methodological synthesis and a feature bundle are both "combinations" capped at 2 (GCACE 43 vs Velnora 39-48). | **Yes.** Research integration reaches 3 only with a named technical obstacle; commercial bundles sit at product=1. Depth comes from separate method, theory and question axes. |
| F2 | One model label moves GCACE by 22 points (43 vs 65). | **Mostly.** No single label gates every criterion; each axis has its own anchors. Still model-dependent, but per axis. |
| F3 | No home for business-model, delivery or service innovation (shared savings forced to "adaptation", capped at 28). | **Yes.** These are separate axes. |
| F4 | A weighted sum penalises focused contributions (conformal 60) and rewards breadth (bundles reach 48). | **Yes.** Only the two highest axes count; breadth adds nothing. |
| F5 | Application originality rewards a new audience for every category; it means little for research and is an adaptation for social ideas. | **Yes.** Removed from research; capped at 2 as the audience axis in commercial. |
| F6 | Claims and evidence mixed in one number (jargon 48 provisional, GCACE's claimed guarantees). | **Yes.** Established vs claimed scores; established needs a baseline above 1. |
| F7 | No assessment of theoretical contribution or of whether the question is open. | **Yes**, for research. |
| F8 | Datasets and benchmarks earn no credit (crop dataset, ShiftSuite). | **Yes.** Part of the method or resource axis. |
| F9 | My own commit 5893cff caused F1: it fixed "absence counts as originality" but introduced the shared ceiling. | Superseded. The type ceilings would be replaced by per-axis anchors and the baseline rule. |

## 6. New risks and remaining failures

- **Category misclassification.** Applying the wrong family changes the scale, not only the
  wording. PEAK is filed as research but is closer to applied engineering; an "AI/ML" idea can be
  a research method. Mitigations:
  - map user-confirmed categories as now;
  - add a model-reported "contribution kind" (knowledge vs offering) to the existing understand
    call, used only when the category is generic (ai_ml, software, other);
  - show which family was used;
  - never silently override a confirmed category.
- **Research ideas inflated by jargon.** Bounded for the established score: no baseline means at
  most 1 on advance, so at most 41 established (25 in my rating). The claimed score is unbounded
  by evidence and must be clearly labelled. It still relies on the model not accepting jargon at
  face value.
- **Gaming.** Under "two highest axes", a submitter can claim one axis strongly (e.g. "new
  theory"). The established score needs cited evidence above 1 and a named new element above 2,
  so this mainly moves the claimed score.
- **Audience adaptation slightly high (24 vs 5-20).** Audience counts as one of the two highest
  axes when nothing else is new. Option: the audience axis counts only if another axis is at
  least 1.
- **Applied research.** Not penalised for having no theory, thanks to the two-highest rule. But
  "unresolved question" depends on the problem statement, so an outside source should back it
  (rated established only with a citation).
- **Retrieval quality is still the ceiling.** Established novelty is only as good as the closest
  work found. GCACE's rating depends on S44 being found. Thin retrieval stays provisional with low
  confidence (unchanged rule).
- **Differentiation double counting** (section 3.4) needs anchor wording, not new criteria.
- **Cost.** The same five criteria per dimension and one family per report: no extra call, and the
  prompt grows by about 150-250 tokens for the second set of anchors. Showing the claimed score
  needs no extra model output, only one more per-criterion flag.

## 7. Confidence and evidence requirements

- **Research family:** needs paper searches to have worked. Abstract-only evidence keeps the
  confidence cap at medium. "Unresolved question" needs a citation to count as established.
- **Commercial family:** needs product or web evidence. App stores and product pages count as the
  baseline; marketing claims about one's own product do not count as evidence of a gap.
- **Both:**
  - Confidence uses coverage of the advance criterion's baseline: at least two on-topic compared
    solutions, as now.
  - The claimed score always carries low confidence and is never the headline.
  - Research maturity is reported, not scored, and never raises novelty.

## 8. Decisions needed

1. **Rubric families:** two families (research, commercial/social), with software and hardware
   folded into commercial (recommended), or a third technical family.
2. **Aggregation:** advance + mean of the two highest axes (recommended), or a weighted sum with
   category-specific weights.
3. **Scores shown:** established and claimed novelty side by side (recommended), or established
   only, with the claims in the text.
4. **Research maturity:** shown as a label and used by potential and differentiation
   (recommended), or a separate dimension.
5. **Audience axis:** counted only when another axis is at least 1, or as proposed.
6. **The novelty-type ceilings added in 5893cff:** keep them while this is reviewed, or revert
   them now. They cause F1; the baseline and thin-retrieval rules from the same commit should stay.
