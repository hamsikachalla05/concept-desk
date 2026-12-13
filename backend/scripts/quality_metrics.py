"""Before/after metrics for one pair of reports (JSON)."""
import json, re, sys

def words(t): return len(re.findall(r"\w+", t or ""))

def claims(r):
    out = list(r["executive_summary"]) + list(r["problem_audience"]) + list(r["gaps"]) + list(r["final_assessment"]) + [r["novelty"]["statement"]]
    out += [s["rationale"] for s in r["differentiation"]]
    return out

def synth_text(r):
    parts = [c["text"] for c in claims(r)]
    parts += [f["note"] for f in r["feasibility"]["factors"]] + [x["risk"] + " " + x["mitigation"] for x in r["risks"]]
    parts += [r["mvp"]["summary"]] + r["mvp"]["features"] if r.get("mvp") else []
    return " ".join(parts)

def metrics(r):
    ids = {s["id"] for s in r["sources"]}
    cs = claims(r)
    m = {
        "sources": len(r["sources"]), "competitors": len(r["competitors"]), "papers": len(r["research"]),
        "papers_direct": sum(p["relationship"] == "direct" for p in r["research"]), "repos": len(r["open_source"]),
        "closest": (r.get("evaluation") or {}).get("closest_match"),
        "claims": len(cs), "verified_claims": sum(c["label"] == "VERIFIED" for c in cs),
        "claims_citing": sum(bool(c.get("source_ids")) for c in cs),
        "bad_ids": sum(1 for c in cs for i in c.get("source_ids", []) if i not in ids),
        "gaps": len(r["gaps"]), "strategies": len(r["differentiation"]), "risks": len(r["risks"]),
        "synthesis_words": words(synth_text(r)),
        "removed_by_checks": sum(1 for v in r["validation"] if re.search(r"removed|dropped|cut a claim", v["message"])),
    }
    if r.get("sections"):
        secs = r["sections"]
        ev = [e for s in secs for e in s["evidence"]]
        text = " ".join([s["assessment"] for s in secs] + [x for s in secs for x in s["limitations"] + s["recommendations"]]
                        + [s.get("proposed") or "" for s in secs] + [e["shows"] for e in ev])
        m.update({"assessment_words": words(text), "assessment_sources": len({e["source_id"] for e in ev} | set(re.findall(r"\bS\d+\b", " ".join(s["assessment"] for s in secs)))),
                  "evidence_items": len(ev), "quotes_checked": sum(e["quote_checked"] for e in ev), "roles_corrected": sum(bool(e.get("role_note")) for e in ev),
                  "recommendations": sum(len(s["recommendations"]) for s in secs), "limitations": sum(len(s["limitations"]) for s in secs),
                  "sections_by_model": sum(s["written_by"] == "model" for s in secs)})
    else:
        crit = [c for s in r["scores"] for c in s.get("criteria_detail", [])]
        text = " ".join([s.get("explanation", "") for s in r["scores"]] + [c.get("reasoning", "") for c in crit] + [x for s in r["scores"] for x in s.get("limitations", [])])
        ev = [e for c in crit for e in c.get("evidence", [])]
        m.update({"assessment_words": words(text), "assessment_sources": len({e["source_id"] for e in ev}), "evidence_items": len(ev),
                  "quotes_checked": sum(bool(e.get("quote_checked")) for e in ev), "recommendations": sum(bool(s.get("next_action")) for s in r["scores"]),
                  "limitations": sum(len(s.get("limitations", [])) for s in r["scores"]),
                  "scores": {s["key"]: s["value"] for s in r["scores"]}})
    return m

if __name__ == "__main__":
    for path in sys.argv[1:]:
        print(path.split("/")[-1], json.dumps(metrics(json.load(open(path, encoding="utf-8")))))
