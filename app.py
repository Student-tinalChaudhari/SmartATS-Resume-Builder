
import os
import re
from io import BytesIO
from functools import wraps
from datetime import datetime

import fitz

from flask import (
    Flask,
    render_template,
    request,
    session,
    send_file,
    redirect,
    url_for,
    flash
)

from werkzeug.security import (
    generate_password_hash,
    check_password_hash
)

from werkzeug.utils import secure_filename

from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import simpleSplit
from reportlab.lib import colors

from database import (
    create_database,
    create_user,
    get_user_by_email,
    get_user_usage,
    save_resume,
    get_resumes,
    get_resume_by_id,
    update_resume,
    delete_resume as delete_resume_record,
    record_analysis,
    upgrade_user_plan,
    get_subscription,
    record_payment,
    get_payment_history
)


# --------------------------------------------------
# APPLICATION CONFIGURATION
# --------------------------------------------------

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

app = Flask(
    __name__,
    template_folder=os.path.join(BASE_DIR, "templates"),
    static_folder=os.path.join(BASE_DIR, "static")
)

app.secret_key = os.environ.get(
    "SECRET_KEY",
    "smartats-development-secret-change-this"
)

app.config["UPLOAD_FOLDER"] = os.path.join(BASE_DIR, "uploads")
app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024

os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

ALLOWED_EXTENSIONS = {"pdf"}


# --------------------------------------------------
# DATABASE INITIALIZATION
# --------------------------------------------------

create_database()


# --------------------------------------------------
# CAREER HUB BLUEPRINT
# --------------------------------------------------

try:
    from career_features import career_bp
    app.register_blueprint(career_bp)
    print("Career Hub registered successfully.")

except ImportError as error:
    print("Career Hub could not be loaded:", error)


# --------------------------------------------------
# COMMON HELPERS
# --------------------------------------------------

def login_required(function):

    @wraps(function)
    def wrapper(*args, **kwargs):

        if "user_id" not in session:
            flash("Please login first.", "warning")
            return redirect(url_for("login"))

        return function(*args, **kwargs)

    return wrapper


def get_current_user_id():
    return session.get("user_id")


def safe_text(value):
    if value is None:
        return ""
    return str(value).strip()


def row_value(row, key, default=None):
    if row is None:
        return default

    try:
        value = row[key]
        return default if value is None else value
    except (KeyError, IndexError, TypeError):
        return default


def allowed_file(filename):
    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS
    )


def extract_pdf_text(file_storage):

    file_bytes = file_storage.read()

    if not file_bytes:
        return ""

    document = fitz.open(
        stream=file_bytes,
        filetype="pdf"
    )

    pages = []

    try:
        for page in document:
            pages.append(page.get_text("text"))
    finally:
        document.close()

    return "\n".join(pages).strip()


def get_user_plan():
    usage = get_user_usage(get_current_user_id())
    return row_value(usage, "plan_name", "Free")


def check_analysis_limit():

    usage = get_user_usage(get_current_user_id())

    plan = row_value(usage, "plan_name", "Free")
    count = int(row_value(usage, "analysis_count", 0) or 0)

    limits = {
        "Free": 2,
        "Basic": 10,
        "Advanced": 50
    }

    limit = limits.get(plan, 2)

    return count < limit


# --------------------------------------------------
# PDF GENERATOR
# --------------------------------------------------

