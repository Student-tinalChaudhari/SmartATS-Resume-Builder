
from flask import Blueprint, render_template, request, jsonify, send_file
import re
from io import BytesIO
from datetime import datetime

from reportlab.pdfgen import canvas
from reportlab.lib.utils import simpleSplit


career_bp = Blueprint("career", __name__)


# ==================================================
# INTERVIEW QUESTIONS
# ==================================================

QUESTIONS = {
    "HR": [
        "Tell me about yourself.",
        "What are your strengths and weaknesses?",
        "Why should we hire you?",
        "Where do you see yourself in five years?",
        "Why do you want to work with our company?"
    ],

    "Python Developer": [
        "What is Python and what are its main features?",
        "Explain OOP concepts in Python with examples.",
        "What is the difference between list and tuple?",
        "Explain exception handling in Python.",
        "What are decorators in Python?"
    ],

    "Web Developer": [
        "What is HTML and why is it used?",
        "Explain CSS Flexbox.",
        "What is JavaScript and how does it work?",
        "What is the difference between GET and POST?",
        "Explain Flask routing."
    ],

    "Data Analyst": [
        "What is data analysis?",
        "Explain SQL joins with examples.",
        "What is data visualization?",
        "What is the difference between mean and median?",
        "What is Power BI?"
    ]
}


# ==================================================
# SAMPLE JOB DATABASE
# ==================================================

JOBS = [
    {
        "role": "Python Developer",
        "skills": ["python", "flask", "sql"],
        "level": "Fresher"
    },
    {
        "role": "Web Developer",
        "skills": ["html", "css", "javascript"],
        "level": "Fresher"
    },
    {
        "role": "Data Analyst",
        "skills": ["python", "sql", "excel", "power bi"],
        "level": "Fresher"
    },
    {
        "role": "AI / ML Developer",
        "skills": ["python", "machine learning", "tensorflow"],
        "level": "Intermediate"
    },
    {
        "role": "Frontend Developer",
        "skills": ["html", "css", "javascript", "react"],
        "level": "Fresher"
    },
    {
        "role": "Backend Developer",
        "skills": ["python", "flask", "api", "sql"],
        "level": "Fresher"
    },
    {
        "role": "Database Developer",
        "skills": ["sql", "mysql", "database", "python"],
        "level": "Fresher"
    }
]


# ==================================================
# CAREER ROADMAP DATABASE
# ==================================================

ROADMAPS = {
    "Python Developer": [
        "Learn Python fundamentals, variables and data types.",
        "Practice loops, functions and data structures.",
        "Understand OOP, inheritance and exception handling.",
        "Learn Flask and REST API development.",
        "Practice SQL and database integration.",
        "Build real-world Python applications.",
        "Learn Git and GitHub for version control.",
        "Prepare Python interview questions and publish your portfolio."
    ],

    "Data Analyst": [
        "Learn Excel and spreadsheet fundamentals.",
        "Master SQL queries, joins and subqueries.",
        "Learn Python with NumPy and Pandas.",
        "Understand data cleaning and preprocessing.",
        "Practice charts and data visualization.",
        "Learn Power BI and dashboard development.",
        "Complete real-world data analysis projects.",
        "Build a portfolio and prepare for interviews."
    ],

    "Web Developer": [
        "Learn HTML structure and semantic elements.",
        "Master CSS, Flexbox and responsive design.",
        "Learn JavaScript fundamentals and DOM manipulation.",
        "Understand frontend and backend architecture.",
        "Build applications using Python Flask.",
        "Learn databases and REST APIs.",
        "Deploy projects and manage code using GitHub.",
        "Build a professional web development portfolio."
    ],

    "AI / ML Developer": [
        "Learn Python programming fundamentals.",
        "Study mathematics, probability and statistics.",
        "Learn NumPy, Pandas and Matplotlib.",
        "Understand supervised and unsupervised learning.",
        "Practice machine learning algorithms.",
        "Learn model evaluation and optimization.",
        "Build practical AI and machine learning projects.",
        "Learn deployment and develop an AI portfolio."
    ]
}


# ==================================================
# CAREER HUB
# ==================================================

@career_bp.route("/career-hub")
def career_hub():
    return render_template("career_hub.html")


