"""The named methods and techniques a submission relies on ("Bland-Altman analysis", "doubly-robust
inference", "confidence-sequence Page-Hinkley detectors", "HAZOP"), so the profile and the paper searches always
carry them, whatever the language model chose to emphasise."""

from __future__ import annotations

import re

# Head nouns of method names: the phrase before one of these names a technique.
HEADS = (r"inference|control charts?|charts?|detectors?|detection|r&r|analysis|analyses|calibration|estimation|estimators?|"
         r"attribution|testing|tests?|regression|sampling|monitoring|bootstrap(ping)?|prediction|learning|optimi[sz]ation|"
         r"filter(ing)?|simulation|e-values?|e-processes|audits?|auditing|correction|rectification|sequencing|"
         r"modell?ing|forecasting|clustering|classification|segmentation|transformers?|embeddings?|retrieval|"
         r"fine-tuning|distillation|quantification|validation|study|studies|trials?|surveys?|interviews?|fmea|hazop|spc")
COMMON_ACRONYMS = {"AI", "ML", "LLM", "LLMS", "API", "APIS", "PDF", "UI", "UX", "CI", "CD", "KPI", "KPIS", "MVP", "USA", "UK", "EU",
                   "GDPR", "HTTP", "SQL", "JSON", "CSV", "PHD", "MSC", "RQ", "FAQ", "SAAS", "IOT", "GPU", "CPU", "NLP", "IT"}
STOP = set("""a an the of for and or to in on with by from into via our their its this that these those we they it is are be
using use uses used based new novel small large live true each every all any some more most other such than then
which who how what when where why not no can will would should could may might must also only just very""".split())
GENERIC = {"analysis", "study", "studies", "testing", "tests", "test", "monitoring", "learning", "prediction", "data analysis",
           "user testing", "user study", "case study", "survey", "surveys", "interviews", "validation", "detection",
           "classification", "retrieval", "simulation", "estimation", "correction", "sampling", "audits", "auditing"}

_PHRASE = re.compile(rf"\b((?:[A-Za-z0-9][\w&'’-]*\s+){{0,3}}(?:[A-Za-z]+-)?(?:{HEADS}))(?![\w-])", re.I)
BROAD_HEADS = {"analysis", "analyses", "study", "studies", "testing", "tests", "test", "monitoring", "learning", "prediction",
               "detection", "surveys", "survey", "interviews", "interview", "validation", "classification", "sampling",
               "audits", "audit", "auditing", "charts", "chart", "retrieval", "trials", "trial", "simulation", "forecasting"}
_ACRO_DEF = re.compile(r"((?:[A-Za-z][\w&-]*[\s-]+){1,6}?)\(([A-Z][A-Za-z0-9&-]{1,9})\)")


def _trim(phrase: str) -> str:
    words = phrase.split()
    cut = max((i for i, w in enumerate(words[:-1]) if w.lower() in STOP), default=-1)
    words = words[cut + 1:]
    while words and (words[0].lower() in STOP or not re.search(r"[a-z]", words[0], re.I)):
        words = words[1:]
    return " ".join(words)


def _technical(phrase: str) -> bool:
    """A named technique, not an everyday phrase: it has a hyphen, an ampersand, a capital past the
    first letter, or at least two words before the head noun."""
    words = phrase.split()
    if len(words) == 1 and re.split(r"-", words[0])[-1].lower() in BROAD_HEADS:
        return False
    return (bool(re.search(r"[-&]|\b[A-Z][a-zA-Z]*[A-Z]|\b[A-Z]{2,}|\d", phrase)) or len(words) >= 3
            or (len(words) == 2 and words[-1].lower() not in BROAD_HEADS))


def method_components(text: str, limit: int = 6, exclude: str = "") -> list[str]:
    """Named methods in the order they matter: defined acronyms first, then technical phrases by how
    often they appear, then bare acronyms used in the text."""
    text = " ".join((text or "").split())
    found: dict[str, float] = {}

    def add(phrase: str, weight: float) -> None:
        phrase = _trim(phrase.strip(" ,.;:()"))
        key = phrase.lower()
        if len(phrase) < 4 or key in GENERIC or len(phrase) > 60 or " ".join(key.split()[-2:]) in GENERIC:
            return
        for k in list(found):  # keep the longer form of overlapping names
            if key in k.lower():
                found[k] += weight
                return
            if k.lower() in key:
                found[phrase] = found.pop(k) + weight
                return
        found[phrase] = found.get(phrase, 0) + weight

    for m in _ACRO_DEF.finditer(text):
        words, acro = m.group(1).split(), m.group(2)
        initials = [w[0].upper() for w in words]
        want = acro.replace("-", "").upper()
        for k in range(1, len(words) + 1):  # the shortest tail of words whose initials spell the acronym
            tail = words[-k:]
            spelled = "".join(part[0].upper() for w in tail for part in w.split("-") if part)
            if spelled == want or "".join(w[0].upper() for w in tail) == want:
                add(" ".join(tail), 3)
                break
        else:
            if acro.upper() not in COMMON_ACRONYMS and initials:
                add(acro, 1.5)
    for m in _PHRASE.finditer(text):
        phrase = _trim(m.group(1))
        if phrase and _technical(phrase):
            add(phrase, 1)
    for acro in re.findall(r"\b([A-Z][A-Z&]{2,7})\b", text):
        if acro.upper() not in COMMON_ACRONYMS:
            add(acro, 0.5)
    skip = set(re.findall(r"[a-z0-9&]+", exclude.lower()))
    found = {k: v for k, v in found.items() if not (skip and set(re.findall(r"[a-z0-9&]+", k.lower())) <= skip)}
    ranked = sorted(found.items(), key=lambda kv: (-kv[1], text.lower().find(kv[0].lower())))
    return [k for k, _ in ranked[:limit]]


def covered(component: str, texts: list[str]) -> bool:
    words = {w for w in re.findall(r"[a-z0-9&]+", component.lower()) if w not in STOP}
    return any(words <= set(re.findall(r"[a-z0-9&]+", t.lower())) for t in texts)


def with_components(features: list[str], academic: list[str], comps: list[str], anchor: str,
                    max_features: int = 8, max_queries: int = 4, first: bool = False) -> tuple[list[str], list[str]]:
    """Adds the named methods the features and paper searches miss: each missing method gets a
    feature, and the paper searches keep the model's first two, then one per missing method (with a
    domain word, so a generic method name finds papers in this field), then the rest."""
    feats = [] if first else list(features)
    for c in comps:
        if len(feats) >= max_features:
            break
        if not covered(c, feats):
            feats.append(c)
    if first:  # rule-made features come after the named methods
        feats += [f for f in features if f not in feats][: max(0, max_features - len(feats))]
    keep = list(dict.fromkeys(academic))[:2]
    for c in comps:
        if len(keep) >= max_queries:
            break
        if not covered(c, keep):
            q = c if (not anchor or anchor.lower() in c.lower()) else f"{c} {anchor}"
            keep.append(q)
    for q in academic:
        if len(keep) >= max_queries:
            break
        if q not in keep:
            keep.append(q)
    return feats, keep
