# Beta checkpoint

Branch `stability` (local only; nothing pushed, merged or deployed). Update this file with each milestone.

## Done

| Step | Commit |
|---|---|
| Stability audit and beta plan | c54be0a |
| Research fixes: source ids never reused; products cite their own page; a mention is not shared method | 58e4440 |
| Stability F1–F5, F8: request timeouts incl. stalled bodies, polling abort, per-button busy, keep-alive dev proxy, cached and bounded PDF export, stemming cache | 95f66b5 |
| Capacity (MAX_CONCURRENT_REPORTS), monthly token budget, free models only, aggregate stats at /api/admin/stats | 7b05852 |
| Slide decks read as slides (titles, diagrams, charts, tables; agenda, team, branding left out) | 5ffed78 |
| Qualitative sections replace scores in the synthesis call (engine `qualitative`, methodology 2026-12-13.q1), with citation, role and wording checks; fixed-evidence fixture and tests | c4e8cf1 |

Archive of the scoring work: branch `archive/numerical-scoring`, tag `scoring-v2-final` (3fa4b38).

## Decision recorded: three calls kept, scoring removed

Merging the synthesis into the interpret call would write the report before the code verifies competitor
quotes, source identity and page reads, which would weaken citation accuracy. Following the owner's rule (keep a
third call rather than lose quality), the pipeline keeps understand → interpret → synthesise; the synthesis
call no longer produces criterion ratings and writes the five qualitative sections instead.

## Saved results (do not re-run)

- `private/originals-20261213/quality/runs_20261213.json.gz` (private, not in git):
  - `before_live`: the five live "before" reports (13 Dec 2026, old v2 engine, caches bypassed);
  - `before_live_runs`: their timings, tokens and calls;
  - `fixed`: same-evidence replays: `<key>_before` (recorded old synthesis), `<key>_after` (new synthesis),
    `velnora_before2` and `peak_before2` (old prompt run again, to measure run-to-run variation).
- `backend/tests/fixtures/live_before_20261213.json.gz`: the five runs' searches and model answers
  (understand, interpret, old synthesis, new synthesis `LLMSynthesisQ`) for offline tests.
- Scripts: `backend/scripts/quality_live_run.py`, `quality_replay.py`, `quality_metrics.py`.

Measured so far:

- Live before: 40–61 s, 17.6–20.8k tokens, all on Gemini.
- Same evidence, synthesis call: before 9.1–9.6k tokens and 15–22 s; after 6.5–7.5k tokens and 14–29 s.
- Retrieval and closest match: identical by construction.
- Checked quotes in the assessment evidence: before 1–12 per report; after 4–8 per report, at a higher rate.
- Watch item: the Velnora synthesis text is about 10% shorter than in the old runs (803 words, against 881 and 917).

## In progress

Done in 056298a. Next: live "after" runs (see HANDOVER.md, task 1).
`Analysis.tsx` score components → sections; then `app/report/pdf.py`.

## Pending

1. UI and PDF sections (above); old-report notice reworded.
2. Five "after" live runs (`quality_live_run.py`, outdir `after`), side-by-side table against `before_live`.
3. 512 MB memory benchmark (research + PDF ingestion + export at once), storage check, capacity estimate.
4. Full regression, browser end-to-end (CDP harness in the scratchpad `audit/` folder), final report with measured and estimated figures kept apart, plus blockers.


## Checkpoint 13 Dec 2026, about 16:45

- Done:
  - demo with sections (74d3118);
  - needs-from-papers fix (b95e283);
  - interpretation output limit (abd15c4);
  - memory benchmark (c10ae48): 128 MB server + 94 MB worker;
  - browser end-to-end test (passed);
  - live after runs: results in `docs/quality/LIVE_COMPARISON_20261213.md`, data in `private/originals-20261213/quality/runs_after_20261213.json.gz` (private, not in git).
- Tests: backend 725 passed, frontend 28 passed, types clean.
- Open:
  - latency re-measurement under normal provider conditions (all after runs were over 60 s while Gemini returned 503s);
  - the coverage watch item;
  - production steps for the owner.
- HANDOVER.md has the full detail.
