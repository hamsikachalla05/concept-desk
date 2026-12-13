"""The evidence registry and claim validator.

Every external result becomes a `Source` with a stable id (S1, S2, ...). Anything the
report states as fact must cite those ids; `validate_claim` enforces that and downgrades
or flags claims whose citations are missing, unknown, unreachable, or do not appear to
support the statement. This is the core of Concept Desk's anti-hallucination design.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

from ..schemas import Claim, Source, SourceType, ValidationFlag
from . import facts
from .provenance import Origin, origin
from .text import (
    domain_of, near_duplicate, normalise_number, normalise_title, numeric_claims, passages, plain_words, shingles, stem_set, topic_stem, urls_in,
)

SELF_RE = re.compile(
    r"\b(your|the proposed|the submitted|this|the user'?s?) (idea|app|application|product|platform|tool|solution|"
    r"concept|service|project|system|startup)\b", re.I)
ABSENCE_RE = re.compile(
    r"\b(none of|no (?:[\w-]+ ){0,3}(competitors?|products?|tools?|solutions?|"
    r"platforms?|apps?|services?|stud(y|ies)|research|papers?|work|evidence|matches|repositor\w+)|not offered|absent|absence of|lacks?|lacking|missing|"
    r"unaddressed|unmet|under.?(served|explored|studied)|"
    r"(do|does|did) not (offer|provide|support|include|integrate|have|address|list|link|mention|emphasi[sz]e|combine|explicitly|"
    r"specifically|directly|focus|cover|appear|feature|measure|study|examine|connect)|fail(s)? to|"
    r"but not|not (been |yet |explicitly |specifically |directly )*(documented|studied|addressed|mentioned|found|covered|linked|listed|described|"
    r"combined|reported|present|evident|available)|"
    r"(few|fewer|little|limited|rarely) (existing |current |direct |open.source |academic |published )*(competitors?|products?|tools?|solutions?|papers?|"
    r"stud(y|ies)|research|evidence|work|reference|implementations?)|"
    r"few (have|of these|studies|of them)|, not \w+ itself|uniquely|is unique|(documented|literature|research|market) (\w+ )?gap|gap in the (literature|market|research)|"
    r"(competitors?|products?|tools?|apps?|services?|solutions?|platforms?|offerings?|studies|literature|papers?)\b[^.]{0,80}\b(do|does|did) not|"
    r"unlike (existing|other|most|current|competitors?|integrated)|without (any )?(direct )?competit\w+|first of its kind|"
    r"only (product|tool|platform|one) (to|that))\b",
    re.I)
# An absence only concerns us when it is about what else exists, not about the user's problem.
MARKET_RE = re.compile(
    r"\b(competitors?|rivals?|products?|tools?|toolkits?|solutions?|platforms?|apps?|services?|providers?|vendors?|alternatives?|existing|"
    r"current|identified|surveyed|retrieved|stud(y|ies)|research|papers?|literature|repositor\w+|open.source|projects?|market|documented|"
    r"competition|offerings?|implementations?)\b", re.I)


def is_absence(text: str, strict: bool = True) -> bool:
    """Does this say something does not exist, or was not found, in the market or literature?"""
    return bool(ABSENCE_RE.search(text)) and (not strict or bool(MARKET_RE.search(text)))


HEDGE_RE = re.compile(r"\b(retrieved|sources searched|pages (we )?(found|retrieved)|not mentioned)\b", re.I)
ABSENCE_NOTE = "Absence is judged only from the retrieved pages; those products may still offer it."
SELF_NOTE = "Describes your idea, so it comes from your submission rather than external evidence."

SUPPORT_STRONG = 0.6  # share of claim terms found in cited text to keep VERIFIED
SUPPORT_WEAK = 0.25  # below this a VERIFIED claim becomes UNVERIFIED


NEED_CLAIM_RE = re.compile(r"\b(needs?|lacks?|struggl\w+|demand|want|risks?|difficult\w*|unable|cannot)\b", re.I)


def _norm_url(url: str) -> str:
    u = (url or "").strip().lower()
    u = re.sub(r"^https?://(www\.)?", "", u)
    u = u.split("#")[0].rstrip("/")
    return u


def _norm_doi(doi: str | None) -> str | None:
    if not doi:
        return None
    d = doi.lower().strip()
    d = re.sub(r"^https?://(dx\.)?doi\.org/", "", d)
    return d or None


MIN_TITLE_KEY = 20  # shorter titles ("Editorial", "Introduction") are too common to identify a paper


def _surnames(authors: list[str] | None) -> set[str]:
    """Last and first name words, because indexes disagree on "Ada Lovelace" / "Lovelace, A."."""
    return {normalise_title(w) for a in authors or [] for w in re.split(r"[\s,]+", a) if len(normalise_title(w)) > 2}


class EvidenceRegistry:
    def __init__(self) -> None:
        self.local_support = False
        self._sources: dict[str, Source] = {}
        self._issued = 0  # ids are never reused, even after a source is dropped
        self._by_url: dict[str, str] = {}
        self._by_doi: dict[str, str] = {}
        self._by_title: dict[str, list[str]] = {}  # papers only
        self.flags: list[ValidationFlag] = []
        self.idea_names: list[str] = []
        self.full_text: dict[str, str] = {}  # source id -> whole page, where it could be read
        self.quoted: set[str] = set()  # claims that are a checked quotation
        self.idea_text = ""  # everything the user wrote
        self.idea_terms: set[str] = set()  # the idea's specific words, stemmed
        self.product_domains: set[str] = set()  # websites of products named in the report

    def set_idea(self, title: str) -> None:
        """Names that refer to the submitted idea, so claims about it can be recognised."""
        base = re.split(r"\s[-–—:|]\s|:\s", title.strip())[0].strip()
        self.idea_names = [n for n in dict.fromkeys([title.strip(), base]) if len(n) >= 3]

    def origin(self, sid: str) -> Origin:
        src = self._sources[sid]
        return origin(src, self.product_domains, self.full_text.get(sid, ""))

    def is_self_claim(self, text: str) -> bool:
        low = text.lower()
        return bool(SELF_RE.search(text)) or any(n.lower() in low for n in self.idea_names)

    # ------------------------------------------------------------------ registry

    def add(
        self,
        *,
        type: SourceType,
        provider: str,
        title: str,
        url: str,
        excerpt: str = "",
        metadata: dict[str, Any] | None = None,
        query: str | None = None,
        verification: str = "unchecked",
        verification_note: str | None = None,
        retrieved_at: datetime | None = None,
    ) -> Source:
        """Register a retrieved result. Duplicates (same URL or DOI, or for
        papers the same title) merge into one source."""
        metadata = dict(metadata or {})
        doi = _norm_doi(metadata.get("doi"))
        key = _norm_url(url)
        existing_id = (doi and self._by_doi.get(doi)) or self._by_url.get(key)
        by_title = False
        if not existing_id and type == "paper":
            existing_id = self._paper_by_title(title, metadata)
            by_title = existing_id is not None
        if existing_id:
            src = self._sources[existing_id]
            same_authors = bool(_surnames(src.metadata.get("authors")) & _surnames(metadata.get("authors")))
            providers = set(src.metadata.get("providers", [src.provider])) | {provider}
            src.metadata["providers"] = sorted(providers)
            # A paper returned independently by two academic indexes is cross-verified.
            # A matching title alone is weaker proof than a DOI, so it also needs a shared author.
            if src.type == "paper" and len(providers) > 1 and (not by_title or same_authors):
                src.metadata["cross_verified"] = True
            for k, v in metadata.items():
                if src.metadata.get(k) in (None, "", []):
                    src.metadata[k] = v
            self._by_url.setdefault(key, src.id)
            if doi:
                self._by_doi.setdefault(doi, src.id)
            if len(excerpt) > len(src.excerpt):
                src.excerpt = excerpt
            return src

        self._issued += 1
        sid = f"S{self._issued}"
        if sid in self._sources:  # cannot happen with a monotonic counter; never overwrite a source
            raise RuntimeError(f"source id collision: {sid}")
        metadata.setdefault("providers", [provider])
        src = Source(
            id=sid,
            type=type,
            provider=provider,
            title=title.strip() or url,
            url=url,
            retrieved_at=retrieved_at or datetime.now(timezone.utc),
            query=query,
            metadata=metadata,
            verification=verification,  # type: ignore[arg-type]
            verification_note=verification_note,
            excerpt=(excerpt or "").strip()[:2000],
        )
        self._sources[sid] = src
        self._by_url[key] = sid
        if doi:
            self._by_doi[doi] = sid
        title_key = normalise_title(src.title)
        if type == "paper" and len(title_key) >= MIN_TITLE_KEY:
            self._by_title.setdefault(title_key, []).append(sid)
        return src

    def _paper_by_title(self, title: str, metadata: dict[str, Any]) -> str | None:
        """The registered paper with this title, unless their author lists show they differ."""
        new = _surnames(metadata.get("authors"))
        for sid in self._by_title.get(normalise_title(title), []):
            old = _surnames(self._sources[sid].metadata.get("authors"))
            if not new or not old or new & old:
                return sid
        return None

    def get(self, sid: str) -> Source | None:
        return self._sources.get(sid)

    def all(self) -> list[Source]:
        return list(self._sources.values())

    def of_type(self, type: SourceType) -> list[Source]:
        return [s for s in self._sources.values() if s.type == type]

    def has_url(self, url: str) -> bool:
        return _norm_url(url) in self._by_url

    def known_domains(self) -> set[str]:
        return {domain_of(s.url) for s in self._sources.values()}

    @staticmethod
    def source_text(src: Source) -> str:
        meta = src.metadata
        parts = [src.title, src.excerpt, src.url]
        for k in ("description", "abstract", "topics", "language", "venue", "authors", "name", "full_name"):
            v = meta.get(k)
            if isinstance(v, list):
                parts.append(" ".join(map(str, v)))
            elif v:
                parts.append(str(v))
        return " ".join(parts)

    def consistent(self, url: str, source_ids: list[str]) -> list[str]:
        """The cited ids that exist and whose own URL is this URL (a product is shown with the page it was found on).
        Catches a citation that points at a different source than the one the text came from."""
        key = _norm_url(url)
        return [sid for sid in source_ids if sid in self._sources and _norm_url(self._sources[sid].url) == key]

    def drop(self, sid: str) -> None:
        """Remove a source nothing cites yet."""
        src = self._sources.pop(sid, None)
        if src:
            for index in (self._by_url, self._by_doi):
                for k in [k for k, v in index.items() if v == sid]:
                    del index[k]
            for ids in self._by_title.values():
                if sid in ids:
                    ids.remove(sid)

    def merge_duplicates(self) -> int:
        """Fold pages that repeat the same text (syndicated articles, mirrors, a paper's own
        web page) into one source, so one piece of information is not counted twice."""
        kept: list[tuple[Source, set[str]]] = []
        titles = {normalise_title(s.title): s for s in self.of_type("paper") if len(normalise_title(s.title)) >= MIN_TITLE_KEY}
        merged = 0
        for src in sorted(self.of_type("web"), key=lambda s: -s.relevance):
            sh = shingles(src.excerpt)
            key = normalise_title(src.title)
            original = next((p for t, p in titles.items() if len(key) >= MIN_TITLE_KEY and (key.startswith(t) or t.startswith(key))), None)
            original = original or next((k for k, ks in kept if near_duplicate(sh, ks)), None)
            if original is None:
                kept.append((src, sh))
                continue
            original.metadata.setdefault("also_at", []).append(src.url)
            if original.type == "paper" and len(src.excerpt) > len(original.excerpt) and not original.excerpt:
                original.excerpt = src.excerpt
            self.drop(src.id)
            merged += 1
        return merged

    def as_paper(self, sid: str, title: str, doi: str | None) -> Source | None:
        """A web result that is really a paper joins the paper pool, merged with the same paper from an academic index.

        Returns the paper it now belongs to."""
        src = self._sources.get(sid)
        if not src:
            return None
        doi = _norm_doi(doi)
        same = (doi and self._by_doi.get(doi)) or self._paper_by_title(title, src.metadata)
        if same and same != sid:
            paper = self._sources[same]
            paper.metadata["providers"] = sorted(set(paper.metadata.get("providers", [paper.provider])) | {src.provider})
            paper.metadata.setdefault("also_at", []).append(src.url)
            if len(src.excerpt) > len(paper.excerpt):
                paper.excerpt = src.excerpt
            self.drop(sid)
            return paper
        src.type = "paper"
        src.title = title
        src.metadata.setdefault("found_via", "web search")
        src.metadata.setdefault("abstract", src.excerpt)
        if doi:
            src.metadata.setdefault("doi", doi)
            self._by_doi.setdefault(doi, sid)
        key = normalise_title(title)
        if len(key) >= MIN_TITLE_KEY:
            self._by_title.setdefault(key, []).append(sid)
        return src

    def passages(self, sid: str) -> list[str]:
        src = self._sources[sid]
        return passages(self.source_text(src)) + passages(self.full_text.get(sid, ""))

    def quote_found(self, quote: str, sid: str) -> bool:
        """Do these words really appear, in this order, in the source?"""
        src = self._sources.get(sid)
        pieces = [plain_words(p) for p in re.split(r"\[?(?:\.\.\.|\u2026)\]?", quote or "")]
        pieces = [p for p in pieces if p]
        if not src or sum(len(p.split()) for p in pieces) < 3:
            return False
        hay = f" {plain_words(self.source_text(src))} | {plain_words(self.full_text.get(sid, ''))} "
        return all(f" {p} " in hay for p in pieces)

    def quote_backs(self, claim: str, quote: str, sid: str) -> bool:
        """Does the part of the source around this quotation cover most of what the claim says?"""
        if not self.quote_found(quote, sid):
            return False
        terms, start = stem_set(claim), " ".join(plain_words(quote).split()[:3])
        return not terms or any(len(terms & stem_set(p)) / len(terms) >= 0.5
                                for p in self.passages(sid) if start in plain_words(p))

    # ------------------------------------------------------------------ validation

    def flag(self, severity: str, message: str, claim: str | None = None) -> None:
        self.flags.append(ValidationFlag(severity=severity, message=message, claim=claim))  # type: ignore[arg-type]

    def validate_claim(self, claim: Claim) -> Claim:
        """Return a copy of `claim` whose label is justified by the registry.

        Rules, in order:
        1. Links in the text that are not registered sources are removed.
        2. Citations to unknown source ids are dropped.
        3. VERIFIED needs at least one cited source that resolved.
        4. VERIFIED needs the cited text to share the claim's key terms.
        5. Any statistic (%, money, millions) must appear in the cited text. For VERIFIED, so must
           every year, count and name; a name or strong word that can't be confirmed makes it INFERRED.
        6. NOT_FOUND never carries citations.
        """
        c = claim.model_copy(deep=True)
        notes: list[str] = []

        for u in urls_in(c.text):
            if not self.has_url(u):
                c.text = c.text.replace(u, "[link removed: not a retrieved source]")
                notes.append("contained a link that was not among the retrieved sources")
                self.flag("warning", f"Removed a link that was not retrieved: {u}", claim.text)

        known = [s for s in dict.fromkeys(c.source_ids) if s in self._sources]
        unknown = [s for s in c.source_ids if s not in self._sources]
        if unknown:
            notes.append(f"cited unknown source ids {', '.join(unknown)}")
            self.flag("error", f"Claim cited source ids that do not exist: {', '.join(unknown)}", claim.text)
        c.source_ids = known

        absence = is_absence(c.text) and not c.text.startswith("Unverified hypothesis:") and claim.text not in self.quoted

        if c.label == "NOT_FOUND":
            c.source_ids = []
        elif c.label == "VERIFIED":
            usable = [s for s in known if self._sources[s].verification not in ("unreachable", "failed")]
            if not known:
                c.label = "UNVERIFIED"
                notes.append("no retrieved source supports it")
            elif not usable:
                c.label = "UNVERIFIED"
                notes.append("its cited sources could not be reached")
                self.flag("warning", "Claim relied only on unreachable sources", claim.text)
            elif claim.text in self.quoted:
                pass  # an exact quotation, already found in the source
            elif absence:
                # Excerpts can't prove a feature is missing, so the best an absence claim can be is an interpretation.
                c.label = "INFERRED"
                self.flag("warning", "An absence claim was marked VERIFIED; downgraded to INFERRED", claim.text)
            else:
                support = self.support(c.text, usable)
                if support < SUPPORT_WEAK:
                    c.label = "UNVERIFIED"
                    notes.append("the cited text does not appear to support it")
                    self.flag("warning", "Cited sources do not appear to support this claim", claim.text)
                elif support < SUPPORT_STRONG:
                    c.label = "INFERRED"
                    notes.append("only partly matched by the cited text, so treated as an interpretation")
                else:
                    self._check_specifics(c, usable, notes)

        # Claims that something is absent can't be VERIFIED from short excerpts.
        if absence and c.label != "NOT_FOUND":
            if not HEDGE_RE.search(c.text):
                c.text = c.text.rstrip(". ") + " (based on the pages retrieved)."
            notes.append(ABSENCE_NOTE)

        # Claims about the submitted idea itself come from the submission, not from sources.
        if self.is_self_claim(c.text) and not c.text.startswith("Unverified hypothesis:"):
            unsupported_only = all(n in ("no retrieved source supports it",) for n in notes) if notes else True
            if c.label == "VERIFIED" or (c.label == "UNVERIFIED" and unsupported_only and not c.source_ids):
                c.label = "INFERRED"
                notes = [n for n in notes if n != "no retrieved source supports it"]
                notes.append(SELF_NOTE)

        stats = numeric_claims(c.text)
        if stats and c.label != "NOT_FOUND":
            cited_text = " ".join(self.source_text(self._sources[s]) for s in c.source_ids)
            full = " ".join(self.full_text.get(s, "") for s in c.source_ids)
            cited_numbers = {normalise_number(n) for n in numeric_claims(cited_text + " " + full)} | set(
                re.findall(r"\d[\d.]*", cited_text.replace(",", ""))
            )
            missing = [n for n in stats if normalise_number(n) not in cited_numbers]
            if missing:
                c.label = "UNVERIFIED"
                notes.append(f"statistic not found in cited sources: {', '.join(missing)}")
                self.flag("error", f"Unsupported statistic: {', '.join(missing)}", claim.text)

        if notes:
            c.note = "; ".join(dict.fromkeys(([c.note] if c.note else []) + notes))
        return c

    def _check_specifics(self, c: Claim, usable: list[str], notes: list[str]) -> None:
        """Downgrade a VERIFIED claim whose dates, figures or names are not plainly in its sources."""
        texts = [t for s in usable for t in (self.source_text(self._sources[s]), self.full_text.get(s, "")) if t]
        years = {str(y) for s in usable if (y := self._sources[s].metadata.get("year"))}
        brands = facts.brand_words([self.source_text(s) for s in self.all()])
        wrong, unsure = facts.problems(c.text, texts, known=" ".join([self.idea_text, *self.idea_names]), years=years, brands=brands)
        if self.local_support:
            from .relevance import support, witnesses
            supported = [s for s in usable if support(c.text, witnesses(self._sources[s], self.full_text.get(s, "")))]
            if not supported:
                unsure.append("no individual passage supports all the stated details")
            elif all(self.origin(s) == "vendor" for s in supported):
                notes.append("Provider-reported capability. Independent performance was not established.")
        # People's needs, as told by somebody who may be selling the answer.
        if not wrong and NEED_CLAIM_RE.search(c.text) and not any(self.origin(s) == "independent" for s in usable):
            unsure.append("no independent source says so")
        if wrong:
            c.label = "UNVERIFIED"
            self.flag("error", "A date or figure in a claim is not in its source: " + "; ".join(wrong), c.text)
        elif unsure:
            c.label = "INFERRED"
            self.flag("warning", "A claim could not be fully confirmed, so it is no longer marked VERIFIED: " + "; ".join(unsure), c.text)
        notes += wrong + unsure

    def support(self, text: str, source_ids: list[str]) -> float:
        claim_terms = stem_set(text)
        if not claim_terms:
            return 0.0
        src_terms: set[str] = set()
        for sid in source_ids:
            src_terms |= stem_set(self.source_text(self._sources[sid]))
        best = len(claim_terms & src_terms) / len(claim_terms)
        # A whole page contains so many words that they must occur close together to count.
        for sid in source_ids:
            for p in passages(self.full_text.get(sid, "")):
                best = max(best, len(claim_terms & stem_set(p)) / len(claim_terms))
        return best

    def name_appears_in(self, name: str, sid: str) -> bool:
        """Is this product/company name actually present in the source's own text?"""
        src = self._sources.get(sid)
        if not src or not name.strip():
            return False
        hay = self.source_text(src).lower()
        n = name.lower().strip()
        if n in hay:
            return True
        compact = re.sub(r"[^a-z0-9]", "", n)
        return bool(compact) and (compact in re.sub(r"[^a-z0-9]", "", hay))

    def printed_name(self, name: str, sid: str, ordinary: set[str] = frozenset()) -> str | None:  # type: ignore[assignment]
        """The name as the source prints it. A model often adds describing words ("Tocsen Crash
        Sensor" for a page that says "Tocsen"), so fall back to the longest run of its words that the
        page prints and that starts with a brand: a word the page never writes in lower case (addresses aside) and that the idea does not use."""
        if self.name_appears_in(name, sid):
            return name
        src = self._sources.get(sid)
        text = re.sub(r"\S*(://|www\.|\.com|\.org|\.io|\.app)\S*", " ", self.source_text(src)) if src else ""
        words = re.findall(r"[A-Za-z0-9][\w'’.&]*", name)
        for size in range(len(words), 0, -1):
            for i in range(len(words) - size + 1):
                brand, run = words[i], r"\W+".join(re.escape(w) for w in words[i:i + size])
                if len(brand) < 4 or not brand[0].isupper() or topic_stem(brand.lower()) in ordinary or re.search(rf"\b{re.escape(brand.lower())}\b", text):
                    continue
                found = re.search(rf"\b{run}\b", text)
                if found:
                    return " ".join(words[i:i + size])
        return None

    def validate_claims(self, claims: list[Claim]) -> list[Claim]:
        return [self.validate_claim(c) for c in claims]
