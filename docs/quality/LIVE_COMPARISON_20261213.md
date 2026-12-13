# Live before/after comparison, 13 December 2026

- **Before:** the v2 score engine, at about 13:30. Saved locally (private, not in git) in `private/originals-20261213/quality/runs_20261213.json.gz` as `before_live` and `before_live_runs`.
- **After:** the qualitative engine at commit 52604ed, at about 15:55.
  - GCACE and food waste were re-run after 11bfd04 (the interpretation output limit) at about 16:20.
  - Saved locally (private, not in git) in `private/originals-20261213/quality/runs_after_20261213.json.gz`.
- **Both sets:** one live run per idea, caches bypassed, all searches live.
- **Token cost of the after runs:** 229,048 tokens; the five first runs took 177,940 and the two re-runs 51,108.

## Measured results

For GCACE and food waste, the table uses the re-runs. In the first GCACE and food waste runs the interpretation ran past its
output limit, which cost 185 s / 67k tokens and 165 s / 48k tokens.

| | Concept Desk | GCACE | PEAKWATCH | Velnora | Food waste |
|---|---|---|---|---|---|
| Time, before → after | 51 → 79 s | 42 → 119 s | 40 → 118 s | 42 → 66 s | 61 → 130 s |
| Tokens, before → after | 20.3k → 17.8k | 19.1k → 25.3k | 18.5k → 24.8k | 17.6k → 19.7k | 20.8k → 25.8k |
| Sources kept | 32 → 37 | 19 → 35 | 42 → 39 | 23 → 24 | 41 → 48 |
| Products found | 10 → 5 | 1 → 7 | 2 → 3 | 2 → 1 | 6 → 5 |
| Papers (direct) | 6 (1) → 1 (0) | 8 (5) → 8 (2) | 8 (5) → 8 (0) | 8 (3) → 4 (0) | 8 (3) → 8 (3) |
| Repositories | 8 → 8 | 3 → 4 | 2 → 4 | 1 → 1 | 8 → 8 |
| Invalid source ids | 0 → 0 | 0 → 0 | 0 → 0 | 0 → 0 | 0 → 0 |
| Quotes found in the source / evidence items | 3/15 → 7/8 | 12/25 → 15/15 | 1/15 → 13/14 | 2/11 → 17/17 | 1/14 → 18/18 |
| Assessment words | 357 → 509 | 486 → 1,034 | 469 → 968 | 483 → 946 | 323 → 925 |
| Distinct sources cited in the assessment | 4 → 9 | 6 → 7 | 7 → 8 | 3 → 6 | 6 → 9 |
| Limitations / recommendations | 3/5 → 5/5 | 3/5 → 9/5 | 3/5 → 12/12 | 2/5 → 10/10 | 2/5 → 10/10 |
| Strategies / risks | 1/1 → 3/2 | 1/2 → 3/5 | 2/2 → 3/6 | 3/4 → 4/5 | 1/1 → 4/4 |
| Synthesis text words (Velnora length check) | 339 → 494 | 517 → 1,147 | 485 → 916 | 917 → 1,169 | 401 → 803 |

Same-evidence check: replaying the recorded "before" searches and answers through the current code gives the same retrieval,
papers (and direct papers), products and closest work for all five ideas (`tests/test_qualitative.py`, plus a manual replay at
11bfd04).

## Reading the results

- **Depth and citation accuracy: better in all five.**
  - The assessment is about twice as long.
  - Almost every evidence quote is found in the source's own text: 70 of 72, against 19 of 80 before.
  - No invented ids.
  - The Velnora length check passes: 1,169 words against 917.
- **Retrieval differs between any two live runs.** The searches are written by the understand call, which words them
  differently each time. The two runs of an idea share 0–20 source URLs. So the lower counts are not attributed to the new
  engine, because on the same evidence it gives identical results:
  - products: Concept Desk 10 → 5, Velnora 2 → 1;
  - papers: Concept Desk 6 → 1, Velnora 8 → 4.

  This is a **watch item**. The Concept Desk run's paper queries were weaker ("empirical research feasibility analysis"), and
  OpenAlex returned 2 results against 6.
- **Fewer papers labelled "direct".** Interpretation now rates the overlap of every paper, not only some, and the existing rule
  turns "direct" into "background" when the paper shares the domain but not the contribution. For example, GCACE's S40 was
  "direct" before and is rated problem 1, contribution 0 now. This is the stricter labelling the agreement study asked for. It is
  not lost coverage: the papers are still listed.
- **Latency: a regression, flagged.** Every after run was over 60 s. The causes are measured:
  1. The interpretation answer ran past its output limit on large evidence sets. This is fixed in 11bfd04: food waste
     interpretation took 85 s → 35 s and 48k → 26k tokens.
  2. Gemini was unreliable during the after runs (HTTP 503s, slow answers).
     - Synthesis on gemini-3.5-flash failed in 4 of 7 runs, 3 of them after waiting about 60 s. Each time it then succeeded on the
       OpenRouter free fallback in 17–26 s. Concept Desk's synthesis succeeded on Gemini but took 42 s, against 15–22 s before.
     - In the GCACE re-run every model failed to structure the idea, so it fell back to keyword extraction.

  The before runs had no failures. A re-measurement under normal provider conditions is needed before latency can be judged
  against the 30–60 s target.
