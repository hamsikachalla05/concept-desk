"""Rule-based technical feasibility signals.

These rules read the idea text for well-known sources of engineering complexity. They are
general engineering judgement, so everything derived from them is labelled INFERRED.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from ..schemas import FeasibilityFactor, IdeaIn, StackItem
from .ideatype import stack_for


@dataclass(frozen=True)
class Rule:
    key: str
    name: str
    pattern: str
    level: str  # moderate | high
    note: str
    apis: tuple[str, ...] = ()
    data: tuple[str, ...] = ()
    security: tuple[str, ...] = ()
    bottleneck: str | None = None


RULES: list[Rule] = [
    Rule("hardware", "Physical hardware", r"\b(hardware|sensors?|(physical|smart|iot|wearable|custom|handheld) devices?|wearables?|iot|robots?|robotics|drones?|arduino|raspberry pi|3d.?print\w*|embedded|microcontroller\w*|esp32)\b",
         "high", "Physical products add prototyping, sourcing, certification and manufacturing cycles that software does not have.",
         bottleneck="Hardware iteration cycles are slow and costly compared with software."),
    # Training intent only: mentioning data or a dataset is not the same as training a model.
    Rule("ml_training", "Custom model training", r"\b(train(s|ed|ing)? (a |an |our |the |custom |its own |new )?(\w+ )?(models?|classifiers?|networks?|detectors?)|fine.?tun\w*|computer vision|image recognition|object detection|photo (diagnos|identif|recogni)\w*|(build|builds|building|develop|developing|create|creating) (a |an )?(\w+ ){0,2}(classifiers?|predictive models?|forecasting models?|ml models?|machine.learning models?|deep.learning models?)|deep learning|neural net\w*)\b",
         "high", "Training or fine-tuning models needs labelled data, evaluation and compute.",
         data=("Labelled training and evaluation data",), bottleneck="Collecting and labelling enough representative data."),
    Rule("llm", "Language-model features", r"\b(ai|llms?|gpt|gemini|claude|chatbots?|language models?|generative|ai assistants?|ai agents?|agentic|"
         r"(auto(matically)?[- ])?summari[sz](e|es|ed|ing) (\w+ ){0,4}(with|using|by) (an? )?(ai|llms?|gpt|language models?|models?)|"
         r"(ai|llm|model)[- ](generated|written|powered) summar(y|ies))\b",
         "moderate", "Hosted LLM APIs make prototypes fast, but quality evaluation, cost control and hallucination handling take real work.",
         apis=("A hosted LLM API",), security=("Prompt-injection and data-leakage review for any user content sent to the model",),
         bottleneck="Per-request model cost and latency at scale."),
    Rule("safety", "Safety-critical behaviour", r"\b(((car|vehicle|bike|bicycle|road|traffic|motorcycle) )(crash(es)?|collisions?)|crash detection|collision (detection|avoidance)|"
         r"fall detection|emergenc(y|ies)|life.?saving|safety.critical|medical device)\b",
         "high", "People may rely on it in an emergency, so missed and false alarms both matter and must be measured.",
         bottleneck="Proving that it works reliably when it matters."),
    Rule("regulated", "Regulated activity", r"\b(controlled (substances?|drugs?)|dea|fda|regulators?|regulated|licen[cs](e|ed|ing)|compliance|food safety|human (remains|tissue))\b",
         "high", "Regulators set rules for this, and they differ by place.",
         bottleneck="Finding out which rules apply, and meeting them."),
    Rule("biological", "Biological or chemical process", r"\b(compost\w*|ferment\w*|biodegrad\w*|cosmetics?|supplements?|seedlings?|saplings?|soil)\b",
         "moderate", "Living or chemical processes vary between batches and need safety and quality tests.",
         bottleneck="Getting the same result in every batch."),
    Rule("field_work", "Sampling and laboratory work", r"\b((soil|water|air|blood|tissue|sediment|field|environmental|biological|plant|core|swab|urine) samples?|sample collection|"
         r"collect(ing)? samples|field (work|study|sampling|trials?)|laborator(y|ies)|lab (tests?|analysis|work)|spectroscop\w*|microplastics?)\b",
         "moderate", "Field sampling and lab analysis need access, instruments and contamination controls.",
         bottleneck="Enough repeat samples to separate the effect from background variation."),
    Rule("realtime", "Real-time features", r"\b(real.?time|live (chat|updates?|collaboration|streaming|tracking|video)|streaming|multiplayer|collaborative (editing|whiteboard|documents?)|co.?editing|sync|syncs|syncing|synced|synchroni[sz]\w*)\b",
         "moderate", "Real-time sync needs websockets or a realtime service and careful conflict handling."),
    Rule("mobile", "Native mobile app", r"\b(mobile|ios|android|iphone|smartphone|app store)\b",
         "moderate", "Shipping to app stores adds review cycles and a second codebase unless a cross-platform framework is used."),
    Rule("health", "Health or medical data", r"\b(healthcare|medical|patients?|clinical|therapy|mental health|hipaa|symptoms? checker)\b",
         "high", "Health data brings regulatory obligations (for example HIPAA or GDPR special-category data) and higher safety stakes.",
         security=("Regulated handling of health data, consent and audit logging",)),
    Rule("finance", "Payments or financial data", r"\b(payments?|payouts?|bank accounts?|banking|fintech|financial (data|advice|transactions?|records)|investment (portfolios?|accounts?|advice|platforms?|apps?)|investing|investors?\' portfolios?|portfolio management|stock trading|trading platform|crypto\w*|digital wallets?|e.?wallets?|loans?|lending|insurance|credit cards?)\b",
         "high", "Money movement and financial advice are regulated and attract fraud.",
         apis=("A payments provider such as a PCI-compliant processor",), security=("PCI scope, fraud controls and strong authentication",)),
    Rule("children", "Children's data", r"\b(children|child\'s|kids?|minors?|under.?13|k.?12|primary school|elementary school|preschool\w*|toddlers?)\b",
         "moderate", "Products for children face consent and privacy rules (for example COPPA) and need careful safeguarding.",
         security=("Age-appropriate design and parental consent where required",)),
    Rule("marketplace", "Two-sided marketplace", r"\b(marketplace|two.?sided|buyers? and sellers?|connects? \w+ with \w+|gig economy|gig workers?)\b",
         "moderate", "Marketplaces are technically ordinary but need both sides to show up before either gets value.",
         bottleneck="Cold start: liquidity on both sides of the market."),
    Rule("scraping", "Third-party data collection", r"\b(scrap(e|es|ed|ing|ers?)\b|web crawl\w*|crawl(s|ing)? (websites?|the web|pages)|aggregat\w+ (listings|prices|deals|reviews|news|content|data from)|price track\w*|monitor\w* (prices|websites))\b",
         "moderate", "Depending on other sites' data risks blocking, terms-of-service conflicts and brittle parsers.",
         data=("Third-party website or API data, subject to their terms",), bottleneck="Upstream sites changing or blocking access."),
    Rule("location", "Location and maps", r"\b(on a map|interactive maps?|maps? (view|api|sdk)|gps|geolocation|geospatial|location.based|user\'?s? location|nearby|turn.by.turn|navigation app)\b",
         "moderate", "Mapping APIs are reliable but priced per request, and location data is sensitive.",
         apis=("A maps / geocoding API",), security=("Location privacy and minimisation",)),
    Rule("blockchain", "Blockchain", r"\b(blockchain|web3|smart contract|nft|on.?chain)\b",
         "high", "Smart contracts are hard to change once deployed and need security audits.",
         security=("Smart-contract audit before handling value",)),
    Rule("audio_video", "Audio or video processing", r"\b(video|audio|speech|voice|transcri\w+|camera)\b",
         "moderate", "Media processing is compute-heavy and storage-heavy.",
         apis=("A speech-to-text or media processing API",)),
    Rule("integrations", "Integrations with other tools", r"\b(integrat(e|es|ion|ions) with|plugins?|browser extensions?|apis?|third.party (services?|data)|calendar|slack|notion|gmail|outlook|whatsapp)\b",
         "moderate", "Each integration has its own auth, rate limits and change cadence.",
         apis=("Third-party integration APIs (OAuth per provider)",)),
]


def _idea_text(idea: IdeaIn) -> str:
    return " ".join(filter(None, [idea.title, idea.description, idea.problem, idea.solution, idea.tech_preferences])).lower()


NEGATION = re.compile(r"\b(no|not|without|never|don'?t|doesn'?t|does not|do not|instead of|rather than|avoid\w*|no need (for|to))\W+(\w+\W+){0,3}$")


def _proposed(pattern: str, text: str) -> re.Match | None:
    """The first match the submitter actually proposes: "without training a model" does not count."""
    for m in re.finditer(pattern, text):
        if not NEGATION.search(text[max(0, m.start() - 40): m.start()]):
            return m
    return None


def triggers(idea: IdeaIn, rules: list[Rule]) -> dict[str, str]:
    """The words in the submission that switched each rule on (so the report can show why)."""
    text = _idea_text(idea)
    out: dict[str, str] = {}
    for r in rules:
        m = _proposed(r.pattern, text)
        out[r.name] = m.group(0) if m else f"category: {idea.category}"
    return out


def detect(idea: IdeaIn) -> list[Rule]:
    text = _idea_text(idea)
    hits = [r for r in RULES if _proposed(r.pattern, text)]
    if idea.category == "hardware" and not any(r.key == "hardware" for r in hits):
        hits.insert(0, RULES[0])
    if idea.category == "ai_ml" and not any(r.key in ("ml_training", "llm") for r in hits):
        # An AI/ML idea that predicts or classifies needs a trained model; otherwise assume a hosted language model.
        predictive = re.search(r"\b(predict\w*|forecast\w*|classif\w*|detect\w*|recogni[sz]\w*|estimat\w*)\b", text)
        hits.append(next(r for r in RULES if r.key == ("ml_training" if predictive else "llm")))
    return hits


BUSINESS_FACTOR_RE = re.compile(r"\b(unit economics|revenue|financ\w*|sustainab\w*|customer acquisition|acquisition|pricing|price|accessib\w*|operational|operations|"
                                r"demand|marketing|distribution|go.to.market|margin\w*|cash.?flow|funding)\b", re.I)


def is_business(factor: FeasibilityFactor) -> bool:
    return bool(BUSINESS_FACTOR_RE.search(factor.name))


def technical(factors: list[FeasibilityFactor]) -> list[FeasibilityFactor]:
    """The difficulties of building it; money and customers are judged separately."""
    return [f for f in factors if not is_business(f)]


def complexity_of(rules: list[Rule]) -> str:
    high = sum(1 for r in rules if r.level == "high")
    moderate = sum(1 for r in rules if r.level == "moderate")
    if high >= 2 or (high == 1 and moderate >= 2):
        return "high"
    if high == 1 or moderate >= 2:
        return "moderate"
    return "low"


def factors(rules: list[Rule], idea: IdeaIn | None = None, kind: str = "software") -> list[FeasibilityFactor]:
    why = triggers(idea, rules) if idea else {}
    out = [FeasibilityFactor(name=r.name, level=r.level,  # type: ignore[arg-type]
                             note=r.note + (f' Detected from "{why[r.name]}" in your submission.' if r.name in why else ""))
           for r in rules]
    if not out and kind != "software":
        return []
    if not out:
        out.append(FeasibilityFactor(name="Standard web application", level="low",
                                     note="No unusual sources of complexity were detected in the description."))
    return out


def effort_text(complexity: str) -> str:
    return {
        "low": "A focused MVP is plausibly a few weeks of work for one experienced developer.",
        "moderate": "A focused MVP is plausibly one to three months for a small team, depending on how much of the complexity is in the first version.",
        "high": "Expect several months for a credible MVP, with specialist skills for the high-complexity parts.",
    }[complexity]


def suggest_stack(idea: IdeaIn, rules: list[Rule], kind: str = "software") -> list[StackItem]:
    if kind != "software":
        return stack_for(kind, idea)
    keys = {r.key for r in rules}
    stack = [
        StackItem(layer="Frontend", choice="React + TypeScript (Vite)" if "mobile" not in keys else "React Native (Expo) + TypeScript",
                  reason="Large ecosystem and fast iteration; " + ("one codebase for iOS and Android." if "mobile" in keys else "deploys as a static site.")),
        StackItem(layer="Backend", choice="Python FastAPI" if keys & {"ml_training", "llm", "audio_video"} else "Node.js (Fastify) or Python FastAPI",
                  reason="Python is the natural home for ML and data work." if keys & {"ml_training", "llm", "audio_video"} else "Either is well supported; pick what the team knows."),
        StackItem(layer="Database", choice="PostgreSQL (for example via Supabase)",
                  reason="Relational data, JSON columns and row-level security cover most MVPs."),
    ]
    if "llm" in keys:
        stack.append(StackItem(layer="AI", choice="A hosted LLM API with structured outputs",
                               reason="Avoids hosting models; keep prompts versioned and evaluate outputs."))
    if "ml_training" in keys:
        stack.append(StackItem(layer="ML", choice="PyTorch or scikit-learn, with experiment tracking",
                               reason="Standard tools for training and evaluating custom models."))
    if "realtime" in keys:
        stack.append(StackItem(layer="Realtime", choice="WebSockets or a managed realtime service",
                               reason="Needed for live updates and collaboration."))
    if "hardware" in keys:
        stack.append(StackItem(layer="Hardware", choice="Off-the-shelf dev boards (ESP32 / Raspberry Pi) for prototypes",
                               reason="Validate behaviour before custom electronics."))
    if "location" in keys:
        stack.append(StackItem(layer="Maps", choice="A maps SDK (for example Mapbox or Google Maps Platform)",
                               reason="Geocoding and display; watch per-request pricing."))
    if idea.tech_preferences:
        stack.append(StackItem(layer="Your preference", choice=idea.tech_preferences,
                               reason="Listed in the submission; weigh it against the suggestions above."))
    stack.append(StackItem(layer="Hosting", choice="Vercel or Netlify (frontend) + Render or Fly.io (API)",
                           reason="Low-ops hosting with free or cheap tiers for an MVP."))
    return stack
