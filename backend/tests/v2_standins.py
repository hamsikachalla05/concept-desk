"""Stand-in model answers for the new Evaluation Engine V2 fields, for the five recorded reports.

The five fixtures (tests/fixtures/five_reports_20261212.json.gz) hold real searches and real model
answers from 12 Dec 2026, recorded before V2 existed, so they have no contributions, per-solution
overlap ratings or criterion assessments. The values below were WRITTEN BY HAND from those
recorded sources, following the anchors in app/research/rubrics.py, so that the replays exercise
the whole V2 pipeline offline: validation, caps, gating, confidence and rendering. They are not
model output and say nothing about how a model would rate these ideas. They were not tuned
towards any score.
"""

from __future__ import annotations

import copy

S, J, I = "supported", "submission_only", "insufficient"

# key -> (contributions, overlaps, assessment)
# contribution: (text, kind, essential, query)
# overlap: sid -> (problem, contribution, methodology, capability, outcomes, covers)
# assessment: dimension -> [(criterion, rating, status, source ids, rating_full, benefit)]
STANDINS = {
    "concept": (
        [("Evidence-backed research report on an idea from retrieved products, code and papers", "capability", True, "AI idea validation report competitors"),
         ("One search across products, GitHub repositories and academic papers", "method", True, "idea research products github papers search"),
         ("Originality and feasibility assessment with transparent scoring", "outcome", False, "idea originality feasibility scoring tool"),
         ("A recommended MVP for the idea", "capability", False, "startup MVP recommendation generator")],
        {"S11": (4, 3, 2, 3, 4, ["C1"]), "S2": (4, 3, 2, 2, 4, ["C1"]), "S5": (4, 2, 2, 2, 3, ["C1"]), "S8": (4, 2, 2, 2, 4, ["C1"]),
         "S7": (4, 3, 2, 3, 4, ["C1", "C3"]), "S13": (4, 2, 1, 2, 3, ["C1"]), "S17": (4, 2, 1, 2, 3, ["C1"]), "S4": (4, 2, 1, 2, 3, ["C3"]),
         "S1": (4, 2, 2, 2, 3, ["C1"]), "S9": (4, 3, 2, 2, 4, ["C1"]), "S12": (4, 2, 2, 2, 3, ["C1"]),
         "S40": (1, 0, 1, 1, 1, []), "S27": (3, 2, 2, 2, 3, ["C1"]), "S25": (2, 1, 2, 1, 2, []), "S24": (3, 2, 2, 2, 3, ["C1"])},
        {"novelty": [("core_contribution", 1, S, ["S7", "S9", "S2"], None, "n/a"), ("methodological", 2, S, ["S7", "S11"], None, "n/a"),
                     ("integration", 2, S, ["S11"], None, "n/a"), ("application", 1, S, ["S7", "S1"], None, "n/a"),
                     ("capability", 2, S, ["S7"], None, "n/a")],
         "differentiation": [("advantages", 2, J, [], None, "proposed"), ("improvement", 3, S, ["S7"], None, "proposed"),
                             ("limitations", None, I, [], None, "n/a"), ("distinctiveness", 2, S, ["S7", "S9"], None, "n/a")],
         "feasibility": [("implementability", 3, J, [], 3, "n/a"), ("data_resources", 3, J, [], 2, "n/a"), ("complexity", 2, J, [], 1, "n/a"),
                         ("cost_time", 3, J, [], 2, "n/a"), ("dependencies", 2, J, [], 2, "n/a"), ("validation", 3, J, [], 2, "n/a")],
         "potential": [("usefulness", 3, J, [], None, "n/a"), ("user_need", None, I, [], None, "n/a"), ("workflow", 3, J, [], None, "n/a"),
                       ("adoption", 2, S, ["S4", "S1"], None, "n/a"), ("extensibility", 3, J, [], None, "n/a")]},
    ),
    "foodwaste": (
        [("Predict daily mess food consumption from attendance, menu, schedules, weather and feedback", "method", True, "hostel mess food demand forecasting"),
         ("Recommend cooking quantities that cut waste without shortages", "capability", True, "cooking quantity recommendation food waste"),
         ("Use student feedback as a forecasting signal", "capability", False, "student feedback cafeteria demand prediction")],
        {"S11": (3, 3, 2, 2, 4, ["C1", "C2"]), "S17": (4, 2, 1, 2, 4, ["C2"]), "S5": (4, 3, 2, 3, 4, ["C1", "C2"]), "S9": (2, 1, 1, 1, 3, []),
         "S44": (3, 3, 3, 2, 3, ["C1"]), "S42": (3, 3, 3, 2, 3, ["C1"]), "S45": (3, 2, 2, 2, 3, ["C1"]), "S51": (2, 3, 3, 1, 3, ["C1"]),
         "S41": (2, 2, 3, 1, 2, ["C1"]), "S43": (2, 2, 2, 1, 2, ["C1"]), "S34": (3, 3, 3, 3, 3, ["C1", "C2"]), "S35": (3, 3, 2, 2, 3, ["C1"]),
         "S32": (3, 2, 2, 2, 3, ["C1"])},
        {"novelty": [("core_contribution", 1, S, ["S5", "S11", "S44"], None, "n/a"), ("methodological", 1, S, ["S44", "S42", "S51"], None, "n/a"),
                     ("integration", 2, S, ["S34"], None, "n/a"), ("application", 1, S, ["S5", "S17"], None, "n/a"),
                     ("capability", 1, S, ["S5", "S34"], None, "n/a")],
         "differentiation": [("advantages", 2, J, [], None, "proposed"), ("improvement", 2, S, ["S5"], None, "proposed"),
                             ("limitations", 2, S, ["S51"], None, "n/a"), ("distinctiveness", 1, S, ["S5", "S11"], None, "n/a")],
         "feasibility": [("implementability", 3, J, [], 3, "n/a"), ("data_resources", 2, J, [], 2, "n/a"), ("complexity", 3, J, [], 2, "n/a"),
                         ("cost_time", 3, J, [], 2, "n/a"), ("dependencies", 3, J, [], 3, "n/a"), ("validation", 3, S, ["S44"], 3, "n/a")],
         "potential": [("usefulness", 3, J, [], None, "n/a"), ("user_need", 3, S, ["S2", "S5"], None, "n/a"), ("workflow", 3, J, [], None, "n/a"),
                       ("adoption", 2, J, [], None, "n/a"), ("extensibility", 2, J, [], None, "n/a")]},
    ),
    "peak": (
        [("One pipeline joining MSI water segmentation, DEM filtering, volume estimation, uncertainty and inundation mapping", "integration", True,
          "automated glacial lake outburst flood hazard pipeline"),
         ("Adaptive Sentinel-2 MSI water segmentation with shadow masking", "method", True, "Sentinel-2 MSI glacial lake segmentation"),
         ("Bootstrap uncertainty for lake volume and outburst hazard", "method", False, "Bootstrap glacial lake volume uncertainty"),
         ("Downstream inundation mapping", "method", False, "GLOF inundation mapping model")],
        {"S6": (4, 2, 1, 2, 3, []), "S5": (3, 2, 2, 2, 3, ["C2"]), "S35": (3, 1, 2, 1, 3, ["C4"]), "S43": (4, 2, 3, 2, 3, ["C3", "C4"]),
         "S33": (3, 1, 1, 1, 2, []), "S37": (3, 1, 1, 1, 2, []), "S39": (1, 1, 2, 1, 1, []), "S40": (1, 1, 2, 1, 1, []),
         "S38": (1, 1, 2, 1, 1, ["C2"]), "S25": (1, 1, 3, 1, 1, ["C2"]), "S31": (1, 1, 3, 1, 1, ["C2"])},
        {"novelty": [("core_contribution", 3, S, ["S6", "S43", "S5"], None, "n/a"), ("methodological", 2, S, ["S43", "S25"], None, "n/a"),
                     ("integration", 3, S, ["S43", "S6"], None, "n/a"), ("application", 2, S, ["S6"], None, "n/a"),
                     ("capability", 2, S, ["S6"], None, "n/a")],
         "differentiation": [("advantages", 3, J, [], None, "proposed"), ("improvement", 3, S, ["S6"], None, "proposed"),
                             ("limitations", 2, S, ["S8"], None, "n/a"), ("distinctiveness", 2, S, ["S6", "S43"], None, "n/a")],
         "feasibility": [("implementability", 3, J, [], 2, "n/a"), ("data_resources", 3, J, [], 3, "n/a"), ("complexity", 2, J, [], 1, "n/a"),
                         ("cost_time", 3, J, [], 2, "n/a"), ("dependencies", 3, J, [], 3, "n/a"), ("validation", 2, J, [], 1, "n/a")],
         "potential": [("significance", 3, S, ["S37", "S43"], None, "n/a"), ("contribution_value", 3, J, [], None, "n/a"),
                       ("unresolved", 2, S, ["S33"], None, "n/a"), ("impact", 3, J, [], None, "n/a"), ("experimental_value", 2, J, [], None, "n/a")]},
    ),
    "velnora": (
        [("Guide women to a first paying customer within 30 days", "outcome", True, "women microbusiness first customer program"),
         ("Short regional-language lessons with practical assignments", "capability", True, "regional language microlearning entrepreneurship women"),
         ("Affordable peer mentorship paid per lesson with cashback", "capability", False, "affordable peer mentorship women entrepreneurs")],
        {"S6": (3, 1, 1, 1, 2, []), "S23": (3, 1, 1, 1, 2, []), "S34": (3, 1, 2, 1, 2, ["C3"]), "S35": (2, 1, 2, 1, 2, []),
         "S36": (2, 1, 1, 1, 2, []), "S25": (1, 1, 2, 2, 1, ["C2"]), "S33": (1, 0, 1, 1, 0, []), "S26": (1, 1, 2, 2, 1, ["C2"])},
        {"novelty": [("core_contribution", 3, S, ["S6", "S23", "S34"], None, "n/a"), ("methodological", 1, S, ["S34", "S25"], None, "n/a"),
                     ("integration", 2, S, ["S34", "S25"], None, "n/a"), ("application", 2, S, ["S6"], None, "n/a"),
                     ("capability", 2, S, ["S6", "S23"], None, "n/a")],
         "differentiation": [("advantages", 3, J, [], None, "proposed"), ("improvement", 3, S, ["S6"], None, "proposed"),
                             ("limitations", 2, S, ["S34"], None, "n/a"), ("distinctiveness", 2, S, ["S6", "S23"], None, "n/a")],
         "feasibility": [("implementability", 4, J, [], 3, "n/a"), ("data_resources", 3, J, [], 2, "n/a"), ("complexity", 3, J, [], 2, "n/a"),
                         ("cost_time", 3, J, [], 2, "n/a"), ("dependencies", 3, J, [], 2, "n/a"), ("validation", 3, J, [], 3, "n/a")],
         "potential": [("severity", 3, S, ["S34"], None, "n/a"), ("beneficiary_impact", 3, J, [], None, "n/a"), ("accessibility", 3, J, [], None, "n/a"),
                       ("unmet_need", 2, S, ["S36"], None, "n/a"), ("sustainability", 1, J, [], None, "n/a")]},
    ),
    "gcace": (
        [("Treat the LLM judge as a measuring gauge and quantify its error with Bland-Altman analysis", "method", True, "Bland-Altman analysis LLM judge measurement error"),
         ("Rectify judge scores with a small human-audit stream via doubly robust estimation", "method", True, "doubly robust estimation LLM evaluation"),
         ("Monitor true quality with confidence-sequence Page-Hinkley detectors", "method", True, "confidence-sequence Page-Hinkley detector drift monitoring"),
         ("Attribute alarms to the system, the judge or the inputs", "capability", False, "LLM judge change-point estimation"),
         ("ShiftSuite: drift scenarios with labelled change points", "outcome", False, "benchmark controlled drift LLM monitoring")],
        {"S8": (2, 0, 0, 1, 2, []), "S53": (2, 2, 3, 1, 2, ["C2"]), "S55": (3, 2, 3, 2, 3, ["C3"]), "S56": (4, 2, 2, 2, 3, ["C4"]),
         "S48": (2, 1, 2, 1, 2, ["C1"]), "S51": (1, 1, 3, 1, 1, ["C2"]), "S57": (1, 1, 3, 1, 1, ["C3"]), "S52": (2, 1, 3, 1, 2, ["C2"]),
         "S40": (3, 2, 2, 2, 3, ["C4"]), "S25": (1, 1, 3, 1, 1, ["C2"])},
        {"novelty": [("core_contribution", 3, S, ["S56", "S55", "S53"], None, "n/a"), ("methodological", 2, S, ["S53", "S55", "S48"], None, "n/a"),
                     ("integration", 3, S, ["S56", "S55"], None, "n/a"), ("application", 2, S, ["S56"], None, "n/a"),
                     ("capability", 2, S, ["S56", "S40"], None, "n/a")],
         "differentiation": [("advantages", 3, J, [], None, "proposed"), ("improvement", 3, S, ["S56"], None, "proposed"),
                             ("limitations", 3, S, ["S56"], None, "n/a"), ("distinctiveness", 3, S, ["S56", "S55"], None, "n/a")],
         "feasibility": [("implementability", 3, J, [], 2, "n/a"), ("data_resources", 2, J, [], 2, "n/a"), ("complexity", 2, J, [], 1, "n/a"),
                         ("cost_time", 3, J, [], 2, "n/a"), ("dependencies", 3, J, [], 3, "n/a"), ("validation", 3, J, [], 2, "n/a")],
         "potential": [("significance", 3, S, ["S56", "S48"], None, "n/a"), ("contribution_value", 3, J, [], None, "n/a"),
                       ("unresolved", 2, S, ["S56"], None, "n/a"), ("impact", 3, J, [], None, "n/a"), ("experimental_value", 3, J, [], None, "n/a")]},
    ),
}


