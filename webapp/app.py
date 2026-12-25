"""Stateless web front end: the browser re-sends the workbook, the server stores nothing."""
import io, json, os, sys
from pathlib import Path
from flask import Flask, Response, jsonify, request, send_from_directory

HERE = Path(__file__).parent
sys.path[:0] = [str(HERE), str(HERE.parent / "cv-generator" / "scripts")]
import auth
from cvcore import CVError, TEMPLATES, parse, apply, render_html, render_pdf
from cvcore.export import render_docx, render_latex

app = Flask(__name__)
# Lambda requests are limited to 6 MB including encoding, so the deployment lowers this.
app.config["MAX_CONTENT_LENGTH"] = int(os.environ.get("MAX_UPLOAD_MB", "5")) * 1024 * 1024


app.register_blueprint(auth.bp)


@app.get("/healthz")
def healthz():
    return "ok"


def workbook():
    f = request.files.get("workbook")
    if not f:
        raise CVError("Choose an Excel file first.")
    return parse(io.BytesIO(f.read()))


@app.errorhandler(CVError)
def bad_input(e):
    return jsonify(error=str(e)), 400


@app.get("/")
def index():
    return send_from_directory(HERE, "index.html")


@app.post("/api/workbook")
def entries():
    data, warnings = workbook()
    return jsonify(data=data, warnings=warnings, templates=TEMPLATES)


@app.post("/api/render/<kind>")
def render(kind):
    data, _ = workbook()
    try:
        profile = json.loads(request.form.get("profile") or "{}")
    except json.JSONDecodeError:
        raise CVError("The selection is not valid JSON.")
    if kind in ("docx", "tex"):
        cv = apply(data, profile)
        body, mime = ((render_docx(cv), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
                      if kind == "docx" else (render_latex(cv), "application/x-tex"))
        return Response(body, mimetype=mime, headers={"Content-Disposition": f"attachment; filename=cv.{kind}"})
    if kind not in ("html", "pdf"):
        raise CVError("Unknown format.")
    photo = request.files.get("photo")
    pdf = kind == "pdf"
    html = render_html(apply(data, profile), profile.get("template", "template_faang"),
                       photo.read() if photo else None, "pdf" if pdf else "preview")
    if not pdf:
        return Response(html, mimetype="text/html", headers={"Content-Security-Policy": "sandbox"})
    return Response(render_pdf(html), mimetype="application/pdf",
                    headers={"Content-Disposition": "attachment; filename=cv.pdf"})
