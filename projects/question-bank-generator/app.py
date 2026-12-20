import os
import random
import re
import sqlite3
from datetime import datetime

import fitz
from flask import (
    Flask,
    flash,
    redirect,
    render_template_string,
    request,
    send_file,
    url_for,
)
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.secret_key = "vcet_qb_generator_2026"
app.config["UPLOAD_FOLDER"] = "uploads"
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024

os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

ALLOWED_EXTENSIONS = {"pdf", "txt"}


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def init_db():
    conn = sqlite3.connect("qb_database.db")
    conn.execute("""CREATE TABLE IF NOT EXISTS generated_qb
                    (id INTEGER PRIMARY KEY AUTOINCREMENT,
                     subject TEXT,
                     filename TEXT,
                     timestamp DATETIME DEFAULT CURRENT_TIMESTAMP)""")
    conn.commit()
    conn.close()


def extract_text_from_pdf(filepath):
    text = ""
    try:
        doc = fitz.open(filepath)
        for page in doc:
            text += page.get_text()
        doc.close()
    except Exception as e:
        print(f"PDF Error: {e}")
    return text


def extract_text_from_txt(filepath):
    try:
        with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
            return f.read()
    except:
        return ""


def analyze_syllabus(text):
    lines = text.split("\n")
    units = []
    topics = []

    unit_patterns = [
        r"unit[-\\s]*(\\d+)",
        r"module[-\\s]*(\\d+)",
        r"chapter[-\\s]*(\\d+)",
    ]

    for line in lines:
        line_clean = line.strip()
        if not line_clean:
            continue

        for pattern in unit_patterns:
            match = re.search(pattern, line_clean, re.IGNORECASE)
            if match:
                units.append(f"Unit {match.group(1)}")
                break

        if 3 <= len(line_clean.split()) <= 12 and not line_clean.lower().startswith(
            ("note", "reference", "textbook")
        ):
            topics.append(line_clean)

    keywords = set(re.findall(r"\\b[A-Z][a-z]+(?:\\s+[A-Z][a-z]+)*\\b", text))
    keywords.update(
        re.findall(
            r"\\b(?:python|flask|sqlite|inheritance|polymorphism|exception|module|package|file|class|object)\\b",
            text,
            re.IGNORECASE,
        )
    )

    return {
        "units": (
            units[:5] if units else ["Unit 1", "Unit 2", "Unit 3", "Unit 4", "Unit 5"]
        ),
        "topics": topics[:30],
        "keywords": list(keywords)[:20],
    }


def generate_2mark_questions(topics, keywords):
    templates = [
        "Define {}.",
        "What is {}?",
        "State the purpose of {}.",
        "Differentiate between {} and {}.",
        "List any two features of {}.",
        "Write the syntax for {}.",
        "What is the use of {} in Python?",
    ]

    questions = []
    used = set()
    pool = topics[:8] + keywords[:8]
    random.shuffle(pool)

    for item in pool:
        if len(questions) >= 10:
            break
        t = random.choice(templates)
        if "{} and {}" in t or "Differentiate" in t:
            if len(pool) > 1:
                q = t.format(item, random.choice([p for p in pool if p != item]))
            else:
                q = f"Define {item}."
        else:
            q = t.format(item)

        if q not in used:
            questions.append(q)
            used.add(q)

    return questions


def generate_12mark_questions(units, topics):
    templates_12 = [
        (
            "Explain {} in detail with suitable examples.",
            "Develop a Python program to demonstrate {}.",
        ),
        (
            "Discuss the concept of {} and its types.",
            "Write a Python program using {} with output.",
        ),
        (
            "Describe {} with neat diagram.",
            "Implement {} in Python and explain its working.",
        ),
    ]

    questions = []
    for i, unit in enumerate(units[:3]):
        topic = topics[i] if i < len(topics) else f"Concept from {unit}"
        theory, practical = random.choice(templates_12)
        q = f"{i+1}. i) {theory.format(topic)} ii) {practical.format(topic)}"
        questions.append((unit, q))

    return questions


def generate_16mark_questions(units, topics):
    case_studies = [
        "A company wants to automate {}. Design a complete Python solution using {} and explain implementation.",
        "A college needs to manage {} data. Develop a Flask application with database connectivity for {} and discuss architecture.",
    ]

    questions = []
    for i, unit in enumerate(units[:2]):
        topic = topics[i] if i < len(topics) else f"Advanced {unit}"
        template = random.choice(case_studies)
        q = template.format(topic, topic)
        questions.append((unit, q))

    return questions