def generate_resume_pdf(data):

    buffer = BytesIO()

    pdf = canvas.Canvas(
        buffer,
        pagesize=A4
    )

    width, height = A4

    margin = 45
    y = height - 50

    pdf.setTitle(
        safe_text(data.get("name")) + " - Resume"
    )

    def new_page_if_needed(required=55):

        nonlocal y

        if y < margin + required:
            pdf.showPage()
            y = height - 50

    def draw_heading(text):

        nonlocal y

        new_page_if_needed(40)

        pdf.setFillColor(colors.HexColor("#263A70"))
        pdf.setFont("Helvetica-Bold", 12)

        pdf.drawString(
            margin,
            y,
            text.upper()
        )

        y -= 20

        pdf.setStrokeColor(
            colors.HexColor("#CBD5E1")
        )

        pdf.line(
            margin,
            y,
            width - margin,
            y
        )

        y -= 16

    def draw_paragraph(text):

        nonlocal y

        text = safe_text(text)

        if not text:
            return

        lines = simpleSplit(
            text,
            "Helvetica",
            9,
            width - 2 * margin
        )

        pdf.setFont("Helvetica", 9)
        pdf.setFillColor(colors.HexColor("#333333"))

        for line in lines:

            new_page_if_needed(20)

            pdf.drawString(
                margin,
                y,
                line
            )

            y -= 14

        y -= 5

    # Name

    name = safe_text(data.get("name")) or "Your Name"

    pdf.setFont("Helvetica-Bold", 22)
    pdf.setFillColor(colors.HexColor("#1E3A8A"))

    pdf.drawString(
        margin,
        y,
        name
    )

    y -= 25

    # Contact

    contact = [
        data.get("email"),
        data.get("phone"),
        data.get("location")
    ]

    contact_text = " | ".join(
        safe_text(item)
        for item in contact
        if safe_text(item)
    )

    pdf.setFont("Helvetica", 9)
    pdf.setFillColor(colors.black)

    pdf.drawString(
        margin,
        y,
        contact_text[:120]
    )

    y -= 22

    if data.get("linkedin"):
        draw_paragraph("LinkedIn: " + safe_text(data.get("linkedin")))

    if data.get("github"):
        draw_paragraph("GitHub: " + safe_text(data.get("github")))

    sections = [
        ("Career Objective", "objective"),
        ("Education", "degree"),
        ("College", "college"),
        ("Passing Year", "year"),
        ("Technical Skills", "skills"),
        ("Work Experience", "experience"),
        ("Projects", "project_name"),
        ("Project Description", "project_description"),
        ("Company", "company"),
        ("Job Role", "role"),
        ("Achievements", "achievements"),
        ("Certifications", "certifications"),
        ("Languages", "languages")
    ]

    for heading, key in sections:

        value = safe_text(data.get(key))

        if value:

            draw_heading(heading)
            draw_paragraph(value)

    pdf.save()

    buffer.seek(0)

    return buffer


# --------------------------------------------------
# ATS ANALYSIS ENGINE
# --------------------------------------------------

COMMON_SKILLS = [
    "python",
    "java",
    "javascript",
    "html",
    "css",
    "sql",
    "mysql",
    "flask",
    "django",
    "react",
    "node.js",
    "machine learning",
    "deep learning",
    "artificial intelligence",
    "data analysis",
    "power bi",
    "excel",
    "communication",
    "problem solving",
    "teamwork",
    "git",
    "github",
    "cloud computing",
    "cyber security",
    "data structures",
    "oop"
]


def extract_keywords(text):

    text = safe_text(text).lower()

    words = re.findall(
        r"[a-zA-Z][a-zA-Z0-9+#.]*",
        text
    )

    stop_words = {
        "the", "and", "for", "with", "you",
        "your", "are", "our", "this", "that",
        "from", "will", "have", "has", "who",
        "their", "they", "them", "into", "about"
    }

    return list(dict.fromkeys(
        word for word in words
        if len(word) > 2 and word not in stop_words
    ))