# Novelty in the family rubrics (13 Dec 2026), written by hand from the same recorded sources:
# key -> (contribution kind, novelty claim, [(criterion, supported rating, status, source ids, proposed rating, applies, parts)]).
# Contribution ids follow the hierarchy built in v2_model (core C1.., supporting C1.1..).
NA = (None, I, [], None, False, [])
NOVELTY_V3 = {
    "concept": ("offering", {
        "contribution": "evidence-backed idea reports that cite retrieved sources and withhold unsupported scores",
        "differs": "AI idea validators such as S7 and S9 give unsourced verdicts and always give scores",
        "test": "compare report accuracy against expert reviews of a sample of ideas", "maturity": "n/a"},
        [("advance", 1, S, ["S7", "S9", "S2"], 2, True, ["C1"]), ("product", 2, S, ["S7", "S11"], 2, True, ["C1"]),
         ("service", 1, S, ["S7"], 1, True, ["C2"]), ("business", *NA)]),
    "foodwaste": ("offering", {
        "contribution": "forecast mess consumption from attendance, menu, timetable, weather and student feedback",
        "differs": "S5 and S11 forecast canteen demand from sales history without academic calendars or feedback",
        "test": "compare waste and shortages against current cooking quantities over one semester", "maturity": "n/a"},
        [("advance", 1, S, ["S5", "S11"], 1, True, ["C1"]), ("product", 1, S, ["S44", "S42"], 2, True, ["C1"]),
         ("service", 1, S, ["S34"], 1, True, ["C2"]), ("business", *NA)]),
    "peak": ("knowledge", {
        "contribution": "an automated MSI pipeline carrying Bootstrap uncertainty from lake mapping to inundation mapping",
        "differs": "S43 and S6 map lakes or route floods separately, without uncertainty carried between stages",
        "test": "compare mapped areas and hazard ranges with field surveys and optical maps", "maturity": "design"},
        [("advance", 1, S, ["S6", "S43"], 2, True, ["C1"]), ("method", 1, S, ["S43", "S25"], 1, True, ["C2"]),
         ("theory", *NA), ("resource", *NA), ("integration", 2, S, ["S43", "S6"], 3, True, ["C1", "C1.1"])]),
    "velnora": ("offering", {
        "contribution": "a 30-day journey to a first paying customer, with a fee split into cashback and mentor pay",
        "differs": "S6 and S23 teach entrepreneurship without a customer target or a partly refunded fee",
        "test": "pilot: share of learners with a paying customer within 30 days against a course", "maturity": "n/a"},
        [("advance", 1, S, ["S6", "S23"], 2, True, ["C1"]), ("product", 1, S, ["S34"], 1, True, ["C2"]),
         ("service", 2, S, ["S6", "S34"], 2, True, ["C1"]), ("business", 2, S, ["S23"], 2, True, ["C1.1"])]),
    "gcace": ("knowledge", {
        "contribution": "confidence-sequence monitoring of LLM quality from judge scores rectified by a small human audit, with agreement studies",
        "differs": "S56 attributes drift with probe sets; S55 and S53 neither rectify judge error nor measure judge repeatability",
        "test": "ShiftSuite: detection delay, false alarms and estimation accuracy with labelled change points", "maturity": "design"},
        [("advance", 2, S, ["S56", "S55"], 3, True, ["C2", "C3"]), ("method", 2, S, ["S53", "S55"], 3, True, ["C2", "C3"]),
         ("theory", 1, S, ["S56"], 3, True, ["C3"]), ("resource", 2, S, ["S56"], 3, True, ["C1.2"]),
         ("integration", 2, S, ["S56", "S55"], 3, True, ["C1", "C2", "C3"])]),
}


