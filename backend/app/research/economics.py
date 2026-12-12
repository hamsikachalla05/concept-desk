"""Unit economics read from the submitter's own numbers.

No language model is involved: the money amounts and percentages the submitter wrote are
parsed, and what the business keeps from each payment is simple arithmetic. The result is
a fact about the submission, not a forecast. When the numbers imply that the business keeps
nothing, or loses money on each payment, the report must say so plainly.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..schemas import IdeaIn

# Symbol or code before the number, or a word after it.
_CUR_BEFORE = r"(?P<cur>₹|rs\.?|inr|\$|usd|us\$|€|eur|£|gbp)"
_CUR_AFTER = r"(?P<cur2>rupees?|inr|dollars?|usd|euros?|eur|pounds?|gbp)"
_NUM = r"(?P<num>\d[\d,]*(?:\.\d+)?)"
_MULT = r"(?:\s?(?P<mult>k|lakh|lakhs|crore|crores|million|m|bn|billion)\b)?"
AMOUNT_RE = re.compile(rf"{_CUR_BEFORE}\s?{_NUM}{_MULT}|\b{_NUM.replace('num', 'num2')}{_MULT.replace('mult', 'mult2')}\s?{_CUR_AFTER}", re.I)
PERCENT_RE = re.compile(r"\b(?P<num>\d{1,3}(?:\.\d+)?)\s?(?:%|percent\b)", re.I)
SYMBOL = {"₹": "₹", "rs": "₹", "rs.": "₹", "inr": "₹", "rupee": "₹", "rupees": "₹", "$": "$", "usd": "$", "us$": "$", "dollar": "$", "dollars": "$",
          "€": "€", "eur": "€", "euro": "€", "euros": "€", "£": "£", "gbp": "£", "pound": "£", "pounds": "£"}
MULT = {"k": 1e3, "lakh": 1e5, "lakhs": 1e5, "crore": 1e7, "crores": 1e7, "million": 1e6, "m": 1e6, "bn": 1e9, "billion": 1e9}

# Money the customer pays in, and money that leaves the business again.
PRICE_BEFORE = re.compile(r"\b(pays?|paying|paid|charges?|charging|costs?|priced?( at)?|fees?( of)?|subscriptions?( of)?|tickets?( of)?|for|buy\w*( for)?)\W*(?:only |just |a |an |of )?$", re.I)
PRICE_AFTER = re.compile(r"^\W*(?:per|a|each|/)\s?(month|year|week|session|lesson|course|learner|user|customer|order|box|unit|seat|ride|visit)|^\s*(fee|subscription|price|ticket)", re.I)
OUT_AFTER = re.compile(
    r"^[^.;]{0,40}?\b(returned|refunded|refund|cash.?back|compensat\w*|paid (out )?to|goes to|go to|given to|passed (on )?to|shared with|"
    r"commission|payout|paid as|rebate|reward\w*|split with|covers?|pays? for|for the (mentor|seller|driver|partner|teacher|coach|host|creator|farmer|vendor|provider)\w*)", re.I)
OUT_BEFORE = re.compile(r"\b(returns?|refunds?|gives?( back)?|pays? (the )?(mentor|seller|driver|partner|teacher|coach|host|creator|farmer|vendor|provider)s?|"
                        r"cash.?back of|commission of|payout of)\W*(?:a |an |of )?$", re.I)
KEEP_AFTER = re.compile(r"^[^.;]{0,30}?\b(kept by|retained by|keeps?|for the platform|to the platform|platform (fee|share|keeps))", re.I)
KEEP_BEFORE = re.compile(r"\b(keeps?|retains?|earns?|platform (fee|share|commission) of)\W*(?:a |an |of |only |just )?$", re.I)
FREE_RE = re.compile(r"\b(free|no cost|at no charge|without charge)\b", re.I)


@dataclass
class Flow:
    amount: float
    what: str


@dataclass
class UnitEconomics:
    currency: str
    price: float
    price_what: str
    outflows: list[Flow] = field(default_factory=list)
    stated_keep: float | None = None
    sentence: str = ""

    @property
    def retained(self) -> float:
        if self.stated_keep is not None:
            return self.stated_keep
        return self.price - sum(f.amount for f in self.outflows)

    @property
    def problem(self) -> bool:
        """The business keeps nothing, or less than nothing, from each payment."""
        return bool(self.outflows) and self.retained <= 0.0001

    def money(self, v: float) -> str:
        sign = "-" if v < 0 else ""
        v = abs(v)
        return f"{sign}{self.currency}{int(v) if v == int(v) else round(v, 2)}"

    def summary(self) -> str:
        flows = [f"{self.money(f.amount)} {f.what}" for f in self.outflows]
        parts = ", ".join(flows[:-1]) + (" and " if len(flows) > 1 else "") + flows[-1] if flows else "nothing is paid out"
        keep = self.retained
        if keep < 0:
            kept = f"loses {self.money(-keep)}"
        else:
            kept = f"keeps {self.money(keep)}"
        return (f"Of each {self.money(self.price)} {self.price_what}, {parts}, so the business {kept} per payment "
                "before payment-processing fees, content, support and other running costs (calculated from your own figures).")


def _value(m: re.Match) -> tuple[str, float]:
    cur = (m.group("cur") or m.group("cur2") or "").lower()
    num = float((m.group("num") or m.group("num2")).replace(",", ""))
    mult = (m.group("mult") or m.group("mult2") or "").lower()
    return SYMBOL.get(cur, cur), num * MULT.get(mult, 1)


def _what(after: str) -> str:
    words = re.split(r"[,.;]|\band\b|\bwhile\b|\bwhereas\b", after, maxsplit=1)[0].strip()
    words = re.sub(r"^(is|are|will be|gets?|goes|go|of which)\s+", "", words, flags=re.I)
    return " ".join(words.split()[:6]) or "paid out"


def _sentences(idea: IdeaIn) -> list[str]:
    text = " ".join(filter(None, [idea.solution, idea.description, idea.problem]))
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text) if s.strip()]


def unit_economics(idea: IdeaIn) -> list[UnitEconomics]:
    """Each payment the submission describes, with what leaves the business again."""
    out: list[UnitEconomics] = []
    for sent in _sentences(idea):
        amounts = list(AMOUNT_RE.finditer(sent))
        if not amounts:
            continue
        price: UnitEconomics | None = None
        flows: list[Flow] = []
        keep = None
        for m in amounts:
            cur, v = _value(m)
            before, after = sent[: m.start()], sent[m.end():]
            clause = re.split(r"[,;]|\band\b|\bwhile\b|\bwhereas\b|(?=[₹$€£]|\d)", after, maxsplit=1)[0]
            if KEEP_AFTER.search(clause) or KEEP_BEFORE.search(before[-30:]):
                keep = v
            elif price is None and (PRICE_BEFORE.search(before[-40:]) or PRICE_AFTER.search(after)) and not OUT_AFTER.search(clause):
                what = "payment"
                unit = PRICE_AFTER.search(after)
                if unit and unit.group(1):
                    what = f"paid per {unit.group(1).lower()}"
                elif re.search(r"\bfor ([\w-]+(?: [\w-]+)?)", after[:40]):
                    what = "paid for " + re.search(r"\bfor ([\w-]+(?: [\w-]+)?)", after[:40]).group(1)  # type: ignore[union-attr]
                price = UnitEconomics(currency=cur, price=v, price_what=what, sentence=sent)
            elif OUT_AFTER.search(clause) or OUT_BEFORE.search(before[-40:]):
                if price is None or cur == price.currency:
                    flows.append(Flow(v, _what(after)))
        if price is None:
            continue
        for p in PERCENT_RE.finditer(sent):
            after = sent[p.end():]
            clause = re.split(r"[,;]|\band\b", after, maxsplit=1)[0]
            if OUT_AFTER.search(clause) or re.match(r"^[^.;]{0,25}\b(to|for) (the )?\w+", clause):
                flows.append(Flow(price.price * float(p.group("num")) / 100, f"({p.group(0)}) {_what(after)}"))
        price.outflows = flows
        price.stated_keep = keep
        out.append(price)
    return out


def free_offer(idea: IdeaIn) -> bool:
    return bool(FREE_RE.search(" ".join(filter(None, [idea.solution, idea.description]))))


def states_revenue(idea: IdeaIn) -> bool:
    text = " ".join(filter(None, [idea.title, idea.description, idea.solution, idea.problem]))
    return bool(AMOUNT_RE.search(text) or re.search(r"\b(pay|pays|paid|price|pricing|fee|fees|subscription|commission|revenue|sell|sells|charge|donat\w+|grant|sponsor\w*|funding)\b", text, re.I))