def analyze_resume(resume_text, job_description):

    resume_lower = resume_text.lower()
    job_lower = job_description.lower()

    job_keywords = extract_keywords(job_description)

    matched_keywords = [
        word for word in job_keywords
        if word in resume_lower
    ]

    missing_keywords = [
        word for word in job_keywords
        if word not in resume_lower
    ]

    if job_keywords:
        keyword_score = (
            len(matched_keywords) / len(job_keywords)
        ) * 40
    else:
        keyword_score = 0

    sections = {
        "Contact Information": bool(
            re.search(r"\b[\w.+-]+@[\w.-]+\.\w+\b", resume_lower)
        ),
        "Education": "education" in resume_lower
                    or "degree" in resume_lower
                    or "college" in resume_lower,
        "Skills": "skills" in resume_lower
                  or "technical skills" in resume_lower,
        "Experience": "experience" in resume_lower
                      or "internship" in resume_lower,
        "Projects": "project" in resume_lower,
        "Certifications": "certification" in resume_lower
    }

    section_score = (
        sum(sections.values()) / len(sections)
    ) * 30

    skill_matches = [
        skill for skill in COMMON_SKILLS
        if skill in resume_lower
    ]

    skill_score = min(
        len(skill_matches) * 1.5,
        20
    )

    formatting_score = 10

    if len(resume_text.strip()) < 300:
        formatting_score -= 5

    if len(resume_text.strip()) < 100:
        formatting_score = 0

    total_score = round(
        keyword_score
        + section_score
        + skill_score
        + formatting_score
    )

    total_score = max(0, min(100, total_score))

    suggestions = []

    if missing_keywords:
        suggestions.append(
            "Add relevant missing job-description keywords where they genuinely match your experience."
        )

    if not sections["Education"]:
        suggestions.append(
            "Add a clear Education section."
        )

    if not sections["Skills"]:
        suggestions.append(
            "Add a Technical Skills section."
        )

    if not sections["Experience"]:
        suggestions.append(
            "Add internship, work experience or relevant practical experience."
        )

    if not sections["Projects"]:
        suggestions.append(
            "Include relevant academic or personal projects."
        )

    if not sections["Certifications"]:
        suggestions.append(
            "Include relevant certifications if available."
        )

    if total_score >= 80:
        rating = "Excellent"
    elif total_score >= 60:
        rating = "Good"
    elif total_score >= 40:
        rating = "Average"
    else:
        rating = "Needs Improvement"

    return {
        "score": total_score,
        "rating": rating,
        "matched_keywords": matched_keywords,
        "missing_keywords": missing_keywords,
        "skill_matches": skill_matches,
        "sections": sections,
        "suggestions": suggestions
    }


# --------------------------------------------------
# ATS REPORT PDF
# --------------------------------------------------

def generate_analysis_pdf(result):

    buffer = BytesIO()

    pdf = canvas.Canvas(
        buffer,
        pagesize=A4
    )

    width, height = A4

    y = height - 55

    pdf.setTitle("SmartATS Analysis Report")

    pdf.setFont("Helvetica-Bold", 20)
    pdf.setFillColor(colors.HexColor("#1E3A8A"))

    pdf.drawString(
        45,
        y,
        "SmartATS - Resume Analysis"
    )

    y -= 45

    pdf.setFont("Helvetica-Bold", 16)
    pdf.setFillColor(colors.black)

    pdf.drawString(
        45,
        y,
        "ATS Score: " + str(result["score"]) + "/100"
    )

    y -= 25

    pdf.setFont("Helvetica", 11)

    pdf.drawString(
        45,
        y,
        "Rating: " + result["rating"]
    )

    y -= 40

    def section(title, values):

        nonlocal y

        pdf.setFont("Helvetica-Bold", 12)
        pdf.setFillColor(colors.HexColor("#263A70"))

        pdf.drawString(
            45,
            y,
            title
        )

        y -= 20

        pdf.setFont("Helvetica", 9)
        pdf.setFillColor(colors.black)

        if not values:
            values = ["None"]

        for item in values:

            if y < 60:
                pdf.showPage()
                y = height - 55

            lines = simpleSplit(
                str(item),
                "Helvetica",
                9,
                width - 90
            )

            for line in lines:

                pdf.drawString(
                    50,
                    y,
                    "- " + line
                )

                y -= 14

        y -= 15

    section(
        "Matched Keywords",
        result["matched_keywords"]
    )

    section(
        "Missing Keywords",
        result["missing_keywords"]
    )

    section(
        "Detected Skills",
        result["skill_matches"]
    )

    section(
        "Suggestions",
        result["suggestions"]
    )

    pdf.save()

    buffer.seek(0)

    return buffer