INDEX_HTML = """
<!DOCTYPE html>
<html>
<head>
    <title>Question Bank Generator</title>
    <style>
        body { font-family: Arial, sans-serif; max-width: 800px; margin: 50px auto; padding: 20px; background: #f5f5f5; }
        .container { background: white; padding: 30px; border-radius: 10px; box-shadow: 0 2px 10px rgba(0,0,0,0.1); }
        h1 { color: #1f4e79; text-align: center; }
        .form-group { margin: 20px 0; }
        label { display: block; margin-bottom: 8px; font-weight: bold; }
        input[type="text"], input[type="file"] { width: 100%; padding: 10px; border: 2px solid #ddd; border-radius: 5px; box-sizing: border-box; }
        button { background: #1f4e79; color: white; padding: 12px 30px; border: none; border-radius: 5px; cursor: pointer; font-size: 16px; width: 100%; }
        button:hover { background: #163a5c; }
        .flash { padding: 10px; background: #ffcccc; border-radius: 5px; margin: 10px 0; }
    </style>
</head>
<body>
    <div class="container">
        <h1>📚 Question Bank Generator</h1>
        <p style="text-align:center; color:#666;">Upload syllabus PDF → Get 2-mark, 12-mark, 16-mark questions</p>
        
        {% with messages = get_flashed_messages() %}
          {% if messages %}
            {% for message in messages %}
              <div class="flash">{{ message }}</div>
            {% endfor %}
          {% endif %}
        {% endwith %}
        
        <form action="/generate" method="post" enctype="multipart/form-data">
            <div class="form-group">
                <label>Subject Name:</label>
                <input type="text" name="subject" placeholder="Ex: Python Essentials" required>
            </div>
            <div class="form-group">
                <label>Upload Syllabus (PDF/TXT):</label>
                <input type="file" name="file" accept=".pdf,.txt" required>
            </div>
            <button type="submit">Generate Question Bank 🚀</button>
        </form>
    </div>
</body>
</html>
"""

RESULT_HTML = """
<!DOCTYPE html>
<html>
<head>
    <title>Generated Question Bank</title>
    <style>
        body { font-family: Arial, sans-serif; max-width: 900px; margin: 30px auto; padding: 20px; background: #f5f5f5; }
        .container { background: white; padding: 30px; border-radius: 10px; box-shadow: 0 2px 10px rgba(0,0,0,0.1); }
        h1 { color: #1f4e79; }
        h2 { color: #2e7d32; border-bottom: 2px solid #2e7d32; padding-bottom: 5px; }
        h3 { color: #1565c0; }
        .question { margin: 10px 0; padding: 10px; background: #f9f9f9; border-left: 3px solid #1f4e79; }
        .download-btn { display: inline-block; background: #2e7d32; color: white; padding: 12px 25px; text-decoration: none; border-radius: 5px; margin: 20px 0; }
        .back { color: #1f4e79; text-decoration: none; }
    </style>
</head>
<body>
    <div class="container">
        <a href="/" class="back">← Back</a>
        <h1>Question Bank: {{ subject }}</h1>
        <a href="/download/{{ download_file }}" class="download-btn">📥 Download TXT</a>
        
        <h2>PART A - 2 MARKS</h2>
        {% for q in q2 %}
        <div class="question">{{ loop.index }}. {{ q }}</div>
        {% endfor %}
        
        <h2>PART B - 12 MARKS</h2>
        {% for unit, q in q12 %}
        <h3>{{ unit }}</h3>
        <div class="question">{{ q }}</div>
        {% endfor %}
        
        <h2>PART C - 16 MARKS</h2>
        {% for unit, q in q16 %}
        <h3>{{ unit }}</h3>
        <div class="question">{{ q }}</div>
        {% endfor %}
    </div>
</body>
</html>
"""


@app.route("/")
def index():
    return render_template_string(INDEX_HTML)


@app.route("/generate", methods=["POST"])
def generate():
    if "file" not in request.files:
        flash("No file selected")
        return redirect(url_for("index"))

    file = request.files["file"]
    subject = request.form.get("subject", "Unknown Subject")

    if file.filename == "":
        flash("No file selected")
        return redirect(url_for("index"))

    if file and allowed_file(file.filename):
        filename = secure_filename(file.filename)
        filepath = os.path.join(app.config["UPLOAD_FOLDER"], filename)
        file.save(filepath)

        if filename.endswith(".pdf"):
            text = extract_text_from_pdf(filepath)
        else:
            text = extract_text_from_txt(filepath)

        if not text.strip():
            flash("Could not extract text from file")
            return redirect(url_for("index"))

        analysis = analyze_syllabus(text)

        q2 = generate_2mark_questions(analysis["topics"], analysis["keywords"])
        q12 = generate_12mark_questions(analysis["units"], analysis["topics"])
        q16 = generate_16mark_questions(analysis["units"], analysis["topics"])

        conn = sqlite3.connect("qb_database.db")
        conn.execute(
            "INSERT INTO generated_qb (subject, filename) VALUES (?, ?)",
            (subject, filename),
        )
        conn.commit()
        conn.close()

        output_filename = f"QB_{secure_filename(subject)}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"

        with open(output_filename, "w", encoding="utf-8") as f:
            f.write(f"QUESTION BANK\nSubject: {subject}\nGenerated from: {filename}\n")
            f.write("=" * 60 + "\n\nPART A - 2 MARKS\n")
            for i, q in enumerate(q2, 1):
                f.write(f"{i}. {q}\n")
            f.write("\n" + "=" * 60 + "\nPART B - 12 MARKS\n")
            for unit, q in q12:
                f.write(f"\n[{unit}]\n{q}\n")
            f.write("\n" + "=" * 60 + "\nPART C - 16 MARKS\n")
            for unit, q in q16:
                f.write(f"\n[{unit}]\n{q}\n")

        return render_template_string(
            RESULT_HTML,
            subject=subject,
            q2=q2,
            q12=q12,
            q16=q16,
            download_file=output_filename,
        )

    flash("Invalid file type")
    return redirect(url_for("index"))


@app.route("/download/<filename>")
def download(filename):
    return send_file(filename, as_attachment=True)


if __name__ == "__main__":
    init_db()
    print("Question Bank Generator running on http://127.0.0.1:5000")
    app.run(debug=True)
