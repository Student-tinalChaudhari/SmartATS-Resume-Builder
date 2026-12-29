
import os
import fitz
from io import BytesIO
from functools import wraps

from flask import Flask, render_template, request, session, send_file, redirect, url_for
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

from reportlab.pdfgen import canvas
from reportlab.lib.utils import simpleSplit

from database import (
    create_database, create_user, get_user_by_email,
    save_resume, get_resumes, delete_resume,
    get_resume_by_id, update_resume
)

app = Flask(__name__)
app.secret_key = "smartats_secret_key_2026"
app.config["UPLOAD_FOLDER"] = "uploads"

os.makedirs("uploads", exist_ok=True)
create_database()


def login_required(function):
    @wraps(function)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))
        return function(*args, **kwargs)
    return wrapper


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/signup", methods=["GET", "POST"])
def signup():
    if "user_id" in session:
        return redirect(url_for("dashboard"))

    error = ""

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not name or not email or not password:
            error = "Please fill in all fields."
        elif len(password) < 8:
            error = "Password must contain at least 8 characters."
        elif get_user_by_email(email):
            error = "This email is already registered."
        else:
            try:
                user_id = create_user(
                    name, email, generate_password_hash(password)
                )
                session.clear()
                session["user_id"] = user_id
                session["user_name"] = name
                return redirect(url_for("dashboard"))
            except Exception:
                error = "Signup failed. Please try again."

    return render_template("signup.html", error=error)


@app.route("/login", methods=["GET", "POST"])
def login():
    if "user_id" in session:
        return redirect(url_for("dashboard"))

    error = ""

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = get_user_by_email(email)

        if user and check_password_hash(user["password"], password):
            session.clear()
            session["user_id"] = user["id"]
            session["user_name"] = user["name"]
            return redirect(url_for("dashboard"))

        error = "Invalid email or password."

    return render_template("login.html", error=error)


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))


@app.route("/dashboard")
@login_required
def dashboard():
    resumes = get_resumes(session["user_id"])
    report = session.get("analysis_report", {})
    latest_score = report.get("score") if report else None

    return render_template(
        "dashboard.html",
        user_name=session.get("user_name"),
        total_resumes=len(resumes),
        latest_score=latest_score
    )


@app.route("/resume-builder")
@login_required
def resume_builder():
    return render_template("resume-builder.html")


@app.route("/generate-resume", methods=["POST"])
@login_required
def generate_resume():
    save_resume(request.form, session["user_id"])
    return render_template("result.html", data=request.form)


@app.route("/my-resumes")
@login_required
def my_resumes():
    resumes = get_resumes(session["user_id"])
    return render_template("my-resumes.html", resumes=resumes)


@app.route("/delete-resume/<int:resume_id>", methods=["POST"])
@login_required
def remove_resume(resume_id):
    delete_resume(resume_id, session["user_id"])
    return redirect(url_for("my_resumes"))


@app.route("/edit-resume/<int:resume_id>", methods=["GET", "POST"])
@login_required
def edit_resume(resume_id):
    user_id = session["user_id"]
    resume = get_resume_by_id(resume_id, user_id)

    if resume is None:
        return "Resume not found.", 404

    if request.method == "POST":
        update_resume(resume_id, request.form, user_id)
        return redirect(url_for("my_resumes"))

    return render_template("edit-resume.html", resume=resume)


@app.route("/download-resume/<int:resume_id>")
@login_required
def download_resume(resume_id):
    resume = get_resume_by_id(resume_id, session["user_id"])

    if resume is None:
        return "Resume not found.", 404

    buffer = BytesIO()
    pdf = canvas.Canvas(buffer)
    width, height = 595, 842
    y = height - 50

    def add_heading(text):
        nonlocal y
        pdf.setFont("Helvetica-Bold", 13)
        pdf.drawString(45, y, text)
        y -= 22

    def add_text(text):
        nonlocal y
        pdf.setFont("Helvetica", 10)
        lines = simpleSplit(str(text or ""), "Helvetica", 10, width - 90)

        for line in lines:
            if y < 55:
                pdf.showPage()
                y = height - 50
                pdf.setFont("Helvetica", 10)
            pdf.drawString(45, y, line)
            y -= 15

    pdf.setTitle(f"{resume['name']} Resume")
    pdf.setFont("Helvetica-Bold", 20)
    pdf.drawString(45, y, resume["name"] or "Resume")
    y -= 28

    for field in ["email", "phone", "linkedin", "location"]:
        add_text(resume[field])

    y -= 10

    sections = [
        ("CAREER OBJECTIVE", resume["objective"]),
        ("EDUCATION", f"{resume['degree']} | {resume['college']} | {resume['year']}"),
        ("SKILLS", resume["skills"]),
        ("PROJECT", f"{resume['project_name']} - {resume['project_description']}"),
        ("EXPERIENCE", f"{resume['role']} - {resume['company']}")
    ]

    for heading, content in sections:
        if content:
            add_heading(heading)
            add_text(content)
            y -= 10

    pdf.save()
    buffer.seek(0)

    filename = secure_filename(
        (resume["name"] or "resume").replace(" ", "_") + "_Resume.pdf"
    )

    return send_file(
        buffer,
        as_attachment=True,
        download_name=filename,
        mimetype="application/pdf"
    )


