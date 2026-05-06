from flask import Flask, render_template, request, send_file, url_for
import pandas as pd
from weasyprint import HTML
import os

app = Flask(__name__)

EXCEL_FILE = "cv_data.xls"
OUTPUT_DIR = "generated"
os.makedirs(OUTPUT_DIR, exist_ok=True)

# to map skill levels. It is an input to df["rating"] = df["level"].map(LEVEL_MAP)
LEVEL_MAP = {
    "Beginner": 1,
    "Intermediate": 3,
    "Advanced": 4,
    "Expert": 5
}

def load_data():
    return {
        "personal": pd.read_excel(EXCEL_FILE, sheet_name="Personal"),
        "education": pd.read_excel(EXCEL_FILE, sheet_name="Education"),
        "experience": pd.read_excel(EXCEL_FILE, sheet_name="Experience"),
        "skills": pd.read_excel(EXCEL_FILE, sheet_name="Skills"),
        "projects": pd.read_excel(EXCEL_FILE, sheet_name="Projects"),
        "languages": pd.read_excel(EXCEL_FILE, sheet_name="Languages"),

    }


def collect_selected_data(form, data):
    personal = data["personal"].iloc[0].to_dict()
    # if personal.get("photo"):
    #     personal["photo"] = os.path.abspath(
    #         os.path.join("static", personal["photo"])
    #     )
    if personal.get("photo"):
        filename = personal["photo"]
        personal["photo_web"] = url_for('static', filename=filename)  # for preview
        personal["photo_pdf"] = os.path.abspath(os.path.join("static", filename))  # for PDF

    projects = [data["projects"].iloc[int(i)].to_dict() for i in form.getlist("projects")]

    return {
        "personal": personal, #data["personal"].iloc[0],
        "education": [data["education"].iloc[int(i)] for i in form.getlist("education")],
        "experience": [data["experience"].iloc[int(i)] for i in form.getlist("experience")],
        "skills": [data["skills"].iloc[int(i)] for i in form.getlist("skills")],
        "projects": projects, #[data["projects"].iloc[int(i)] for i in form.getlist("projects")],
        "languages": data["languages"].to_dict(orient="records"),  # all languages
    }


@app.route("/")
def index():
    data = load_data()
    return render_template("index.html", data=data)

# Test payload
# @app.route("/test")
# def test():
#     data = load_data()
#     selected = collect_selected_data(request.form, data)
#     return {"cv_keys": list(selected.keys())}

@app.route("/preview", methods=["POST"])
def preview():
    data = load_data()
    selected = collect_selected_data(request.form, data)
    template_name = request.form.get("template")

    return render_template(
        f"cv_templates/{template_name}.html",
        cv=selected,
        mode="preview",
        preview=True
    )


@app.route("/generate", methods=["POST"])
def generate():
    data = load_data()
    selected = collect_selected_data(request.form, data)
    template_name = request.form.get("template")

    html_out = render_template(
        f"cv_templates/{template_name}.html",
        cv=selected,
        mode="pdf",
        preview=False
    )

    output_path = os.path.join(OUTPUT_DIR, "cv.pdf")
    #HTML(string=html_out).write_pdf(output_path)
    HTML(
        string=html_out, 
        base_url=os.path.abspath(".")
        ).write_pdf(output_path)
    return send_file(output_path, as_attachment=True)


if __name__ == "__main__":
    app.run(debug=True)