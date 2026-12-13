# Phase C evaluation

## Archived evidence

Baseline 8ff3f7a and Phase C used the five recorded submissions in test_qualitative.
Replay freezes query order so recorded source IDs keep their original meanings.
The planner has separate tests. No API tokens were used for replay. Recorded HTTP
429 responses are fixture data. These timings exclude retrieval and inference.

| Fixture | Retained before / after | Papers / repositories after | Explicit decisions before / after | Uncertain evidence entries after |
| --- | --- | --- | --- | --- |
| PEAKWATCH | 42 / 41 | 8 / 2 | 7 of 55 / 7 of 55 | 9 of 10 |
| Concept Desk | 32 / 32 | 6 / 8 | 26 of 43 / 26 of 43 | 2 of 7 |
| Campus food waste | 41 / 41 | 8 / 8 | 33 of 55 / 33 of 55 | 3 of 4 |
| GCACE | 19 / 14 | 8 / 3 | 23 of 46 / 23 of 45 | 11 of 11 |
| Velnora | 23 / 23 | 8 / 1 | 13 of 42 / 13 of 42 | 5 of 8 |

Five sections per report survived both times. Replay took 1.87 and 1.76 seconds
respectively in single measurements. Historical answers lack some background
decisions. The candidate pools differ, so the denominator change does not
demonstrate improved interpretation. Research volume alone cannot show relevance.

The reviewed identity subset in tests/test_phase_c.py has seven positive examples
and eight invalid attributions. Old precision was 7/15 and new precision was 7/7
within these controls. Recall stayed 7/7. Three negative controls are corrupted
numbered-list names, three repository names and two company or publisher
attributions. Correcting a bad label does not guarantee recovery of the underlying
product. Full product lists fell from 21 to 10. This selected regression set is
not an independent estimate of discovery recall or precision.

The GCACE judge-drift paper and campus meal forecasting study were classified
as direct work, while PEAK glacier hazard context was treated as background.
A method must be identifiable in a passage to count as a shared method.
Read the paper explanation alongside its role. Classification uses available
metadata, text and model judgments and can miss implicit cross-field connections.

Evidence occurrences fell from 46 to 40, with 31 and 26 checked quotations
respectively. Quotation presence and support for the attributed conclusion are
separate checks. Of the 40, 30 were flagged uncertain. This includes conservative
abstention on compound paraphrases and abbreviated excerpts. A short reference
to simulations, for example, may establish the count without establishing the
full intended application. These checks cannot establish entailment, measure
all unsupported narrative claims or certify independent performance.

## Live evaluation and cost

Two free-tier live runs used the same saved submission as the prior run.
No user text, IDs, evidence cache or generated reports are included here.

| Measurement | Prior | C first | C second |
| --- | ---: | ---: | ---: |
| Interpreted | 39/41 | 32/32 | 44/44 |
| Retained | 30 | 28 | 38 |
| Competitors | 10 | 1 | 4 |
| Sections | 5 | 5 | 5 |
| Understand tokens | 1946 | 1971 | 2072 |
| Interpret tokens | 13416 | 11929 | 13676 |
| Synthesis tokens | 12338 | 10305 | 7084 |
| Reported total | 27700 | 24205 | 22832 |
| Seconds | 104.33 | 84.03 | 63.89 |

The first run exposed an own-site article rejection. A product can now qualify
when the page explicitly describes its function. Live results changed between
runs, so these counts cannot isolate the fix. The second run interpreted 42 IDs
then only the two new official pages. That pass cost 2135 tokens. All model calls
succeeded on Gemini in the second run. The first used OpenRouter for synthesis
after Gemini failed and Groq was skipped. Each run encountered Semantic Scholar
rate limiting. Full model coverage does not imply complete retrieval.

The second run used more interpretation tokens than the prior run. Most total
savings were in synthesis, where both provider and content changed. The earlier
9659-token degraded result lacked successful interpretation. It is unsuitable as
a quality-equivalent cost target. Compact JSON schema sizes in characters are
5344 for the combined interpretation and 3266, 2028 and 1860 for web, paper and
repository batches. Splitting everything would duplicate instructions and can
increase total overhead. Batches omit their own rows from the cross-source index.
Synthesis shares product excerpts by ID and keeps the earlier source when
descriptions came from a different page. Submission and provenance instructions
remain for each independent request. Existing versioned caching remains in place.
Completion allowances are ceilings. These runs do not justify cutting them.

The last method and paraphrase refinements were checked offline against the
second run. Five weak papers were marked unrelated by the role function and
one additional paraphrase gained support. This is a component replay only.
The stored report has not been rewritten. No new provider, score, persistence
stage or paid routing was introduced.
