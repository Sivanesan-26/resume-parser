import os
import re
import uuid
import json
import datetime
import sqlite3

import pdfplumber
import docx
import spacy

from flask import Flask, request, jsonify, render_template
from flask_cors import CORS
from werkzeug.utils import secure_filename

app = Flask(__name__)
CORS(app)

UPLOAD_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "uploads")
DB_PATH       = os.path.join(os.path.dirname(os.path.abspath(__file__)), "resumes.db")
ALLOWED_EXT   = {"pdf", "docx", "doc"}
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024  # 5 MB

os.makedirs(UPLOAD_FOLDER, exist_ok=True)

try:
    nlp = spacy.load("en_core_web_sm")
except OSError:
    import subprocess
    subprocess.run(["python", "-m", "spacy", "download", "en_core_web_sm"])
    nlp = spacy.load("en_core_web_sm")

# ── Database ──────────────────────────────────────────────────────────────────

def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS candidates (
            id TEXT PRIMARY KEY, filename TEXT, name TEXT,
            email TEXT, phone TEXT, location TEXT,
            skills TEXT, education TEXT, experience TEXT,
            summary TEXT, parsed_at TEXT
        )
    """)
    conn.commit()
    conn.close()

def save_candidate(data):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("INSERT OR REPLACE INTO candidates VALUES (?,?,?,?,?,?,?,?,?,?,?)", (
        data["id"], data["filename"], data["name"],
        data["email"], data["phone"], data["location"],
        json.dumps(data["skills"]), json.dumps(data["education"]),
        json.dumps(data["experience"]), data["summary"], data["parsed_at"]
    ))
    conn.commit()
    conn.close()

def get_candidates(query="", skill=""):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT * FROM candidates ORDER BY parsed_at DESC")
    rows = c.fetchall()
    conn.close()
    cols = ["id","filename","name","email","phone","location","skills","education","experience","summary","parsed_at"]
    result = []
    for r in rows:
        d = dict(zip(cols, r))
        d["skills"]     = json.loads(d["skills"] or "[]")
        d["education"]  = json.loads(d["education"] or "[]")
        d["experience"] = json.loads(d["experience"] or "[]")
        q = query.lower(); s = skill.lower()
        if (not q or q in (d["name"] or "").lower() or q in (d["email"] or "").lower()) and \
           (not s or any(s in sk.lower() for sk in d["skills"])):
            result.append(d)
    return result

def delete_candidate(cid):
    conn = sqlite3.connect(DB_PATH)
    sqlite3.connect(DB_PATH).cursor().execute("DELETE FROM candidates WHERE id=?", (cid,))
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("DELETE FROM candidates WHERE id=?", (cid,))
    conn.commit()
    conn.close()

# ── Text Extraction ───────────────────────────────────────────────────────────

def extract_text(path):
    ext = path.rsplit(".", 1)[-1].lower()
    if ext == "pdf":
        text = ""
        with pdfplumber.open(path) as pdf:
            for page in pdf.pages:
                t = page.extract_text()
                if t: text += t + "\n"
        return text.strip()
    elif ext in ("docx","doc"):
        doc = docx.Document(path)
        return "\n".join(p.text for p in doc.paragraphs).strip()
    return ""

# ── NLP Parsing ───────────────────────────────────────────────────────────────

EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[a-zA-Z]{2,}")
PHONE_RE = re.compile(r"(\+?\d[\d\s\-().]{7,}\d)")

SKILLS = [
    "python","java","javascript","typescript","c++","c#","ruby","go","rust","swift","kotlin","scala","r","matlab","php","bash","shell",
    "html","css","react","angular","vue","next.js","node.js","express","flask","django","fastapi","spring","laravel",
    "machine learning","deep learning","nlp","computer vision","tensorflow","pytorch","keras","scikit-learn","pandas","numpy","matplotlib","opencv",
    "aws","azure","gcp","docker","kubernetes","terraform","ansible","jenkins","ci/cd","linux","nginx",
    "sql","mysql","postgresql","mongodb","sqlite","redis","elasticsearch","firebase",
    "git","github","jira","figma","postman","tableau","power bi","excel",
    "android","ios","flutter","react native","rest api","graphql","microservices","agile","scrum","devops"
]

SECTIONS = {
    "experience": ["experience","work experience","employment","work history","professional experience","internship","internships"],
    "education":  ["education","academic","qualification","schooling","university","college"],
    "skills":     ["skills","technical skills","core competencies","technologies","expertise"],
    "summary":    ["summary","objective","profile","about","overview","career objective"]
}

DEGREE_KW = ["b.e","b.tech","m.tech","b.sc","m.sc","bca","mca","mba","phd","bachelor","master","diploma","b.e.","high school"]

def extract_name(text, doc):
    for line in [l.strip() for l in text.split("\n") if l.strip()][:6]:
        if 2 <= len(line.split()) <= 5 and len(line) < 55 and not EMAIL_RE.search(line) and not PHONE_RE.search(line):
            if not any(k in line.lower() for k in ["resume","cv","profile","curriculum"]):
                d2 = nlp(line)
                for ent in d2.ents:
                    if ent.label_ == "PERSON": return ent.text
                if line.istitle() or line.isupper(): return line.title()
                return line
    for ent in doc.ents:
        if ent.label_ == "PERSON": return ent.text
    return "Unknown"

def extract_section_lines(text, headers):
    lines = text.split("\n"); in_sec = False; out = []
    for line in lines:
        l = line.strip().lower()
        if any(h in l for h in headers) and len(l) < 50:
            in_sec = True; continue
        if in_sec:
            if any(any(h in l for h in hlist) for sec, hlist in SECTIONS.items() if hlist != headers) and len(l) < 50 and l:
                break
            if line.strip(): out.append(line.strip())
    return out

def parse_resume(text):
    doc = nlp(text[:50000])

    # Skills
    tl = text.lower()
    skills = []
    for sk in SKILLS:
        if re.search(r"\b" + re.escape(sk) + r"\b", tl):
            skills.append(sk.title() if len(sk) > 3 else sk.upper())

    # Education
    edu_lines = extract_section_lines(text, SECTIONS["education"])
    if not edu_lines:
        edu_lines = [l.strip() for l in text.split("\n") if any(d in l.lower() for d in DEGREE_KW)]
    education = []
    chunk = []
    for l in edu_lines:
        chunk.append(l)
        if len(chunk) >= 3:
            education.append(" | ".join(chunk)); chunk = []
    if chunk: education.append(" | ".join(chunk))

    # Experience
    exp_lines = extract_section_lines(text, SECTIONS["experience"])
    experience = []; chunk = []
    for l in exp_lines:
        if re.search(r"\b(20\d{2}|19\d{2}|present|current)\b", l.lower()):
            if chunk: experience.append(" ".join(chunk))
            chunk = [l]
        else: chunk.append(l)
    if chunk: experience.append(" ".join(chunk))
    if not experience: experience = exp_lines[:6]

    # Location
    location = ""
    for ent in doc.ents:
        if ent.label_ in ("GPE","LOC"): location = ent.text; break

    # Summary
    summ_lines = extract_section_lines(text, SECTIONS["summary"])
    summary = " ".join(summ_lines[:4])

    phone_m = PHONE_RE.findall(text)
    phone = ""
    for m in phone_m:
        if 7 <= len(re.sub(r"\D","",m)) <= 15:
            phone = m.strip(); break

    return {
        "name":       extract_name(text, doc),
        "email":      (EMAIL_RE.search(text) or type("",(),{"group":lambda s:""})()).group(0) if EMAIL_RE.search(text) else "",
        "phone":      phone,
        "location":   location,
        "skills":     list(dict.fromkeys(skills)),
        "education":  education[:5],
        "experience": experience[:6],
        "summary":    summary,
    }

# ── Routes ────────────────────────────────────────────────────────────────────

@app.route("/")
def index(): return render_template("index.html")

@app.route("/database")
def database(): return render_template("database.html")

@app.route("/api/upload", methods=["POST"])
def upload():
    if "resume" not in request.files:
        return jsonify({"error": "No file provided"}), 400
    file = request.files["resume"]
    ext  = (file.filename or "").rsplit(".", 1)[-1].lower()
    if ext not in ALLOWED_EXT:
        return jsonify({"error": f".{ext} not supported. Upload PDF or DOCX."}), 400

    filename  = secure_filename(file.filename)
    save_path = os.path.join(UPLOAD_FOLDER, filename)
    file.save(save_path)

    try:
        raw = extract_text(save_path)
        if not raw.strip():
            return jsonify({"error": "No text found. Try a non-scanned PDF."}), 422
        parsed = parse_resume(raw)
        parsed.update({"id": str(uuid.uuid4()), "filename": filename,
                        "parsed_at": datetime.datetime.utcnow().isoformat(),
                        "raw_preview": raw[:2000]})
        save_candidate(parsed)
        return jsonify(parsed)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/candidates")
def candidates():
    return jsonify(get_candidates(request.args.get("q",""), request.args.get("skill","")))

@app.route("/api/candidates/<cid>", methods=["DELETE"])
def delete(cid):
    delete_candidate(cid)
    return jsonify({"deleted": cid})

@app.route("/api/stats")
def stats():
    all_c = get_candidates()
    freq  = {}
    for c in all_c:
        for s in c["skills"]: freq[s] = freq.get(s,0)+1
    top = sorted(freq.items(), key=lambda x:-x[1])[:10]
    return jsonify({"total": len(all_c), "top_skills": [{"skill":k,"count":v} for k,v in top]})

init_db()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5001))
    app.run(host="0.0.0.0", port=port, debug=False)
