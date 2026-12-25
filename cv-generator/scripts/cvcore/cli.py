import argparse, json, sys
from pathlib import Path
from . import CVError, SHEETS, TEMPLATES, parse, apply, render_html, render_pdf
from .export import render_docx, render_latex


def write_blank(path):
    import openpyxl
    if Path(path).exists():
        raise CVError(f"{path} already exists.")
    book = openpyxl.Workbook()
    book.remove(book.active)
    for name, columns in SHEETS.items():
        book.create_sheet(name.title()).append(["id", *columns, *([] if name == "personal" else ["tags"])])
    book.save(path)


def main():
    ap = argparse.ArgumentParser(prog="cvgen")
    ap.add_argument("command", choices=["inspect", "render", "blank"])
    ap.add_argument("workbook", help="input file; for blank, the file to create")
    ap.add_argument("--profile", help="selection profile (JSON)")
    ap.add_argument("--template", choices=TEMPLATES)
    ap.add_argument("--photo")
    ap.add_argument("--out", default="cv.pdf", help=".pdf, .html, .docx or .tex")
    a = ap.parse_args()
    try:
        if a.command == "blank":
            write_blank(a.workbook)
            print(f"Wrote {a.workbook}")
            sys.exit()
        data, warnings = parse(a.workbook)
        if a.command == "inspect":
            print(json.dumps({"data": data, "warnings": warnings, "templates": TEMPLATES}, indent=2, ensure_ascii=False))
            sys.exit()
        profile = json.loads(Path(a.profile).read_text("utf-8")) if a.profile else {}
        ext = Path(a.out).suffix.lower()
        if ext in (".docx", ".tex"):
            cv = apply(data, profile)
            Path(a.out).write_bytes(render_docx(cv) if ext == ".docx" else render_latex(cv).encode("utf-8"))
            print(f"Wrote {a.out}")
            sys.exit()
        photo = Path(a.photo).read_bytes() if a.photo else None
        out = Path(a.out)
        pdf = out.suffix.lower() == ".pdf"
        html = render_html(apply(data, profile), a.template or profile.get("template", "template_faang"),
                           photo, "pdf" if pdf else "preview")
        out.with_suffix(".html").write_text(html, "utf-8")
        if pdf:
            try:
                out.write_bytes(render_pdf(html))
            except (ImportError, OSError) as e:
                sys.exit(f"PDF step unavailable ({e}). Open {out.with_suffix('.html')} and print to PDF.")
        print(f"Wrote {out}")
    except (CVError, OSError, json.JSONDecodeError) as e:
        sys.exit(f"Error: {e}")
