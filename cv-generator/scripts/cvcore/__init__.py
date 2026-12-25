"""CV engine: parse an Excel workbook, apply a selection profile, render HTML or PDF."""
import base64, math
from pathlib import Path
import pandas as pd
from jinja2 import Environment, FileSystemLoader

SHEETS = {
    "personal": ["name", "email", "phone", "summary"],
    "education": ["degree", "institution", "start_year", "end_year", "description"],
    "experience": ["title", "company", "start_year", "end_year", "description"],
    "skills": ["skill", "level", "rating"],
    "projects": ["name", "description", "link"],
    "languages": ["language", "rating"],
}
TEMPLATE_DIR = Path(__file__).resolve().parent / "templates"  # installed package
if not TEMPLATE_DIR.is_dir():
    TEMPLATE_DIR = Path(__file__).resolve().parents[2] / "templates"  # source checkout
TEMPLATES = sorted(p.stem for p in TEMPLATE_DIR.glob("*.html"))
# WeasyPrint cannot split flex columns across pages, but it can split a table row.
# Used for preview too, so both lay out the columns the same way.
COLUMNS_CSS = """<style>
@page { size: A4; margin: 12mm 0 } @page :first { margin-top: 0 }
.container, .wrapper { display: table; table-layout: fixed; width: 100% }
.container > .left, .container > .right, .wrapper > .left, .wrapper > .right {
  display: table-cell; vertical-align: top; box-sizing: border-box; overflow-wrap: break-word }
</style></head>"""
LEVELS = {"beginner": 1, "intermediate": 3, "advanced": 4, "expert": 5}


class CVError(ValueError):
    pass


def _clean(v):
    if v is None or (not isinstance(v, str) and pd.isna(v)):
        return ""
    if isinstance(v, float) and math.isfinite(v) and v.is_integer():
        v = int(v)
    return str(v).strip()


def parse(source):
    """source: path or binary file object (.xls or .xlsx). Returns (data, warnings)."""
    try:
        book = pd.read_excel(source, sheet_name=None, dtype=object)
    except Exception as e:
        raise CVError(f"Could not read the Excel file: {e}")
    sheets = {k.strip().lower(): v for k, v in book.items()}
    if "personal" not in sheets or sheets["personal"].empty:
        raise CVError("The 'Personal' sheet is missing or empty.")
    data, warnings = {}, []
    for section, columns in SHEETS.items():
        if section not in sheets:
            data[section] = []
            warnings.append(f"Sheet '{section.title()}' not found.")
            continue
        frame = sheets[section].rename(columns=lambda c: str(c).strip().lower())
        for col in columns:
            if col not in frame:
                warnings.append(f"{section.title()}: column '{col}' not found.")
        rows, seen = [], set()
        for n, raw in enumerate(frame.to_dict("records"), start=2):
            row = {k: _clean(v) for k, v in raw.items()}
            if not any(row.values()):
                continue
            row = {**dict.fromkeys(columns, ""), **row}
            row["id"] = row.get("id") or f"row{n}"
            if row["id"] in seen:
                raise CVError(f"{section.title()} row {n}: duplicate id '{row['id']}'.")
            seen.add(row["id"])
            if "rating" in columns:
                try:
                    row["rating"] = int(float(row["rating"]))
                except (ValueError, OverflowError):
                    if row["rating"]:
                        warnings.append(f"{section.title()} row {n}: rating is not a number.")
                    row["rating"] = LEVELS.get(row.get("level", "").lower(), 0)
            rows.append(row)
        data[section] = rows
    if not data["personal"]:
        raise CVError("The 'Personal' sheet has no data.")
    return data, warnings


def apply(data, profile):
    """A section absent from 'include' keeps every entry; [] drops them all."""
    include = profile.get("include") or {}
    cv = {"personal": dict(data["personal"][0])}
    for section in list(SHEETS)[1:]:
        rows = data[section]
        if section in include:
            by_id = {r["id"]: r for r in rows}
            wanted = [str(i) for i in include[section]]
            missing = [i for i in wanted if i not in by_id]
            if missing:
                raise CVError(f"{section}: unknown id(s) {', '.join(missing)}.")
            rows = [by_id[i] for i in wanted]
        cv[section] = rows
    if profile.get("summary_override"):
        cv["personal"]["summary"] = str(profile["summary_override"])
    return cv


def photo_uri(content):
    for magic, kind in ((b"\x89PNG", "png"), (b"\xff\xd8\xff", "jpeg")):
        if content.startswith(magic):
            return f"data:image/{kind};base64," + base64.b64encode(content).decode()
    raise CVError("The photo must be a PNG or JPEG image.")


def render_html(cv, template="template_faang", photo=None, mode="preview"):
    if template not in TEMPLATES:
        raise CVError(f"Unknown template. Choose from: {', '.join(TEMPLATES)}.")
    # The workbook's photo cell is never used as a path.
    cv = {**cv, "personal": {**cv["personal"], "photo": photo_uri(photo) if photo else ""}}
    env = Environment(loader=FileSystemLoader(TEMPLATE_DIR), autoescape=True)
    html = env.get_template(f"{template}.html").render(cv=cv, mode=mode, preview=mode == "preview")
    if "split" in template or "designer" in template:
        html = html.replace("</head>", COLUMNS_CSS, 1)
    return html


def render_pdf(html):
    """Returns PDF bytes. Only data: URLs may be loaded."""
    import weasyprint
    try:
        from weasyprint.urls import URLFetcher
        fetcher = URLFetcher(allowed_protocols=("data",))
    except ImportError:
        def fetcher(url):
            if not url.startswith("data:"):
                raise ValueError("Blocked URL")
            return weasyprint.default_url_fetcher(url)
    return weasyprint.HTML(string=html, url_fetcher=fetcher).write_pdf()