# --------------------------------------------------
# HOME
# --------------------------------------------------

@app.route("/")
def index():

    if "user_id" in session:
        return redirect(url_for("dashboard"))

    return render_template("index.html")


# --------------------------------------------------
# SIGNUP
# --------------------------------------------------

@app.route("/signup", methods=["GET", "POST"])
def signup():

    if request.method == "POST":

        name = safe_text(request.form.get("name"))
        email = safe_text(request.form.get("email")).lower()
        password = request.form.get("password", "")

        if not name or not email or not password:

            flash("Please fill all required fields.", "danger")
            return redirect(url_for("signup"))

        if len(password) < 6:

            flash("Password must contain at least 6 characters.", "warning")
            return redirect(url_for("signup"))

        hashed_password = generate_password_hash(password)

        user_id = create_user(
            name,
            email,
            hashed_password
        )

        if user_id is None:

            flash("Email already registered.", "danger")
            return redirect(url_for("signup"))

        flash("Account created successfully. Please login.", "success")

        return redirect(url_for("login"))

    return render_template("signup.html")


# --------------------------------------------------
# LOGIN
# --------------------------------------------------

@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        email = safe_text(request.form.get("email")).lower()
        password = request.form.get("password", "")

        user = get_user_by_email(email)

        if user and check_password_hash(
            user["password"],
            password
        ):

            session.clear()

            session["user_id"] = user["id"]
            session["user_name"] = user["name"]
            session["user_email"] = user["email"]

            flash("Welcome to SmartATS!", "success")

            return redirect(url_for("dashboard"))

        flash("Invalid email or password.", "danger")

    return render_template("login.html")


# --------------------------------------------------
# LOGOUT
# --------------------------------------------------

@app.route("/logout")
def logout():

    session.clear()

    flash("You have been logged out.", "info")

    return redirect(url_for("login"))


# --------------------------------------------------
# DASHBOARD
# --------------------------------------------------

@app.route("/dashboard")
@login_required
def dashboard():

    user_id = get_current_user_id()

    usage = get_user_usage(user_id)

    resumes = get_resumes(user_id) or []

    plan_name = row_value(
        usage,
        "plan_name",
        "Free"
    )

    resume_count = int(
        row_value(usage, "resume_count", 0) or 0
    )

    analysis_count = int(
        row_value(usage, "analysis_count", 0) or 0
    )

    resume_limits = {
        "Free": 1,
        "Basic": 5,
        "Advanced": 20
    }

    analysis_limits = {
        "Free": 2,
        "Basic": 10,
        "Advanced": 50
    }

    subscription = get_subscription(user_id)

    return render_template(
        "dashboard.html",
        user_name=session.get("user_name", "User"),
        user_email=session.get("user_email", ""),
        plan_name=plan_name,
        resume_count=resume_count,
        analysis_count=analysis_count,
        resume_limit=resume_limits.get(plan_name, 1),
        analysis_limit=analysis_limits.get(plan_name, 2),
        total_resumes=len(resumes),
        resumes=resumes,
        subscription=subscription
    )


# --------------------------------------------------
# RESUME BUILDER
# --------------------------------------------------

@app.route("/resume-builder")
@login_required
def resume_builder():

    return render_template(
        "resume-builder.html"
    )


# --------------------------------------------------
# GENERATE AND SAVE RESUME
# --------------------------------------------------

