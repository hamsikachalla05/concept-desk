"""Quality checks for new written reports. Historical reports are never reclassified."""
import json
import re

from pydantic import create_model

from ..llm.client import LLMError
from ..llm.prompts import ACTION_GUIDE, GROUND_RULES, LLMSections, LLMSynthesisQ, LLMOriginality, LLMSection
from ..schemas import ResearchQuality


def meaningful(text):
    return bool(text and len(re.findall(r"\w+", text)) >= 2 and
                text.strip(" .").casefold() not in {"not applicable", "not available", "n/a", "to be determined"})


def actionable(step):
    """Reject bare instructions without rejecting short, specific experimental steps."""
    return meaningful(step) and not re.fullmatch(
        r"(?:(?:conduct|do|perform) (?:more |further )?(?:market |user )?research|"
        r"validate (?:the |your )?idea|build (?:an? |the )?mvp|talk to (?:potential )?(?:users|customers)|"
        r"run (?:more )?tests|gather feedback|test (?:the )?prototype)[.! ]*", step.strip(), re.I)


def missing_fields(out):
    missing = {}
    for key in ("mvp_summary", "mvp_features", "mvp_architecture", "mvp_out_of_scope",
                "feasibility_factors", "executive_summary", "problem_audience", "final_assessment",
                "roadmap", "risks"):
        val = getattr(out, key)
        if isinstance(val, str):
            valid = meaningful(val) and len(val.split()) >= 5
        elif key == "feasibility_factors":
            valid = any(f.name.strip() and meaningful(f.note) for f in val)
        elif key == "roadmap":
            valid = any(v.phase.strip() and any(map(meaningful, v.items)) for v in val)
        elif key == "risks":
            valid = any(meaningful(v.risk) and meaningful(v.mitigation) for v in val)
        else:
            valid = any(meaningful(v if isinstance(v, str) else v.text) for v in val)
        if not valid:
            missing[key] = LLMSynthesisQ.model_fields[key].annotation
    for key in LLMSections.model_fields:
        s = getattr(out.sections, key, None)
        if not (s and len(s.assessment.split()) >= 12 and any(map(meaningful, s.limitations))
                and any(map(actionable, s.recommendations))
                and (key != "originality" or (meaningful(s.proposed) and meaningful(s.demonstrated)))):
            missing[key] = LLMOriginality if key == "originality" else LLMSection
    return missing


async def repair(llm, out, digest, guide, evidence):
    """One bounded request containing only failed fields in the response schema."""
    fields = missing_fields(out)
    if not fields:
        return [], []
    schema = create_model("SectionRepair", **{k: (v, ...) for k, v in fields.items()})
    prompt = ("Supply only these missing sections: " + ", ".join(fields) +
              ". Preserve source IDs. Distinguish proposals from demonstrated facts. Never invent findings. "
              "Give a concrete pilot, experiment or MVP, its scope and implementation as appropriate. "
              "Separate prototype from deployment constraints. " + ACTION_GUIDE + " " + guide + "\n" +
              json.dumps({"digest": digest, "existing_feasibility": getattr(out.sections, "feasibility", None),
                          "existing_factors": out.feasibility_factors}, default=lambda v: v.model_dump()
                         if hasattr(v, "model_dump") else str(v), separators=(",", ":")))
    try:
        patch = await llm.generate(GROUND_RULES, prompt, schema, task="repair", evidence=evidence)
    except LLMError:
        return [], list(fields)
    trial = out.model_copy(deep=True)
    trial.sections = trial.sections or LLMSections()
    for key in fields:
        setattr(trial.sections if key in LLMSections.model_fields else trial, key, getattr(patch, key))
    remaining = missing_fields(trial)
    repaired = [k for k in fields if k not in remaining]
    for key in repaired:
        if key in LLMSections.model_fields:
            out.sections = out.sections or LLMSections()
            setattr(out.sections, key, getattr(patch, key))
        else:
            setattr(out, key, getattr(patch, key))
    return repaired, list(remaining)


def verdicts(out):
    """Only explicit, type-matched decisions count. Sending a page is not a verdict."""
    return {"web": {n.source_id for n in [*out.competitors, *out.needs]} | set(out.irrelevant_web)
            | set(getattr(out, "background_web", [])),
            "paper": {n.source_id for n in out.papers}, "github": {n.source_id for n in out.repositories}}


def describe(mode, candidates, interpreted, batches, missing, repaired):
    done = interpreted & candidates
    if mode == "evidence_only":
        status, label = "evidence_only", "Evidence-only report"
    elif not done:
        status, label = "degraded", "Degraded interpretation. Source classification relied on rules"
    elif done != candidates or missing:
        status, label = "partial", "Partially AI-analysed report"
    else:
        status, label = "fully_ai", "Fully AI-analysed within the retrieved evidence"
    detail = ResearchQuality(status=status, candidates=sorted(candidates), interpreted=sorted(done),
                             batches=batches, missing=sorted(set(missing)), repaired=repaired)
    note = f"{label}. AI returned classifications for {len(done)} of {len(candidates)} candidate sources before filtering."
    if status == "fully_ai":
        note += " This describes AI processing of available candidates only. Search coverage may be incomplete and claims are not independently certified."
    if missing:
        note += " Incomplete or fallback content: " + ", ".join(k.replace("_", " ") for k in detail.missing) + "."
    return detail, note
