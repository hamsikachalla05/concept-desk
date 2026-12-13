"""Evidence-local checks shared by search planning, classification and reporting."""
import re

from . import facts
from .text import domain_of, plain_words, stem_set


HEADING = re.compile(r"^(?:concept|overview|introduction|abstract|objective[s]?|proposal|background|solution|"
                     r"problem|validation|limitations|conclusion|references|requirements|appendix|features?)$", re.I)
INSTRUCTION = re.compile(r"^(?:please\s+)?(?:investigate|assess|evaluate|research|compare|analyse|analyze|"
                         r"review|validate|determine|explore|examine|check whether|find existing)\b", re.I)


def technology(value):
    """Keep explicit technology choices; a research brief is not a preferred stack."""
    parts = re.split(r"(?<=[.!?;])\s+|\n+", value or "")
    return " ".join(p for part in parts if (p := part.strip(" .;:-")) and not INSTRUCTION.match(p))


def method(value):
    return not (HEADING.fullmatch(value.strip()) or INSTRUCTION.match(value)
                or re.search(r"\b(?:require[sd]?|needs?|must|requires? further)\s+(?:testing|validation|study|analysis)$", value, re.I))


def diverse(queries):
    seen = []
    for query in queries:
        terms = stem_set(query)
        if not terms or any(terms == prev or len(terms & prev) / len(terms | prev) >= .9 for prev in seen):
            continue
        seen.append(terms)
        yield query


def plan(title, queries, profile):
    """Keep the descriptive part of a title. Avoid bare brand/acronym searches."""
    topic = stem_set(" ".join([profile.core_problem, profile.main_functionality, *profile.key_features]))
    descriptive = re.split(r"\s+[–—|-]\s+|:\s+", title, maxsplit=1)[-1]
    usable = len(stem_set(descriptive) & topic) >= 2
    web = [q for q in queries.web if plain_words(q) not in (plain_words(title), plain_words(title + " alternatives"))]
    if usable:
        web.insert(1, descriptive)
    anchor = " ".join(profile.main_functionality.split()[:10])
    web.extend([anchor, f"{anchor} alternatives", f"{anchor} for {profile.target_audience[:60]}"])
    queries.web = list(diverse(web))[:6]
    for rows in (queries.github, queries.academic):
        rows[:] = list(diverse(rows))


def page_role(source, stores, directory):
    title = source.title
    host = domain_of(source.url)
    if host == "github.com":
        return "implementation"
    if host in stores or re.search(r"\b(app store|google play|chrome web store)\b", title, re.I):
        return "marketplace"
    if re.search(r"\b(add to (cart|basket)|in stock|buy now)\b", source.excerpt, re.I):
        return "retailer"
    if directory or re.search(r"\b(alternatives|top \d+|apps compared|directory|market report)\b", title, re.I):
        return "directory"
    if re.search(r"\b(tips|tutorial|how to|guide|news|journal|press release|advancing .+ through)\b|/(blog|articles?)/", title+" "+source.url, re.I):
        return "informational"
    return "unresolved"


def listed_product(title):
    first = re.split(r"\s+[–—|-]\s+|:\s+|\s+by\s+", title, maxsplit=1, flags=re.I)[0]
    return re.sub(r"\s+App$", "", first, flags=re.I).strip("\u200e\u200f \t")


def identifies_product(src, name):
    """An article by a business is not itself a product. Look for an explicit subject."""
    return bool(re.search(rf"(?<!\w){re.escape(name)}\s+(?:is an?\b[^.!?\n]{{0,70}}\b"
                          r"(?:app|service|platform|system|tool|device|scanner|software|assistant|product)|"
                          r"lets you|allows users|provides|helps|detects|tracks|builds|offers)\b",
                          src.excerpt, re.I))


def shared_methods(src, components, profile):
    """A broad component match across an abstract is only a retrieval hint."""
    possible = set(components) & set(profile.mechanisms + profile.research_methods)
    if not possible:
        return set()
    statements = [src.title, *witnesses(src)]
    return {item for item in possible if support(item, statements)}


def paper_role(relationship, components, methods, same_domain, overlap):
    """A match on the application alone does not imply a shared method."""
    problem = overlap.get("problem") or 0
    mechanism = overlap.get("methodology") or 0
    function = overlap.get("capability") or 0
    if methods and not same_domain:
        return "transferable"
    # An explicit verdict of only incidental overlap on every axis gives no
    # reason to retain a paper. Missing judgments are not negative judgments.
    axes = [overlap.get(k) for k in ("problem", "contribution", "methodology", "capability", "outcomes")]
    if not methods and all(x is not None and x <= 1 for x in axes):
        return "unrelated"
    if not methods and problem == 2 and all(x is not None and x <= 1 for x in axes[1:]):
        return "background"
    if (same_domain and relationship == "direct" and problem >= 3
            and (methods or (components and function >= 2))):
        return "direct"
    if same_domain and (problem >= 2 or (components and function >= 2)):
        return "related"
    if methods or (components and mechanism >= 2):
        return "transferable"
    return "background"


def witnesses(src, full=""):
    # Do not combine facts about different products in a comparison article.
    text = "\n".join([src.excerpt or "", src.metadata.get("abstract") or "", full])
    return list(dict.fromkeys(s.strip() for s in re.split(r"\n+|(?<=[.!?])\s+", text) if s.strip()))


def support(claim, passages):
    """Require a local witness for each assertion. Word overlap alone cannot establish entailment."""
    def terms(t):
        t = re.sub(r"\b(integrating|integrates|integrated)\b", "integrate", t.lower())
        t = re.sub(r"\b(architectures?|models?)\b", "architecture", t) if "neural" in t else t
        t = re.sub(r"\b(owned|own|your)\b", "own", t.lower())
        t = re.sub(r"\b(personalised|personalized|customized|customised)\b", "custom", t)
        t = re.sub(r"\b(products?|items?)\b", "product", t)
        t = re.sub(r"\b(checks?|identifies|detects?|detection|checking)\b", "detect", t)
        t = re.sub(r"\b(offering|offers|provides|includes|features|supports|existing)\b", "", t)
        return stem_set(t)

    neg = re.compile(r"\b(no|not|without|never|cannot|can't|doesn't|unable)\b", re.I)
    for part in re.split(r"(?<=[.!?])\s+|;\s+", claim):
        words = terms(part)
        if not words:
            return False
        for passage in passages:
            if not passage or bool(neg.search(part)) != bool(neg.search(passage)):
                continue
            if not words.intersection(terms(passage)):
                continue
            if (re.search(r"(?<!\w)" + re.escape(part.strip(" .")) + r"(?!\w)", passage, re.I)
                    and not any(facts.problems(part, [passage]))):
                break
            overlap = terms(passage) & words
            if len(overlap) < 2 or len(words - overlap) > len(words) // 4:
                continue
            if any(facts.problems(part, [passage])) or re.search(
                    r"\b(free|unlimited|automatic|offline|certified|clinically|guaranteed|proven|independent|budget|real.time)\b",
                    " ".join(words - overlap)):
                continue
            if any(t not in overlap for t in terms(part) & terms(
                    "offline unlimited budget clinically automatic free independent verified certified guarantee")):
                continue
            # A conjunct adding an unsupported feature cannot ride on the first one.
            if any(terms(c) and not terms(c) & overlap for c in re.split(r"\b(?:and|plus|with|including)\b", part)):
                continue
            break
        else:
            return False
    return True
