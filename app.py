from flask import Flask, render_template, request, send_file
import pandas as pd
import os

app = Flask(__name__)

#EXCEL_FILE = "cv_data.xlsx"
EXCEL_FILE = "cv_data.xls"
OUTPUT_FILE = "generated_cv.txt"

def load_data():
    data = {
        "personal": pd.read_excel(EXCEL_FILE, sheet_name="personal"),
        "education": pd.read_excel(EXCEL_FILE, sheet_name="education"),
        "experience": pd.read_excel(EXCEL_FILE, sheet_name="experience"),
        "skills": pd.read_excel(EXCEL_FILE, sheet_name="skills"),
        "projects": pd.read_excel(EXCEL_FILE, sheet_name="projects"),
    }
    return data


@app.route("/")
def index():
    data = load_data()
    return render_template("index.html", data=data)


@app.route("/generate", methods=["POST"])
def generate():
    data = load_data()

    selected_education = request.form.getlist("education")
    selected_experience = request.form.getlist("experience")
    selected_skills = request.form.getlist("skills")
    selected_projects = request.form.getlist("projects")

    personal = data["personal"].iloc[0]

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        f.write(f"{personal['name']}\n")
        f.write(f"{personal['email']} | {personal['phone']}\n\n")
        f.write(f"{personal['summary']}\n\n")

        f.write("EDUCATION\n")
        for i in selected_education:
            row = data["education"].iloc[int(i)]
            f.write(f"{row['degree']} - {row['institution']} ({row['start_year']}-{row['end_year']})\n")

        f.write("\nEXPERIENCE\n")
        for i in selected_experience:
            row = data["experience"].iloc[int(i)]
            f.write(f"{row['title']} - {row['company']} ({row['start_year']}-{row['end_year']})\n")

        f.write("\nSKILLS\n")
        for i in selected_skills:
            row = data["skills"].iloc[int(i)]
            f.write(f"{row['skill']} ({row['level']})\n")

        f.write("\nPROJECTS\n")
        for i in selected_projects:
            row = data["projects"].iloc[int(i)]
            f.write(f"{row['name']} - {row['link']}\n")

    return send_file(OUTPUT_FILE, as_attachment=True)


if __name__ == "__main__":
    app.run(debug=True)