# ==================================================
# START MOCK INTERVIEW
# ==================================================

@career_bp.route("/mock-interview", methods=["POST"])
def mock_interview():

    data = request.get_json(silent=True) or {}

    category = str(data.get("category", "HR")).strip()

    questions = QUESTIONS.get(category)

    if not questions:
        return jsonify({
            "error": "Invalid interview category."
        }), 400

    return jsonify({
        "category": category,
        "questions": questions,
        "total_questions": len(questions)
    })


# ==================================================
# INTERVIEW EVALUATION
# ==================================================

def evaluate_answer(question, answer):

    answer = answer.strip()

    words = re.findall(r"\b[\w+#.-]+\b", answer)

    word_count = len(words)

    if word_count == 0:
        return {
            "score": 0,
            "feedback": "No answer provided. Please attempt this question."
        }

    # Answer length score
    length_score = min(30, word_count * 1.5)

    # Basic question-related keyword checks
    question_words = set(
        re.findall(r"[a-z+#]+", question.lower())
    )

    answer_words = set(
        re.findall(r"[a-z+#]+", answer.lower())
    )

    common_words = question_words.intersection(answer_words)

    relevance_score = min(30, len(common_words) * 7)

    # Example / explanation indicators
    example_words = [
        "example", "for instance", "such as",
        "because", "therefore", "experience"
    ]

    example_score = 20 if any(
        term in answer.lower() for term in example_words
    ) else 5

    # Structure indicators
    structure_words = [
        "first", "second", "finally",
        "also", "however", "in addition"
    ]

    structure_score = 20 if any(
        term in answer.lower() for term in structure_words
    ) else 10

    score = min(
        100,
        round(
            length_score +
            relevance_score +
            example_score +
            structure_score
        )
    )

    if word_count < 5:
        feedback = (
            "Your answer is too short. "
            "Explain your understanding with an example."
        )

    elif score >= 75:
        feedback = (
            "Good practice answer. Improve it further "
            "with accurate technical details and specific examples."
        )

    elif score >= 45:
        feedback = (
            "Good start. Add more relevant details, "
            "examples and a clearer explanation."
        )

    else:
        feedback = (
            "Keep practicing. Focus on answering the question "
            "directly and explaining your concepts clearly."
        )

    return {
        "score": score,
        "feedback": feedback
    }


@career_bp.route("/evaluate-interview", methods=["POST"])
def evaluate_interview():

    data = request.get_json(silent=True) or {}

    answers = data.get("answers", [])

    if not isinstance(answers, list) or not answers:
        return jsonify({
            "error": "Please provide interview answers."
        }), 400

    if len(answers) > 30:
        return jsonify({
            "error": "Too many answers submitted."
        }), 400

    results = []
    total = 0

    for item in answers:

        if not isinstance(item, dict):
            continue

        answer = str(item.get("answer", ""))[:5000].strip()

        question = str(item.get("question", ""))[:500].strip()

        evaluation = evaluate_answer(question, answer)

        results.append({
            "question": question,
            "score": evaluation["score"],
            "feedback": evaluation["feedback"]
        })

        total += evaluation["score"]

    if not results:
        return jsonify({
            "error": "No valid answers found."
        }), 400

    average = round(total / len(results))

    if average >= 75:
        overall = "Excellent practice! Continue improving your technical explanations."

    elif average >= 45:
        overall = "Good effort! Work on relevance, examples and answer structure."

    else:
        overall = "Keep practicing. Review the questions and improve your explanations."

    return jsonify({
        "average_score": average,
        "results": results,
        "overall_feedback": overall,
        "total_questions": len(results),
        "evaluated_at": datetime.now().strftime("%d-%m-%Y %H:%M")
    })


# ==================================================
# DOWNLOAD INTERVIEW REPORT PDF
# ==================================================

