"""Editable exports. They carry the selected content in one plain layout, not the visual template."""
import io, re

SECTIONS = ("experience", "education", "projects", "skills", "languages")


def _text(v):
    return " ".join(re.sub(r"[\x00-\x08\x0b-\x1f\ufffe\uffff]", " ", str(v or "")).split())


def _blocks(cv):
    """Yields (section title, [(heading, detail, [bullets]), ...])."""
    for name in SECTIONS:
        items = []
        for r in cv[name]:
            if name in ("experience", "education"):
                a, b = ("title", "company") if name == "experience" else ("degree", "institution")
                head = ", ".join(filter(None, [_text(r[a]), _text(r[b])]))
                detail = " – ".join(filter(None, [_text(r["start_year"]), _text(r["end_year"])]))
                bullets = [_text(x) for x in str(r["description"]).splitlines() if x.strip()]
            elif name == "projects":
                head, detail = _text(r["name"]), _text(r["link"])
                bullets = [_text(x) for x in str(r["description"]).splitlines() if x.strip()]
            else:
                head = _text(r["skill" if name == "skills" else "language"])
                if _text(r.get("level")):
                    head += f" ({_text(r['level'])})"
                detail, bullets = "", []
            items.append((head, detail, bullets))
        if items:
            yield name.title(), items


def _contact(cv):
    return " | ".join(filter(None, [_text(cv["personal"]["email"]), _text(cv["personal"]["phone"])]))


def render_docx(cv):
    from docx import Document
    from docx.shared import Mm, Pt
    doc = Document()
    page = doc.sections[0]
    page.page_width, page.page_height = Mm(210), Mm(297)
    page.left_margin = page.right_margin = page.top_margin = page.bottom_margin = Mm(20)
    doc.styles["Normal"].font.name = "Calibri"
    doc.styles["Normal"].font.size = Pt(11)
    doc.add_heading(_text(cv["personal"]["name"]), 0)
    doc.add_paragraph(_contact(cv))
    doc.add_paragraph(_text(cv["personal"]["summary"]))
    for title, items in _blocks(cv):
        doc.add_heading(title, 1)
        for head, detail, bullets in items:
            if title in ("Skills", "Languages"):
                doc.add_paragraph(head, style="List Bullet")
                continue
            p = doc.add_paragraph()
            p.paragraph_format.keep_with_next = bool(detail or bullets)
            p.add_run(head).bold = True
            if detail:
                p.add_run(f"\n{detail}").italic = True
            for b in bullets:
                doc.add_paragraph(b, style="List Bullet")
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


_TEX = {"\\": r"\textbackslash{}", "{": r"\{", "}": r"\}", "$": r"\$", "&": r"\&", "#": r"\#",
        "_": r"\_", "%": r"\%", "~": r"\textasciitilde{}", "^": r"\textasciicircum{}",
        "[": "{[}", "]": "{]}"}


def _tex(v):
    return _text(v).translate(str.maketrans(_TEX))


def render_latex(cv):
    lines = [r"\documentclass[11pt,a4paper]{article}", r"\usepackage{iftex}",
             r"\ifPDFTeX\usepackage[T1]{fontenc}\usepackage{lmodern}\usepackage[utf8]{inputenc}\else\usepackage{fontspec}\fi",
             r"\usepackage[margin=20mm]{geometry}", r"\setlength{\parindent}{0pt}",
             r"\setlength{\parskip}{4pt}", r"\pagestyle{empty}", r"\begin{document}",
             r"{\LARGE\bfseries " + _tex(cv["personal"]["name"]) + r"}\par", _tex(_contact(cv)), "",
             _tex(cv["personal"]["summary"]), ""]

    def itemize(entries):
        if entries:
            lines.extend([r"\begin{itemize}", *[r"\item{} " + _tex(e) for e in entries], r"\end{itemize}"])

    for title, items in _blocks(cv):
        lines.append(rf"\section*{{{title}}}")
        if title in ("Skills", "Languages"):
            itemize([head for head, _, _ in items])
            continue
        for head, detail, bullets in items:
            lines.extend([r"\textbf{" + _tex(head) + r"}\par"])
            if detail:
                lines.append(r"\textit{" + _tex(detail) + r"}\par")
            itemize(bullets)
            lines.append("")
    lines.append(r"\end{document}")
    return "\n".join(lines) + "\n"