@app.route("/analyzer")
@login_required
def analyzer():
    return render_template("analyzer.html")


@app.route("/analyze", methods=["POST"])
@login_required
def analyze():
    uploaded_file = request.files.get("resume")
    job_description = request.form.get("job_description", "").lower()

    if not uploaded_file or not uploaded_file.filename:
        return "Please upload your resume PDF.", 400

    if not uploaded_file.filename.lower().endswith(".pdf"):
        return "Please upload a PDF file.", 400

    try:
        document = fitz.open(
            stream=uploaded_file.read(),
            filetype="pdf"
        )
        resume_text = " ".join(
            page.get_text() for page in document
        ).lower()
        document.close()
    except Exception:
        return "Could not read this PDF. Please upload a valid PDF.", 400

    skills = [
        "python", "java", "html", "css", "javascript",
        "mysql", "flask", "django", "react", "c++",
        "machine learning", "data science", "excel",
        "power bi", "communication", "git"
    ]

    required_skills = [
        skill for skill in skills if skill in job_description
    ]
    matched_skills = [
        skill for skill in required_skills if skill in resume_text
    ]
    missing_skills = [
        skill for skill in required_skills if skill not in resume_text
    ]

    score = (
        int(len(matched_skills) / len(required_skills) * 100)
        if required_skills else 0
    )

    strengths = []
    weak_points = []
    suggestions = []

    if matched_skills:
        strengths.append("Your resume contains relevant job skills.")

    if len(resume_text) >= 500:
        strengths.append("Your resume contains a good amount of information.")
    else:
        weak_points.append("Your resume content may be too short.")

    if "project" in resume_text:
        strengths.append("Project information is included.")
    else:
        weak_points.append("Project details are missing.")

    if missing_skills:
        weak_points.append("Some job-related skills are missing.")
        suggestions.append(
            "If you genuinely have these skills, add them: "
            + ", ".join(missing_skills)
        )

    if not required_skills:
        suggestions.append(
            "Add a job description containing relevant skills for comparison."
        )

    suggestions.append("Use clear headings and simple formatting.")
    suggestions.append("Add measurable achievements and project details.")

    if not strengths:
        strengths.append("Keep improving your resume with relevant skills.")

    if not weak_points:
        weak_points.append("Continue tailoring your resume to each job.")

    report = {
        "score": score,
        "matched_skills": matched_skills,
        "missing_skills": missing_skills,
        "strengths": strengths,
        "weak_points": weak_points,
        "suggestions": suggestions
    }

    session["analysis_report"] = report
    return render_template("analysis-result.html", **report)


@app.route("/download-report")
@login_required
def download_report():
    report = session.get("analysis_report")

    if not report:
        return redirect(url_for("analyzer"))

    buffer = BytesIO()
    pdf = canvas.Canvas(buffer)
    y = 800

    pdf.setFont("Helvetica-Bold", 18)
    pdf.drawString(45, y, "SmartATS - Resume Analysis Report")
    y -= 40

    pdf.setFont("Helvetica-Bold", 14)
    pdf.drawString(45, y, f"ATS Match Score: {report['score']}%")
    y -= 35

    sections = [
        ("Matched Skills", report["matched_skills"]),
        ("Missing Skills", report["missing_skills"]),
        ("Strengths", report["strengths"]),
        ("Weak Points", report["weak_points"]),
        ("Improvement Tips", report["suggestions"])
    ]

    for heading, items in sections:
        pdf.setFont("Helvetica-Bold", 12)
        pdf.drawString(45, y, heading)
        y -= 20
        pdf.setFont("Helvetica", 10)

        for item in items or ["None"]:
            lines = simpleSplit("- " + str(item), "Helvetica", 10, 500)
            for line in lines:
                if y < 55:
                    pdf.showPage()
                    y = 800
                    pdf.setFont("Helvetica", 10)
                pdf.drawString(50, y, line)
                y -= 15
        y -= 15

    pdf.save()
    buffer.seek(0)

    return send_file(
        buffer,
        as_attachment=True,
        download_name="SmartATS_Analysis_Report.pdf",
        mimetype="application/pdf"
    )


if __name__ == "__main__":
    app.run(debug=True)