@career_bp.route("/download-interview-report", methods=["POST"])
def download_interview_report():

    data = request.get_json(silent=True) or {}

    results = data.get("results", [])

    if not isinstance(results, list) or not results:
        return jsonify({
            "error": "No interview report available."
        }), 400

    buffer = BytesIO()

    pdf = canvas.Canvas(buffer)

    width, height = 595, 842

    y = height - 55

    pdf.setTitle("SmartATS Interview Practice Report")

    pdf.setFont("Helvetica-Bold", 19)
    pdf.drawString(40, y, "SmartATS Interview Report")

    y -= 30

    average = data.get("average_score", 0)

    pdf.setFont("Helvetica-Bold", 13)
    pdf.drawString(
        40,
        y,
        f"Overall Practice Score: {average}/100"
    )

    y -= 35

    pdf.setFont("Helvetica", 10)

    for index, item in enumerate(results, start=1):

        question = str(item.get("question", "Question"))[:500]

        feedback = str(item.get("feedback", ""))[:1000]

        score = item.get("score", 0)

        lines = simpleSplit(
            f"Q{index}. {question}",
            "Helvetica-Bold",
            10,
            width - 80
        )

        if y < 100:
            pdf.showPage()
            y = height - 55

        pdf.setFont("Helvetica-Bold", 10)

        for line in lines:
            pdf.drawString(40, y, line)
            y -= 15

        pdf.setFont("Helvetica", 10)

        pdf.drawString(
            45,
            y,
            f"Score: {score}/100"
        )

        y -= 16

        for line in simpleSplit(
            feedback,
            "Helvetica",
            10,
            width - 90
        ):

            if y < 55:
                pdf.showPage()
                y = height - 55

            pdf.drawString(45, y, line)
            y -= 15

        y -= 15

    pdf.save()

    buffer.seek(0)

    return send_file(
        buffer,
        as_attachment=True,
        download_name="SmartATS_Interview_Report.pdf",
        mimetype="application/pdf"
    )


# ==================================================
# JOB MATCHING
# ==================================================

@career_bp.route("/job-matching", methods=["POST"])
def job_matching():

    data = request.get_json(silent=True) or {}

    skills_text = str(data.get("skills", "")).lower().strip()

    if not skills_text:
        return jsonify({
            "error": "Please enter your skills."
        }), 400

    matches = []

    for job in JOBS:

        required = job["skills"]

        matched = [
            skill for skill in required
            if skill in skills_text
        ]

        missing = [
            skill for skill in required
            if skill not in skills_text
        ]

        score = round(
            len(matched) / len(required) * 100
        )

        matches.append({
            "role": job["role"],
            "level": job["level"],
            "score": score,
            "matched_skills": matched,
            "missing_skills": missing
        })

    matches.sort(
        key=lambda item: item["score"],
        reverse=True
    )

    return jsonify({
        "matches": matches,
        "message": "Sample job matching completed."
    })


# ==================================================
# COVER LETTER GENERATOR
# ==================================================

@career_bp.route("/cover-letter", methods=["POST"])
def cover_letter():

    data = request.get_json(silent=True) or {}

    name = str(data.get("name", "Candidate")).strip()[:100]

    role = str(data.get("role", "the position")).strip()[:100]

    company = str(data.get("company", "your organization")).strip()[:100]

    skills = str(
        data.get("skills", "relevant skills")
    ).strip()[:500]

    experience = str(
        data.get("experience", "projects and practical learning")
    ).strip()[:500]

    if not name or not role or not company:
        return jsonify({
            "error": "Name, job role and company are required."
        }), 400

    letter = f"""Dear Hiring Manager,

I am writing to express my interest in the {role} position at {company}.

My name is {name}. I have knowledge of {skills}.

Through my experience and projects, including {experience}, I have developed technical knowledge, problem-solving abilities and a willingness to learn.

I am enthusiastic about applying my skills, contributing to your team and taking on new challenges.

I would appreciate the opportunity to discuss how my qualifications and interests align with this position.

Thank you for your time and consideration.

Sincerely,
{name}"""

    return jsonify({
        "letter": letter,
        "message": "Cover letter generated successfully."
    })


# ==================================================
# CAREER ROADMAP
# ==================================================

@career_bp.route("/career-roadmap", methods=["POST"])
def career_roadmap():

    data = request.get_json(silent=True) or {}

    role = str(
        data.get("role", "Python Developer")
    ).strip()

    steps = ROADMAPS.get(role)

    if not steps:
        return jsonify({
            "error": "Invalid career role."
        }), 400

    return jsonify({
        "role": role,
        "steps": steps,
        "total_steps": len(steps),
        "message": "Career roadmap generated successfully."
    })
