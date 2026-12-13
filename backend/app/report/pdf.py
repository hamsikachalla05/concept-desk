"""Branded PDF export with ReportLab (pure Python, no system libraries needed)."""

from __future__ import annotations

import io
import re
from html import escape
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from ..schemas import Claim, Report
from .notices import is_outdated

FONT_DIR = Path(__file__).resolve().parent.parent / "assets" / "fonts"

IVORY = colors.HexColor("#FBF7EE")
CHALK = colors.HexColor("#D7D0B5")
SAND = colors.HexColor("#D4BDA7")
OXBLOOD = colors.HexColor("#651F18")
CLAY = colors.HexColor("#AA5C56")
SAGE = colors.HexColor("#928238")
MOSS = colors.HexColor("#4F4824")
OLIVE = colors.HexColor("#6A6D51")
PLUM = colors.HexColor("#653B42")
POWDER = colors.HexColor("#D5A18A")

LABEL_COLOURS = {"VERIFIED": OLIVE, "INFERRED": SAGE, "UNVERIFIED": CLAY, "NOT_FOUND": PLUM}

_fonts_ready = False


def _fonts() -> tuple[str, str, str, str, str]:
    global _fonts_ready
    try:
        if not _fonts_ready:
            pdfmetrics.registerFont(TTFont("Cormorant", str(FONT_DIR / "CormorantGaramond-SemiBold.ttf")))
            pdfmetrics.registerFont(TTFont("Cormorant-Italic", str(FONT_DIR / "CormorantGaramond-Italic.ttf")))
            pdfmetrics.registerFont(TTFont("DMSans", str(FONT_DIR / "DMSans-Regular.ttf")))
            pdfmetrics.registerFont(TTFont("DMSans-Bold", str(FONT_DIR / "DMSans-Bold.ttf")))
            pdfmetrics.registerFont(TTFont("Caveat", str(FONT_DIR / "Caveat-Regular.ttf")))
            pdfmetrics.registerFontFamily("DMSans", normal="DMSans", bold="DMSans-Bold", italic="DMSans", boldItalic="DMSans-Bold")
            _fonts_ready = True
        return "Cormorant", "Cormorant-Italic", "DMSans", "DMSans-Bold", "Caveat"
    except Exception:  # fonts missing: fall back to built-ins
        return "Times-Bold", "Times-Italic", "Helvetica", "Helvetica-Bold", "Times-Italic"