@app.route("/generate-resume", methods=["POST"])
@login_required
def generate_resume():

    data = {
        field: safe_text(request.form.get(field))
        for field in [
            "name",
            "email",
            "phone",
            "linkedin",
            "location",
            "objective",
            "degree",
            "college",
            "year",
            "skills",
            "project_name",
            "project_description",
            "company",
            "role",
            "template",
            "github",
            "experience",
            "achievements",
            "certifications",
            "languages"
        ]
    }

    if not data["name"]:

        flash("Please enter your full name.", "danger")
        return redirect(url_for("resume_builder"))

    if not data["email"]:

        flash("Please enter your email address.", "danger")
        return redirect(url_for("resume_builder"))

    try:

        saved = save_resume(
            data,
            get_current_user_id()
        )

        if not saved:

            flash(
                "Resume limit reached. Upgrade your plan to create more resumes.",
                "warning"
            )

            return redirect(url_for("subscription"))

        pdf_buffer = generate_resume_pdf(data)

        return send_file(
            pdf_buffer,
            mimetype="application/pdf",
            as_attachment=True,
            download_name="SmartATS_Resume.pdf"
        )

    except Exception as error:

        print("Generate Resume Error:", error)

        flash(
            "Unable to generate resume. Please try again.",
            "danger"
        )

        return redirect(url_for("resume_builder"))


# --------------------------------------------------
# MY RESUMES
# --------------------------------------------------

@app.route("/my-resumes")
@login_required
def my_resumes():

    resumes = get_resumes(
        get_current_user_id()
    ) or []

    return render_template(
        "my-resumes.html",
        resumes=resumes
    )


# --------------------------------------------------
# EDIT RESUME
# --------------------------------------------------

@app.route(
    "/edit-resume/<int:resume_id>",
    methods=["GET", "POST"]
)
@login_required
def edit_resume(resume_id):

    user_id = get_current_user_id()

    resume = get_resume_by_id(
        resume_id,
        user_id
    )

    if not resume:

        flash("Resume not found.", "danger")
        return redirect(url_for("my_resumes"))

    if request.method == "POST":

        data = {
            field: safe_text(request.form.get(field))
            for field in [
                "name",
                "email",
                "phone",
                "linkedin",
                "location",
                "objective",
                "degree",
                "college",
                "year",
                "skills",
                "project_name",
                "project_description",
                "company",
                "role",
                "template",
                "github",
                "experience",
                "achievements",
                "certifications",
                "languages"
            ]
        }

        try:

            updated = update_resume(
                resume_id,
                user_id,
                data
            )

            if updated:

                flash("Resume updated successfully.", "success")

            else:

                flash("Unable to update resume.", "danger")

            return redirect(url_for("my_resumes"))

        except Exception as error:

            print("Update Resume Error:", error)

            flash("Something went wrong while updating.", "danger")

    return render_template(
        "edit-resume.html",
        resume=resume
    )


# --------------------------------------------------
# DELETE RESUME
# --------------------------------------------------

@app.route(
    "/delete-resume/<int:resume_id>",
    methods=["POST"]
)
@login_required
def delete_resume(resume_id):

    try:

        deleted = delete_resume_record(
            resume_id,
            get_current_user_id()
        )

        if deleted:

            flash("Resume deleted successfully.", "success")

        else:

            flash("Resume not found.", "warning")

    except Exception as error:

        print("Delete Resume Error:", error)

        flash("Unable to delete resume.", "danger")

    return redirect(url_for("my_resumes"))


# --------------------------------------------------
# DOWNLOAD SAVED RESUME
# --------------------------------------------------

@app.route("/download-resume/<int:resume_id>")
@login_required
def download_resume(resume_id):

    resume = get_resume_by_id(
        resume_id,
        get_current_user_id()
    )

    if not resume:

        flash("Resume not found.", "danger")
        return redirect(url_for("my_resumes"))

    pdf_buffer = generate_resume_pdf(dict(resume))

    filename = secure_filename(
        safe_text(resume["name"]) or "Resume"
    )

    return send_file(
        pdf_buffer,
        mimetype="application/pdf",
        as_attachment=True,
        download_name=filename + "_Resume.pdf"
    )


# --------------------------------------------------
# ATS ANALYZER PAGE
# --------------------------------------------------