def _overlap(t):
    p, c, m, cap, o, _ = t
    return {"problem": p, "contribution": c, "methodology": m, "capability": cap, "outcomes": o}


def v2_model(key: str, recorded: dict) -> dict:
    """The recorded model answers plus the hand-written V2 fields, in the compact answer format."""
    contributions, overlaps, assessment = STANDINS[key]
    model = copy.deepcopy(recorded)
    # Each essential contribution is a core contribution; the rest support the first core one.
    cores = [{"text": t, "kind": k, "query": q, "supporting": []} for t, k, e, q in contributions if e]
    for t, k, e, q in contributions:
        if not e:
            cores[0]["supporting"].append(t[:80])
    kind, claim, novelty = NOVELTY_V3[key]
    model["LLMProfileV2"] = {**model["LLMProfile"], "contributions": cores, "contribution_kind": kind}
    ids = {}
    n = 0
    for i, c in enumerate(cores, start=1):
        ids[c["text"]] = f"C{i}"
        for j, part in enumerate(c["supporting"], start=1):
            ids[part] = f"C{i}.{j}"
    old_ids = {f"C{i}": ids.get(t, ids.get(t[:80])) for i, (t, k, e, q) in enumerate(contributions, start=1)}
    interp = model["LLMInterpretationV2"] = copy.deepcopy(model["LLMInterpretation"])
    for group in ("competitors", "papers", "repositories"):
        for item in interp.get(group, []):
            if item["source_id"] in overlaps:
                item["overlap"] = _overlap(overlaps[item["source_id"]])
                item["covers"] = [old_ids[c] for c in overlaps[item["source_id"]][5] if old_ids.get(c)]
            else:
                item["overlap"], item["covers"] = None, []
    why = "Stand-in rating written by hand from the recorded sources."
    answer = {dim: [{"id": k, "rating": r if st != I else None, "src": ids_, "quote": "", "why": why, "against": [], "benefit": b,
                     "full": f, "applies": True, "parts": []} for k, r, st, ids_, f, b in rows]
              for dim, rows in assessment.items() if dim != "novelty"}
    answer["novelty"] = [{"id": k, "rating": r if st != I else None, "src": ids_, "quote": "", "why": why, "against": [], "benefit": "n/a",
                          "full": f, "applies": ap, "parts": parts} for k, r, st, ids_, f, ap, parts in novelty]
    answer["novelty_claim"] = claim
    model["LLMSynthesisV2"] = {**model["LLMSynthesis"], "assessment": answer}
    return model