def render_pdf(report: Report, view: str = "deep") -> bytes:
    """view "deep": the full report in seven parts. view "brief": the Quick Brief, one or two pages."""
    serif, serif_i, sans, sans_b, hand = _fonts()
    st = {
        "title": ParagraphStyle("title", fontName=serif, fontSize=30, leading=34, textColor=OXBLOOD),
        "tag": ParagraphStyle("tag", fontName=serif_i, fontSize=13, leading=16, textColor=CLAY),
        "h2": ParagraphStyle("h2", fontName=serif, fontSize=18, leading=22, textColor=OXBLOOD, spaceBefore=14, spaceAfter=6),
        "h3": ParagraphStyle("h3", fontName=sans_b, fontSize=10, leading=13, textColor=MOSS, spaceBefore=6, spaceAfter=2),
        "body": ParagraphStyle("body", fontName=sans, fontSize=9.5, leading=13.5, textColor=MOSS, alignment=TA_LEFT),
        "small": ParagraphStyle("small", fontName=sans, fontSize=8, leading=11, textColor=OLIVE),
        "cell": ParagraphStyle("cell", fontName=sans, fontSize=8, leading=10.5, textColor=MOSS),
        "hand": ParagraphStyle("hand", fontName=hand, fontSize=14, leading=16, textColor=PLUM),
        "demo": ParagraphStyle("demo", fontName=sans_b, fontSize=10, leading=13, textColor=colors.white, backColor=PLUM,
                               borderPadding=(4, 6, 4, 6)),
    }
    src_ids = {s.id for s in report.sources}

    def label(lbl: str) -> str:
        c = LABEL_COLOURS.get(lbl, MOSS).hexval()[2:]
        return f'<font name="{sans_b}" size="7" color="#{c}">[{lbl.replace("_", " ")}]</font>'

    def claim(c: Claim) -> Paragraph:
        cites = " ".join(f"[{s}]" for s in c.source_ids if s in src_ids)
        note = f' <font color="#{OLIVE.hexval()[2:]}" size="7.5"><i>({escape(c.note)})</i></font>' if c.note else ""
        return Paragraph(f"{label(c.label)} {escape(c.text)} <font color='#{CLAY.hexval()[2:]}'>{cites}</font>{note}", st["body"])

    def table(rows: list[list], widths: list[float], header=True) -> Table:
        data = [[Paragraph(str(x), st["cell"]) if not isinstance(x, Paragraph) else x for x in r] for r in rows]
        t = Table(data, colWidths=widths, repeatRows=1 if header else 0)
        style = [
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LINEBELOW", (0, 0), (-1, -1), 0.3, SAND),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]
        if header:
            style += [("BACKGROUND", (0, 0), (-1, 0), CHALK)]
        t.setStyle(TableStyle(style))
        return t

    W = A4[0] - 36 * mm
    story: list = []
    idea = report.idea

    counter = [0]

    def section(_n: int, title: str) -> None:  # numbered in order, so an added section never leaves a gap
        counter[0] += 1
        story.append(Paragraph(f"<font color='#{POWDER.hexval()[2:]}'>{counter[0]:02d}</font>&nbsp;&nbsp;{escape(title)}", st["h2"]))

    def cited(text: str) -> str:
        return re.sub(r"\(?\b(S\d{1,3})\b\)?", lambda m: f"<font color='#{CLAY.hexval()[2:]}'>[{m.group(1)}]</font>" if m.group(1) in src_ids else "",
                      escape(text))

    if view == "brief":
        story += _brief_story(report, st, label, cited, table, W, sans_b)
        return _build(story, report, serif, sans, sans_b)

    # Cover ---------------------------------------------------------------------
    story += [Spacer(1, 30 * mm), Paragraph("concept desk.", st["title"]),
              Paragraph("A little desk for big ideas.", st["tag"]), Spacer(1, 14 * mm)]
    if report.is_demo:
        story += [Paragraph("DEMO DATA: every product, repository and paper in this report is fictional.", st["demo"]), Spacer(1, 6 * mm)]
    if report.mode == "evidence_only":
        story += [Paragraph("EVIDENCE ONLY: this is not a complete AI analysis. See the first line of the summary.", st["demo"]), Spacer(1, 6 * mm)]
    if is_outdated(report):
        story += [Paragraph("EARLIER METHOD: made with an earlier, score-based method. Its scores are kept at the end as a historical record "
                            "only, not as a current assessment. Run it again for the current written analysis.", st["demo"]), Spacer(1, 6 * mm)]
    story += [Paragraph("Research report", st["h3"]),
              Paragraph(escape(idea.title), ParagraphStyle("it", parent=st["title"], fontSize=24, leading=28)),
              Spacer(1, 4 * mm), Paragraph(escape(idea.description), st["body"]), Spacer(1, 8 * mm),
              Paragraph(f"Generated {report.generated_at:%d %B %Y, %H:%M} UTC · mode: {report.mode.replace('_', ' ')} · "
                        f"{len(report.sources)} sources", st["small"]),
              Spacer(1, 4 * mm),
              Paragraph("Evidence labels: VERIFIED = directly supported by retrieved sources; INFERRED = interpretation; "
                        "UNVERIFIED = insufficient evidence; NOT FOUND = nothing relevant in the sources searched.", st["small"]),
              PageBreak()]

    p = report.profile
    qs = {q.key: q for q in report.sections}

    def sub(title: str) -> None:
        story.append(Paragraph(escape(title), ParagraphStyle("sub", parent=st["h3"], fontSize=11.5, leading=14, textColor=OXBLOOD, spaceBefore=10)))

    def qblock(key: str) -> None:
        q = qs.get(key)
        if not q:
            return
        block = [Paragraph(escape(q.title) + (" <font size='7.5'>(written from the evidence alone)</font>" if q.written_by == "evidence" else ""),
                           ParagraphStyle("qh", parent=st["h3"], fontSize=11.5, leading=14, textColor=OXBLOOD, spaceBefore=8)),
                 Paragraph(cited(q.assessment), st["body"])]
        if q.key == "originality":
            block.append(table([["Proposed contribution", "Demonstrated so far"],
                                [escape(q.proposed or "Not stated in the submission."),
                                 escape(q.demonstrated or "Nothing demonstrated yet, according to the submission.")]], [W / 2, W / 2]))
        if q.evidence:
            block.append(Paragraph("Evidence", st["h3"]))
            block.append(table([["Source", "Role", "What it shows"]] +
                               [[f"[{e.source_id}]", e.role, Paragraph(escape(e.shows) + (f' <i>"{escape(e.quote)}"</i>' if e.quote_checked and e.quote else ""),
                                                                       st["cell"])] for e in q.evidence],
                               [14 * mm, 30 * mm, W - 44 * mm]))
        for title, items in (("Limitations and uncertainty", q.limitations), ("Recommendations", q.recommendations)):
            if items:
                block.append(Paragraph(title, st["h3"]))
                block += [Paragraph(f"· {cited(i)}", st["body"]) for i in items]
        story.append(KeepTogether(block[:3]))
        story.extend(block[3:])

    # 1 ---------------------------------------------------------------------------------------------------------
    section(1, "Key findings")
    story += [claim(c) for c in report.executive_summary]
    said = {" ".join(c.text.lower().split()) for c in report.executive_summary}
    final = [c for c in report.final_assessment if " ".join(c.text.lower().split()) not in said]
    if final:
        sub("Final assessment")
        story += [claim(c) for c in final]

    # 2 ---------------------------------------------------------------------------------------------------------
    section(2, "Idea and problem overview")
    story.append(table([["Aspect", "Summary"], ["Core problem", escape(p.core_problem)], ["Proposed solution", escape(p.proposed_solution)],
                        ["Main functionality", escape(p.main_functionality)], ["Key features", escape("; ".join(p.key_features))],
                        ["Keywords", escape(", ".join(p.keywords))]], [35 * mm, W - 35 * mm]))
    if report.problem_audience:
        sub("Problem and target audience")
        story += [claim(c) for c in report.problem_audience]

    # 3 ---------------------------------------------------------------------------------------------------------
    section(3, "Competitive landscape and existing solutions")
    sub("Existing products")
    if report.competitors:
        story.append(table([["Product", "Type", "What the source says", "Source"]] +
                           [[escape(c.name), c.kind, Paragraph(f"{label(c.description.label)} {escape(c.description.text)}", st["cell"]),
                             f"[{c.source_ids[0]}]"] for c in report.competitors],
                           [32 * mm, 20 * mm, W - 70 * mm, 18 * mm]))
    else:
        story.append(Paragraph(f"{label('NOT_FOUND')} No competitors were identified among the sources searched.", st["body"]))
    cmp = report.comparison
    if cmp.rows and cmp.features:
        sub("Feature comparison")
        fw = (W - 34 * mm) / len(cmp.features)
        story.append(table([["Product"] + [escape(f) for f in cmp.features]] +
                           [[f"{escape(r.competitor)} [{r.source_id}]"] + ["mentioned" if r.cells.get(f) == "mentioned" else "not found" for f in cmp.features]
                            for r in cmp.rows], [34 * mm] + [fw] * len(cmp.features)))
        story.append(Paragraph(escape(cmp.method), st["small"]))
    sub("Open-source projects")
    if report.open_source:
        story.append(table([["Repository", "Description", "Stars", "Language", "Updated", "Src"]] +
                           [[escape(r.full_name), escape(" ".join(filter(None, [r.description, r.relevance_note])) or "-"), str(r.stars if r.stars is not None else "-"), r.language or "-",
                             (r.updated_at or "-")[:10], f"[{r.source_id}]"] for r in report.open_source],
                           [40 * mm, W - 102 * mm, 14 * mm, 18 * mm, 18 * mm, 12 * mm]))
    else:
        story.append(Paragraph(f"{label('NOT_FOUND')} No relevant repositories were found in the searches run.", st["body"]))
    sub("Academic research")
    if report.research:
        for pa in report.research:
            authors = ", ".join(pa.authors[:4]) + (" et al." if len(pa.authors) > 4 else "")
            story.append(KeepTogether([
                Paragraph(f"<b>{escape(pa.title)}</b> ({pa.year or 'n.d.'}) [{pa.source_id}] · {pa.relationship}", st["body"]),
                Paragraph(escape(f"{authors}. {pa.venue or ''} {('DOI ' + pa.doi) if pa.doi else pa.url}"), st["small"]),
                claim(pa.explanation), Spacer(1, 3)]))
    else:
        story.append(Paragraph(f"{label('NOT_FOUND')} No relevant papers were found in the academic sources searched.", st["body"]))
    qblock("existing_work")  # what exists comes first; how the idea compares with it follows

    # 4 ---------------------------------------------------------------------------------------------------------
    section(4, "Originality, differentiation and opportunities")
    for key in ("originality", "differentiation", "potential"):
        qblock(key)
    if not qs:
        sub("Novelty and similarity")
        story.append(claim(report.novelty.statement))
    if report.gaps:
        sub("Gaps and opportunities")
        story += [claim(c) for c in report.gaps]
    if report.differentiation:
        sub("Differentiation strategies")
        for s in report.differentiation:
            story += [Paragraph(f"<b>{escape(s.title)}</b>", st["body"]), claim(s.rationale), Spacer(1, 3)]

    # 5 ---------------------------------------------------------------------------------------------------------
    section(5, "Technical and practical feasibility")
    qblock("feasibility")
    f = report.feasibility
    sub("Feasibility factors")
    if f.complexity:
        story.append(Paragraph(f"Overall complexity: <b>{f.complexity}</b>", st["body"]))
    story.append(table([["Factor", "Level", "Why"]] + [[escape(x.name), x.level, escape(x.note)] for x in f.factors],
                       [40 * mm, 18 * mm, W - 58 * mm]))
    for title, items in (("External APIs", f.external_apis), ("Data dependencies", f.data_dependencies),
                         ("Bottlenecks", f.bottlenecks), ("Security considerations", f.security)):
        if items:
            story.append(Paragraph(title, st["h3"]))
            story.append(Paragraph(escape(" · ".join(items)), st["body"]))
    story.append(Paragraph("Estimated effort", st["h3"]))
    story.append(claim(f.effort_estimate))
    if report.stack:
        sub("Suggested technology stack")
        story.append(table([["Layer", "Choice", "Reason"]] + [[escape(s.layer), escape(s.choice), escape(s.reason)] for s in report.stack],
                           [28 * mm, 50 * mm, W - 78 * mm]))
    if report.risks:
        sub("Risks")
        story.append(table([["Risk", "Severity", "Mitigation"]] + [[escape(r.risk), r.severity, escape(r.mitigation)] for r in report.risks],
                           [W * 0.45, 18 * mm, W * 0.55 - 18 * mm]))

    # 6 ---------------------------------------------------------------------------------------------------------
    section(6, "Recommended action plan")
    sub("First version")
    story.append(Paragraph(escape(report.mvp.summary), st["body"]))
    for title, items in (("In the first version", report.mvp.features), ("Not yet", report.mvp.out_of_scope), ("Architecture", report.mvp.architecture)):
        if items:
            story.append(Paragraph(title, st["h3"]))
            story += [Paragraph(f"· {escape(i)}", st["body"]) for i in items]
    if report.roadmap:
        sub("Roadmap")
        story.append(table([["Phase", "Duration", "Work"]] + [[escape(r.phase), escape(r.duration), escape("; ".join(r.items))] for r in report.roadmap],
                           [28 * mm, 24 * mm, W - 52 * mm]))

    # 7 ---------------------------------------------------------------------------------------------------------
    section(7, "Research library and sources")
    sub("Search coverage and limitations")
    lim = report.limitations
    story.append(table([["Source", "Status", "Queries ok / failed", "Results kept"]] +
                       [[escape(pr.label), "searched" if pr.available else "not searched", f"{pr.queries_ok} / {pr.queries_failed}", str(pr.results)]
                        for pr in lim.providers], [60 * mm, 30 * mm, 35 * mm, W - 125 * mm]))
    story += [Paragraph(f"· {escape(n)}", st["small"]) for n in lim.notes]
    story.append(Paragraph(f"Retrieval date: {lim.retrieved_at:%d %B %Y, %H:%M} UTC", st["small"]))
    sub("Sources")
    story.append(table([["ID", "Source", "Type", "Check"]] +
                       [[s.id, Paragraph(f"{escape(s.title)}<br/><font color='#{CLAY.hexval()[2:]}'>{escape(s.url)}</font>", st["cell"]),
                         s.provider, s.verification] for s in report.sources],
                       [12 * mm, W - 62 * mm, 26 * mm, 24 * mm]))

    if report.scores:
        story.append(PageBreak())
        story.append(Paragraph("Earlier scores (historical)", st["h2"]))
        story.append(Paragraph("Made with an earlier, score-based method that Concept Desk no longer uses. Kept for reference only: they are "
                               "not a current assessment and cannot be compared with new reports. They were transparent heuristics over the "
                               "sources retrieved, not probabilities or predictions of success.", st["small"]))
    if any(s.engine == "v2" for s in report.scores):  # (only for earlier reports)
        story.append(Paragraph("Each dimension is rated separately on written 0-4 criteria; there is no overall score. Criteria without "
                               "enough evidence are left unrated, never counted as 0. The weights and the 60% coverage threshold are an "
                               "unvalidated heuristic.", st["small"]))
    for s in report.scores:
        if s.engine == "v2":
            story += _v2_score(s, st, table, W)
            continue
        story.append(KeepTogether([
            Paragraph(f"<b>{escape(s.name)}: {f'{s.value}/100' if s.value is not None else 'not scored'}</b> ({s.band}, confidence {s.confidence})", st["body"]),
            Paragraph(f"Method: {escape(s.method)}", st["small"]),
            *([Paragraph("Criteria: " + escape("; ".join(s.criteria)), st["small"])] if s.criteria else []),
            Paragraph(f"Inputs: {escape(str(s.inputs))}", st["small"]),
            Paragraph(escape(s.explanation), st["small"]), Spacer(1, 5)]))

    return _build(story, report, serif, sans, sans_b)


def _build(story: list, report: Report, serif: str, sans: str, sans_b: str) -> bytes:
    idea = report.idea
    buf = io.BytesIO()

    def frame(canvas, doc) -> None:
        canvas.saveState()
        canvas.setFillColor(IVORY)
        canvas.rect(0, 0, A4[0], A4[1], stroke=0, fill=1)
        canvas.setStrokeColor(SAND)
        canvas.setLineWidth(0.4)
        canvas.line(18 * mm, 14 * mm, A4[0] - 18 * mm, 14 * mm)
        canvas.setFont(serif, 10)
        canvas.setFillColor(OXBLOOD)
        canvas.drawString(18 * mm, 9 * mm, "concept desk.")
        canvas.setFont(sans, 7.5)
        canvas.setFillColor(OLIVE)
        txt = f"{idea.title[:60]} · page {doc.page}"
        if report.is_demo:
            txt = "DEMO DATA · " + txt
        elif report.mode == "evidence_only":
            txt = "EVIDENCE ONLY · " + txt
        canvas.drawRightString(A4[0] - 18 * mm, 9 * mm, txt)
        if report.is_demo:
            canvas.setFont(sans_b, 60)
            canvas.setFillColor(colors.Color(0.4, 0.23, 0.26, alpha=0.06))
            canvas.translate(A4[0] / 2, A4[1] / 2)
            canvas.rotate(35)
            canvas.drawCentredString(0, 0, "DEMO DATA")
        canvas.restoreState()

    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=18 * mm, bottomMargin=20 * mm,
                            title=f"Concept Desk report: {idea.title}", author="Concept Desk")
    doc.build(story, onFirstPage=frame, onLaterPages=frame)
    return buf.getvalue()