@app.route("/analyzer")
@login_required
def analyzer():

    return render_template("analyzer.html")


# --------------------------------------------------
# ANALYZE RESUME
# --------------------------------------------------

@app.route("/analyze", methods=["POST"])
@login_required
def analyze():

    if not check_analysis_limit():

        flash(
            "Your ATS analysis limit is reached. Please upgrade your plan.",
            "warning"
        )

        return redirect(url_for("subscription"))

    uploaded_file = request.files.get("resume")

    job_description = safe_text(
        request.form.get("job_description")
    )

    if not uploaded_file or not uploaded_file.filename:

        flash("Please upload your resume PDF.", "danger")
        return redirect(url_for("analyzer"))

    if not allowed_file(uploaded_file.filename):

        flash("Only PDF files are supported.", "danger")
        return redirect(url_for("analyzer"))

    if not job_description:

        flash("Please enter a job description.", "danger")
        return redirect(url_for("analyzer"))

    try:

        resume_text = extract_pdf_text(uploaded_file)

        if not resume_text:

            flash(
                "No readable text found in PDF. Please upload a text-based PDF.",
                "warning"
            )

            return redirect(url_for("analyzer"))

        result = analyze_resume(
            resume_text,
            job_description
        )

        record_analysis(
            get_current_user_id()
        )

        session["last_analysis"] = result

        return render_template(
            "analyzer.html",
            result=result,
            analysis=result
        )

    except Exception as error:

        print("ATS Analysis Error:", error)

        flash(
            "Unable to analyze resume. Please try another PDF.",
            "danger"
        )

        return redirect(url_for("analyzer"))


# --------------------------------------------------
# RESUME AUTO OPTIMIZER
# --------------------------------------------------

@app.route("/optimize-resume", methods=["GET", "POST"])
@login_required
def optimize_resume():

    if request.method == "GET":

        return render_template(
            "resume-optimizer.html"
        )

    uploaded_file = request.files.get("resume")

    job_description = safe_text(
        request.form.get("job_description")
    )

    if not uploaded_file or not uploaded_file.filename:

        flash("Please upload a resume PDF.", "danger")
        return redirect(url_for("optimize_resume"))

    if not allowed_file(uploaded_file.filename):

        flash("Please upload a PDF file.", "danger")
        return redirect(url_for("optimize_resume"))

    try:

        resume_text = extract_pdf_text(uploaded_file)

        if not resume_text:

            flash("Could not read resume content.", "warning")
            return redirect(url_for("optimize_resume"))

        analysis = analyze_resume(
            resume_text,
            job_description
        ) if job_description else None

        optimized_text = resume_text

        if analysis and analysis["missing_keywords"]:

            optimized_text += (
                "\n\nRelevant Job Description Keywords to Review:\n"
                + ", ".join(analysis["missing_keywords"])
            )

        session["optimized_resume_text"] = optimized_text

        return render_template(
            "resume-optimizer.html",
            optimized_text=optimized_text,
            analysis=analysis
        )

    except Exception as error:

        print("Resume Optimizer Error:", error)

        flash("Resume optimization failed.", "danger")

        return redirect(url_for("optimize_resume"))


# --------------------------------------------------
# DOWNLOAD OPTIMIZED REPORT
# --------------------------------------------------

@app.route("/download-optimized-report")
@login_required
def download_optimized_report():

    optimized_text = session.get(
        "optimized_resume_text"
    )

    if not optimized_text:

        flash("Please optimize a resume first.", "warning")
        return redirect(url_for("optimize_resume"))

    buffer = BytesIO()

    pdf = canvas.Canvas(
        buffer,
        pagesize=A4
    )

    width, height = A4

    y = height - 50

    pdf.setFont("Helvetica-Bold", 18)

    pdf.drawString(
        45,
        y,
        "SmartATS - Optimized Resume"
    )

    y -= 35

    pdf.setFont("Helvetica", 9)

    for paragraph in optimized_text.splitlines():

        lines = simpleSplit(
            paragraph,
            "Helvetica",
            9,
            width - 90
        )

        for line in lines:

            if y < 50:

                pdf.showPage()
                y = height - 50
                pdf.setFont("Helvetica", 9)

            pdf.drawString(
                45,
                y,
                line[:150]
            )

            y -= 14

    pdf.save()

    buffer.seek(0)

    return send_file(
        buffer,
        mimetype="application/pdf",
        as_attachment=True,
        download_name="SmartATS_Optimized_Resume.pdf"
    )


