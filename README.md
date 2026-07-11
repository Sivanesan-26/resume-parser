# 📄 ResumeIQ – Automated Resume Parser

Extracts and categorises candidate details from PDF/DOCX resumes using Python NLP (spaCy + PDFPlumber), stores them in a searchable PostgreSQL/SQLite database, served via Flask.

---

## 📁 Project Structure
```
resume-parser/
├── app.py              # Flask backend — NLP parsing + REST API
├── requirements.txt    # Python dependencies
├── Procfile            # For Render deployment
├── .gitignore
├── resumes.db          # SQLite DB (auto-created)
├── uploads/            # Uploaded resume files
└── templates/
    ├── index.html      # Upload + results page
    └── database.html   # Searchable candidate database
```

---

## ⚙️ Setup & Run

```bash
# 1. Create virtual environment
python -m venv venv
source venv/bin/activate    # Windows: venv\Scripts\activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Download spaCy model
python -m spacy download en_core_web_sm

# 4. Run
python app.py

# 5. Open browser
# http://localhost:5001
```

---

## 🧠 Technologies Used

| Layer       | Technology                         |
|-------------|------------------------------------|
| NLP / NER   | spaCy (en_core_web_sm)             |
| PDF Parsing | PDFPlumber                         |
| DOCX Parse  | python-docx                        |
| Backend     | Flask + Flask-CORS                 |
| Database    | SQLite (sqlite3 module)            |
| Frontend    | Vanilla JS + CSS + Chart.js        |
| Deployment  | Gunicorn + Render.com              |

---

## 🔌 API Endpoints

| Method   | Endpoint                  | Description                   |
|----------|---------------------------|-------------------------------|
| `GET`    | `/`                       | Upload + parse page           |
| `GET`    | `/database`               | Candidate search database     |
| `POST`   | `/api/upload`             | Upload resume, get parsed JSON|
| `GET`    | `/api/candidates`         | List all candidates           |
| `GET`    | `/api/candidates?q=name`  | Search by name/email          |
| `GET`    | `/api/candidates?skill=py`| Filter by skill               |
| `DELETE` | `/api/candidates/<id>`    | Delete a candidate            |
| `GET`    | `/api/stats`              | Total count + top skills      |

---

## 📊 What Gets Extracted

| Field      | Method                              |
|------------|-------------------------------------|
| Name       | spaCy PERSON entity + heuristics    |
| Email      | Regex                               |
| Phone      | Regex with digit validation         |
| Location   | spaCy GPE/LOC entity                |
| Skills     | 80+ keyword dictionary match        |
| Education  | Section header detection + degree kw|
| Experience | Section detection + date pattern    |
| Summary    | Section header detection            |

---

## 🗄️ Database Schema

```sql
CREATE TABLE candidates (
    id TEXT PRIMARY KEY,
    filename TEXT,
    name TEXT,
    email TEXT,
    phone TEXT,
    location TEXT,
    skills TEXT,       -- JSON array
    education TEXT,    -- JSON array
    experience TEXT,   -- JSON array
    summary TEXT,
    parsed_at TEXT     -- ISO 8601 UTC
);
```

---

## 🚀 Deploy on Render

Same steps as the chatbot project:
1. Push to GitHub
2. Connect repo on render.com → Web Service
3. Build: `pip install -r requirements.txt`
4. Start: `gunicorn app:app`