STATUS_TEXT = {"supported": "from sources", "submission_only": "from the submission only", "insufficient": "insufficient evidence"}


def _v2_score(s, st, table, W) -> list:
    """One Evaluation Engine V2 dimension: state, criteria with weights and ratings, evidence, confidence."""
    head = f"{s.value}/100" if s.value is not None else "withheld"
    out = [Paragraph(f"<b>{escape(s.name)}: {head}</b> ({escape(s.state or '')}, confidence {s.confidence})", st["body"])]
    if s.higher_is:
        out.append(Paragraph(f"Higher means {escape(s.higher_is)}.", st["small"]))
    out.append(Paragraph(escape(s.explanation), st["small"]))
    for n in s.notes:
        out.append(Paragraph(escape(n), st["small"]))
    for v in s.variants:
        out.append(Paragraph(f"{escape(v.label)}: {v.value if v.value is not None else 'withheld'} ({v.state})", st["small"]))
    rows = [["Criterion (weight)", "Rating", "Basis and evidence"]]
    prop = {c.key: c for v in s.variants if v.key == "proposed" for c in v.criteria_detail}
    for c in s.criteria_detail:
        ev = "; ".join(f"[{e.source_id}] {e.exists}" + (" (quote found)" if e.quote_checked else "") for e in c.evidence)
        basis = "not part of this idea" if not c.applicable else STATUS_TEXT.get(c.status, c.status)
        note = " ".join(filter(None, [basis, f"Counts as: {escape(c.role)}." if c.role and c.applicable else "", ev,
                                      escape(c.reasoning[:300]), *(f"Adjusted: {escape(a)}" for a in c.adjustments)]))
        rows.append([f"{escape(c.name)} ({round(c.weight * 100)}%{', essential' if c.essential else ''})",
                     "n/a" if not c.applicable else ("not rated" if c.rating is None else f"{c.rating}/4")
                     + (f" (if claims hold: {prop[c.key].rating}/4)" if c.key in prop and prop[c.key].rating is not None else ""), note])
    out.append(table(rows, [W * 0.32, 18 * mm, W * 0.68 - 18 * mm]))
    if s.confidence_parts:
        out.append(Paragraph("Confidence: " + ", ".join(f"{k.replace('_', ' ')} {round(v * 100)}%" for k, v in s.confidence_parts.items()), st["small"]))
    for c in s.confidence_caps:
        out.append(Paragraph(f"Capped: {escape(c)}", st["small"]))
    for lim in s.limitations:
        out.append(Paragraph(f"Limitation: {escape(lim)}", st["small"]))
    if s.next_action:
        out.append(Paragraph(f"<b>Next:</b> {escape(s.next_action)}", st["small"]))
    out.append(Paragraph(f"Method: {escape(s.method)}", st["small"]))
    out.append(Spacer(1, 6))
    return out