# --------------------------------------------------
# DOWNLOAD ATS REPORT
# --------------------------------------------------

@app.route("/download-report")
@login_required
def download_report():

    result = session.get("last_analysis")

    if not result:

        flash("Please analyze your resume first.", "warning")
        return redirect(url_for("analyzer"))

    pdf_buffer = generate_analysis_pdf(result)

    return send_file(
        pdf_buffer,
        mimetype="application/pdf",
        as_attachment=True,
        download_name="SmartATS_Analysis_Report.pdf"
    )


# --------------------------------------------------
# SUBSCRIPTION
# --------------------------------------------------

@app.route("/subscription")
@login_required
def subscription():

    usage = get_user_usage(
        get_current_user_id()
    )

    current_plan = row_value(
        usage,
        "plan_name",
        "Free"
    )

    current_subscription = get_subscription(
        get_current_user_id()
    )

    return render_template(
        "subscription.html",
        current_plan=current_plan,
        subscription=current_subscription
    )


# --------------------------------------------------
# DEMO PAYMENT
# --------------------------------------------------

@app.route(
    "/demo-payment/<plan_name>",
    methods=["GET", "POST"]
)
@login_required
def demo_payment(plan_name):

    plans = {
        "Basic": 99,
        "Advanced": 199
    }

    if plan_name not in plans:

        flash("Invalid subscription plan.", "danger")
        return redirect(url_for("subscription"))

    if request.method == "POST":

        user_id = get_current_user_id()

        amount = plans[plan_name]

        try:

            record_payment(
                user_id,
                plan_name,
                amount
            )

            upgraded = upgrade_user_plan(
                user_id,
                plan_name
            )

            if not upgraded:

                flash("Unable to activate subscription.", "danger")
                return redirect(url_for("subscription"))

            flash(
                "Demo payment successful. Your plan is activated.",
                "success"
            )

            return redirect(url_for("payment_success"))

        except Exception as error:

            print("Payment Error:", error)

            flash("Payment processing failed.", "danger")

    return render_template(
        "demo-payment.html",
        plan_name=plan_name,
        amount=plans[plan_name]
    )


# --------------------------------------------------
# PAYMENT SUCCESS
# --------------------------------------------------

@app.route("/payment-success")
@login_required
def payment_success():

    return render_template(
        "payment-success.html"
    )


# --------------------------------------------------
# PAYMENT HISTORY
# --------------------------------------------------

@app.route("/payment-history")
@login_required
def payment_history():

    payments = get_payment_history(
        get_current_user_id()
    )

    return render_template(
        "payment-history.html",
        payments=payments
    )


# --------------------------------------------------
# ERROR HANDLERS
# --------------------------------------------------

@app.errorhandler(404)
def page_not_found(error):

    return render_template(
        "404.html"
    ), 404


@app.errorhandler(413)
def file_too_large(error):

    flash(
        "File is too large. Maximum upload size is 10 MB.",
        "danger"
    )

    return redirect(url_for("analyzer"))


@app.errorhandler(500)
def internal_server_error(error):

    print("Internal Server Error:", error)

    return (
        "Something went wrong. Please check the terminal for details.",
        500
    )


# --------------------------------------------------
# RUN APPLICATION
# --------------------------------------------------

if __name__ == "__main__":

    app.run(
        host="127.0.0.1",
        port=5000,
        debug=True
    )
