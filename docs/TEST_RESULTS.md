# Test results

Run on 9 December 2026 in the build sandbox (Python 3.13, Node 22).

## Backend: `cd backend && pytest -v` → 55 passed

```
tests/test_api.py::test_health_lists_capabilities  PASSED
tests/test_api.py::test_submit_poll_report_pdf_bookmark_flow  PASSED
tests/test_api.py::test_desks_are_isolated  PASSED
tests/test_api.py::test_validation_errors  PASSED
tests/test_api.py::test_rate_limit  PASSED
tests/test_api.py::test_failed_run_reports_error_without_report  PASSED
tests/test_api.py::test_demo_report_is_labelled  PASSED
tests/test_hallucination.py::test_fake_competitor_name_not_in_source_is_dropped  PASSED
tests/test_hallucination.py::test_competitor_citing_unretrieved_source_is_dropped  PASSED
tests/test_hallucination.py::test_fabricated_paper_id_is_flagged  PASSED
tests/test_hallucination.py::test_unsupported_market_statistics_are_unverified  PASSED
tests/test_hallucination.py::test_invented_urls_and_source_ids_are_removed  PASSED
tests/test_hallucination.py::test_originality_claim_without_evidence_is_not_verified  PASSED
tests/test_hallucination.py::test_verified_claim_without_sources_is_downgraded  PASSED
tests/test_hallucination.py::test_verified_claim_with_unrelated_source_is_downgraded  PASSED
tests/test_hallucination.py::test_supported_claim_stays_verified  PASSED
tests/test_hallucination.py::test_not_found_never_carries_citations  PASSED
tests/test_hallucination.py::test_statistic_present_in_source_is_allowed  PASSED
tests/test_hallucination.py::test_claim_relying_on_broken_link_is_unverified  PASSED
tests/test_hallucination.py::test_duplicate_paper_from_two_indexes_is_cross_verified  PASSED
tests/test_hallucination.py::test_invalid_github_repository_url_is_rejected  PASSED
tests/test_hallucination.py::test_real_github_repository_url_is_verified  PASSED
tests/test_hallucination.py::test_broken_source_link_is_marked_unreachable  PASSED
tests/test_hallucination.py::test_results_with_missing_metadata_are_not_evidence  PASSED
tests/test_hallucination.py::test_no_llm_report_has_no_unsupported_verified_claims  PASSED
tests/test_pipeline.py::test_full_run_produces_every_section  PASSED
tests/test_pipeline.py::test_api_failure_is_recorded_and_disclosed  PASSED
tests/test_pipeline.py::test_auth_failure_stops_further_queries_for_that_provider  PASSED
tests/test_pipeline.py::test_missing_web_credentials_are_explicit  PASSED
tests/test_pipeline.py::test_nothing_found_is_not_found_not_original  PASSED
tests/test_pipeline.py::test_llm_failure_falls_back_to_evidence_only  PASSED
tests/test_pipeline.py::test_scores_are_reproducible_and_bounded  PASSED
tests/test_pipeline.py::test_heuristic_profile_generates_multiple_queries  PASSED
tests/test_pipeline.py::test_retry_then_success  PASSED
tests/test_pipeline.py::test_timeout_raises_safe_error  PASSED
tests/test_pipeline.py::test_github_adapter_parses_api_response  PASSED
tests/test_pipeline.py::test_semantic_scholar_adapter_parses_and_rate_limit_is_reported  PASSED
tests/test_pipeline.py::test_scores_are_withheld_when_evidence_is_missing  PASSED
```

`test_hallucination.py` covers the brief's section 8.8: fake competitor names, competitors
citing unretrieved sources, fabricated paper ids, unsupported market statistics, invented URLs
and source ids, "never been built" claims, unsupported VERIFIED claims, broken links, invalid
GitHub repository URLs, and results with missing metadata.

`test_research_quality.py` covers the review of the first live report: claims about the
submitted idea are never VERIFIED, absence claims are capped at INFERRED and hedged, off-topic
papers (dredging, chemical synthesis) are dropped and counted, feasibility areas need a trigger
word in the submission ("investigate" no longer triggers payments), and differentiation stays
near the middle when evidence is thin and inside 5-95 when it is strong.

## Frontend: `cd frontend && npm test` → 5 passed

```
 ✓ src/app.test.tsx > idea validation > needs only a title and description 2ms
 ✓ src/app.test.tsx > idea validation > enforces maximum lengths 0ms
 ✓ src/app.test.tsx > report view > labels demo data and renders all sixteen sections 221ms
 ✓ src/app.test.tsx > report view > shows unscored values honestly instead of a number 98ms
 ✓ src/app.test.tsx > report view > renders evidence labels with readable text 4ms
      Tests  5 passed (5)
```

Type check (`tsc -b`) and production build (`vite build`) pass.

## End-to-end in a real browser (headless Chrome)

Driven with Playwright against the running API and dev server:

| Flow | Result |
|---|---|
| Landing page renders, no console errors (1366px and 390px) | Pass |
| Submit with empty form shows inline validation for title and description | Pass |
| Submit a real idea → progress view → completed report | Pass |
| Missing credentials (no Tavily, no Gemini) shown before submit and in the report | Pass |
| All four sources failing (sandbox network policy) → report completes, failures listed, scores withheld, no invented content | Pass |
| Desk lists the analysis with status and headline | Pass |
| Example report renders with DEMO DATA banner; demo PDF downloads (7 pages, watermarked) | Pass |
| Mobile layout (390px) for landing and report | Pass |

### What could not be tested here

The sandbox's network policy blocked the research APIs (OpenAlex, Semantic Scholar, Tavily
unreachable; GitHub search returned HTTP 403 at the proxy), and no Gemini key was available.
So the adapters and the LLM client are tested against mocked responses that follow each
provider's documented format, and the end-to-end run above exercised the **failure** path for
real. A live run with real results has not yet been observed. See FEATURES.md.
