"""Plain statements of what a report is not, shown where nobody can miss them."""

from __future__ import annotations

from ..schemas import Claim, Report, current_methodology

EVIDENCE_ONLY = "This is an evidence-only report, not a complete AI analysis"
PARTIAL = "Part of the AI analysis did not run"
OUTDATED = "This report was made with an earlier method"


def evidence_only_notice(why: str, judged: bool = False) -> str:
    picked = ("A language model did choose the products and papers, but the summary, assessment, plan and advice come from standard templates."
              if judged else "Products and papers were picked by simple rules and the advice comes from standard templates.")
    return f"{EVIDENCE_ONLY}: {why}. {picked} Run it again later for a full analysis."


def _judged(report: Report) -> bool:
    """Did a language model compare the sources with the idea? Read from the report's own record of calls."""
    calls = getattr(report.generation, "calls", None) or []
    return any(c.task == "interpret" and c.outcome in ("ok", "cached", "shared") for c in calls)


def partial_notice(why: str) -> str:
    return f"{PARTIAL}: {why}. Products and papers were picked by simple rules instead, so treat those sections with care. Run it again later for a full analysis."


def outdated_notice() -> str:
    return (f"{OUTDATED}, which gave numerical scores. Concept Desk now writes a qualitative assessment instead; this report's "
            "scores are kept only as a historical record, not as a current assessment, and its evidence labels were less strict. "
            "Run it again for the current analysis.")


def is_outdated(report: dict | Report | None) -> bool:
    if report is None:
        return False
    made_with = report.get("methodology") if isinstance(report, dict) else report.methodology
    demo = report.get("is_demo") if isinstance(report, dict) else report.is_demo
    return not demo and made_with != current_methodology()


def with_notices(report: Report) -> Report:
    """Add the notices a saved report needs today. Safe to call twice."""
    if report.is_demo:
        return report
    out = report.model_copy(deep=True)
    said = " ".join(out.limitations.notes)
    needed = []
    if is_outdated(out):
        needed.append((OUTDATED, outdated_notice()))
    if out.mode == "evidence_only":
        needed.append((EVIDENCE_ONLY, evidence_only_notice("no language model wrote it", _judged(out))))
    for start, text in reversed(needed):
        if start not in said:
            out.limitations.notes.insert(0, text)
            out.executive_summary.insert(0, Claim(text=text, label="UNVERIFIED"))
    return out