CATEGORY_TEXT = {"software": "Software", "ai_ml": "AI / ML", "saas": "SaaS", "research": "Research", "hardware": "Hardware",
                 "social_impact": "Social impact", "consumer": "Consumer product", "other": "Other"}
KIND_TEXT = {"evidence": "Evidence", "inference": "Inference", "assumption": "Assumption", "missing": "Missing evidence", "action": "Next step"}
KIND_COLOUR = {"evidence": OLIVE, "inference": SAGE, "assumption": CLAY, "missing": PLUM, "action": OXBLOOD}


def _brief_story(report: Report, st: dict, label, cited, table, W: float, sans_b: str) -> list:
    """The Quick Brief: what matters, in the order a reader decides, with the evidence kind of every line."""
    from .brief import build_brief  # noqa: PLC0415

    b = report.brief or build_brief(report)
    out: list = []
    h = ParagraphStyle("bh", parent=st["h3"], fontSize=11, leading=14, textColor=OXBLOOD, spaceBefore=9, spaceAfter=2)

    def tag(kind: str) -> str:
        return f'<font name="{sans_b}" size="6.5" color="#{KIND_COLOUR[kind].hexval()[2:]}">{KIND_TEXT[kind].upper()}</font>'

    def item(x, bullet: str = "") -> Paragraph:
        ids = " ".join(f"[{i}]" for i in x.source_ids if f"[{i}]" not in cited(x.text))
        cites = f" <font color='#{CLAY.hexval()[2:]}'>{ids}</font>" if ids else ""
        lead = "" if x.kind == "action" else f"{tag(x.kind)}&nbsp;&nbsp;"
        return Paragraph(f"{bullet}{lead}{cited(x.text)}{cites}", st["body"])

    out += [Paragraph("concept desk. · Quick Brief", st["h3"]),
            Paragraph(escape(report.idea.title), ParagraphStyle("bt", parent=st["title"], fontSize=20, leading=24)),
            Paragraph(f"{CATEGORY_TEXT.get(report.idea.category, report.idea.category)} · {report.generated_at:%d %B %Y} · "
                      f"{'research lens' if b.lens == 'research' else b.lens + ' lens'} · no scores or ratings", st["small"])]
    if report.is_demo:
        out.append(Paragraph("DEMO DATA: every product, repository and paper here is fictional.", st["demo"]))
    if report.mode == "evidence_only":
        out.append(Paragraph("EVIDENCE ONLY: the AI did not write this report.", st["demo"]))
    out.append(Spacer(1, 3 * mm))

    out.append(Paragraph("Key finding", h))
    out += [item(x) for x in b.conclusion]
    if b.similar:
        out += [Paragraph("Does something similar exist?", h), item(b.similar)]
    if b.closest:
        out.append(Paragraph("Closest existing work", h))
        out.append(table([["Name", "Type", "How close", "What the source shows", "Src"]] +
                         [[Paragraph(escape(m.name), st["cell"]), m.type, m.closeness, Paragraph(escape(m.what), st["cell"]), f"[{m.source_id}]"] for m in b.closest],
                         [42 * mm, 18 * mm, 26 * mm, W - 98 * mm, 12 * mm]))
    if b.differentiation:
        out += [Paragraph("Strongest potential differentiation", h), item(b.differentiation)]
    if b.feasibility:
        out.append(Paragraph("Feasibility constraints", h))
        out += [item(x, "· ") for x in b.feasibility]
    if b.challenge or b.gaps:
        out.append(Paragraph("Biggest unresolved challenge and evidence gaps", h))
        if b.challenge:
            out.append(item(b.challenge))
        out += [item(x, "· ") for x in b.gaps]
    if b.next_steps:
        out.append(Paragraph("Next steps, in priority order", h))
        out += [item(x, f"{n}. ") for n, x in enumerate(b.next_steps, 1)]
    out.append(Paragraph("Research coverage", h))
    out.append(Paragraph(escape(b.coverage), st["small"]))
    out += [Paragraph(f"· {escape(n)}", st["small"]) for n in b.coverage_notes]
    out.append(Paragraph("Evidence means a cited source states it; inference is a judgement from the sources; assumption is not yet "
                         "supported; missing evidence is something the search did not find. The Deep Research PDF has every source, "
                         "comparison and recommendation.", st["small"]))
    cited_ids = []
    for x in [*b.conclusion, b.similar, b.differentiation, b.challenge, *b.feasibility, *b.gaps, *b.next_steps]:
        if x:
            cited_ids += x.source_ids + re.findall(r"\b(S\d{1,3})\b", x.text)
    cited_ids += [m.source_id for m in b.closest]
    by_id = {s.id: s for s in report.sources}
    used = [by_id[i] for i in dict.fromkeys(cited_ids) if i in by_id]
    if used:
        out.append(Paragraph("Sources cited in this brief", h))
        out += [Paragraph(f"[{s.id}] {escape(s.title)} <font color='#{CLAY.hexval()[2:]}'>{escape(s.url)}</font>", st["small"]) for s in used]
    return out
