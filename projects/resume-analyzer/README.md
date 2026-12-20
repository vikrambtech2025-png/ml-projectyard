<div align="center">

<img src="assets/icon.svg" width="100%" alt="Resume Analyzer"/>

# Resume Analyzer

**Enterprise-grade ATS-style resume checker that scores resume-job fit, identifies missing keywords, and flags formatting issues.**

[![CI](https://github.com/vikrambtech2025-png/resume-analyzer/actions/workflows/ci.yml/badge.svg)](https://github.com/vikrambtech2025-png/resume-analyzer/actions/workflows/ci.yml)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-3776AB.svg?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/fastapi-009688.svg?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/react-61DAFB.svg?style=for-the-badge&logo=react&logoColor=black)](https://react.dev/)
[![License: MIT](https://img.shields.io/badge/License-MIT-22c55e.svg?style=for-the-badge)](LICENSE)

</div>

---

## Overview

Resume Analyzer is a lightweight, production-ready tool that acts as an ATS (Applicant Tracking System) simulator. Upload a resume and paste a job description to get an instant analysis of how well your resume matches the position.

### What It Does

| Feature | Description |
|---------|-------------|
| **Keyword Matching** | Fuzzy + exact matching of JD requirements against resume content |
| **Section Detection** | Validates presence of Experience, Education, Skills, Summary |
| **ATS Formatting** | Detects tables, images, unusual fonts, multi-column layouts, text boxes |
| **Composite Scoring** | Weighted score: Keywords (50%) + Sections (25%) + ATS Readiness (25%) |
| **AI Suggestions** | Optional OpenAI-powered improvement tips |

### What It Doesn't Do (By Design)

- Auto-generate rewritten resumes
- Auto-apply to jobs
- Deep personality analysis
- Multi-step recruitment automation

---

## Demo

```
Upload resume (PDF/DOCX) → Paste job description → Click "Analyze"

Results:
  Overall Score:  86/100
  Keyword Match:  73/100  (49 matched, 17 missing, 4 weak)
  Section Check:  100/100 (all sections found)
  ATS Readiness:  100/100 (no formatting issues)
  Processing:     ~30ms
```

---

## Quick Start

### Prerequisites

- **Python 3.11+**
- **Node.js 18+**
- **npm** (comes with Node.js)

### 1. Clone the Repository

```bash
git clone https://github.com/YOUR_USERNAME/resume-analyzer.git
cd resume-analyzer
```

### 2. Set Up Backend

```bash
cd backend
pip install -e ".[test]"
cp ../.env.example .env
uvicorn app.main:app --reload --port 8000
```

### 3. Set Up Frontend (New Terminal)

```bash
cd frontend
npm install
npm run dev
```

### 4. Open in Browser

- **Frontend:** http://localhost:5173
- **API Docs:** http://localhost:8000/api/docs
- **Health Check:** http://localhost:8000/api/v1/health

---

## Docker

```bash
docker compose up --build
```

| Service | URL |
|---------|-----|
| Frontend | http://localhost:5173 |
| Backend API | http://localhost:8000 |
| Swagger UI | http://localhost:8000/api/docs |

---

## API Reference

### `POST /api/v1/analyze`

Analyze a resume against a job description.

**Request:**

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `resume` | file | Yes | PDF or DOCX file (max 10MB) |
| `job_description` | string | Yes | Job description text (10–50,000 chars) |

**Example (cURL):**

```bash
curl -X POST http://localhost:8000/api/v1/analyze \
  -F "resume=@my_resume.pdf" \
  -F "job_description=Looking for a Python developer with FastAPI and Docker experience..."
```

**Response:**

```json
{
  "request_id": "abc123",
  "overall_score": 86,
  "keyword_score": 73,
  "section_score": 100,
  "ats_score": 100,
  "matched_keywords": [
    {"keyword": "python", "matched": true, "score": 1.0, "source": "jd"},
    {"keyword": "docker", "matched": true, "score": 1.0, "source": "jd"}
  ],
  "missing_keywords": [
    {"keyword": "kubernetes", "matched": false, "score": 0.0, "source": "jd"}
  ],
  "weak_keywords": [
    {"keyword": "agile", "matched": false, "score": 0.72, "source": "jd"}
  ],
  "sections": [
    {"name": "experience", "found": true, "page": null},
    {"name": "education", "found": true, "page": null},
    {"name": "skills", "found": true, "page": null},
    {"name": "summary", "found": false, "page": null}
  ],
  "formatting_issues": [
    {"severity": "error", "category": "table", "message": "Table detected", "page": 1}
  ],
  "llm_suggestions": "1. Add a professional summary section...",
  "resume_text_length": 2340,
  "resume_pages": 1,
  "processing_time_ms": 32.5
}
```

### `GET /api/v1/health`

```json
{
  "status": "ok",
  "version": "1.0.0",
  "llm_available": false
}
```

---

## Configuration

Copy `.env.example` to `backend/.env`:

```env
# LLM Integration (optional — app works fully without this)
OPENAI_API_KEY=sk-your-key-here
OPENAI_MODEL=gpt-4o-mini

# Upload Limits
MAX_UPLOAD_SIZE_MB=10

# Scoring Thresholds
KEYWORD_MATCH_THRESHOLD=0.85
```

---

## Testing

```bash
cd backend
python -m pytest tests/ -v --tb=short
```

**50 tests** covering:

| Test Suite | Tests | Coverage |
|-----------|-------|----------|
| ATS Formatting | 13 | Score computation, column detection, font checks |
| Keyword Scoring | 8 | Exact match, fuzzy match, bigrams, edge cases |
| Section Detection | 9 | All expected sections, bonus sections, scoring |
| API Endpoints | 8 | Health, analyze, validation, error handling |
| Parser Service | 7 | Upload validation, PDF/DOCX parsing |
| Analyzer Service | 5 | Full pipeline, scoring, section detection |

---

## Architecture

```
resume-analyzer/
├── backend/                         # FastAPI + Python
│   ├── app/
│   │   ├── main.py                 # App factory, middleware, lifespan
│   │   ├── config.py               # pydantic-settings (env vars)
│   │   ├── exceptions.py           # Custom error hierarchy + handlers
│   │   ├── dependencies.py         # Shared DI (settings, request ID)
│   │   ├── models/
│   │   │   └── schemas.py          # Pydantic v2 request/response models
│   │   ├── routers/
│   │   │   ├── analysis.py         # POST /api/v1/analyze
│   │   │   └── health.py           # GET /api/v1/health
│   │   ├── services/
│   │   │   ├── analyzer_service.py  # Pipeline orchestrator
│   │   │   ├── parser_service.py    # File validation + parsing
│   │   │   └── llm_service.py       # Optional OpenAI integration
│   │   ├── core/
│   │   │   ├── parsers/
│   │   │   │   ├── base.py          # Abstract parser interface
│   │   │   │   ├── pdf_parser.py    # pdfplumber extraction
│   │   │   │   ├── docx_parser.py   # python-docx extraction
│   │   │   │   └── factory.py       # Parser factory
│   │   │   ├── scoring/
│   │   │   │   ├── keyword_scorer.py   # TF-IDF + rapidfuzz matching
│   │   │   │   └── section_detector.py # Regex section detection
│   │   │   └── ats/
│   │   │       └── formatting.py    # Table/image/font/column checks
│   │   └── middleware/
│   │       ├── request_id.py        # X-Request-ID tracking
│   │       └── logging.py           # Structured JSON logging
│   ├── tests/                       # 50 pytest tests
│   ├── pyproject.toml               # Project config + dependencies
│   └── .env.example                 # Template env vars
├── frontend/                        # React + Vite + TypeScript
│   ├── src/
│   │   ├── api/
│   │   │   ├── client.ts            # API client with validation + timeout
│   │   │   └── analysis.ts          # (unused, types in client.ts)
│   │   ├── hooks/
│   │   │   └── useAnalysis.ts       # React Query mutation hook
│   │   ├── components/
│   │   │   ├── FileUploadZone.tsx    # Drag-and-drop resume upload
│   │   │   ├── JobDescriptionInput.tsx # Paste or upload JD
│   │   │   ├── ScoreGauge.tsx       # Animated SVG arc gauge
│   │   │   ├── KeywordPanel.tsx     # Matched/missing/weak keywords
│   │   │   ├── SectionChecklist.tsx # Resume section presence
│   │   │   ├── FormattingWarnings.tsx # ATS formatting issues
│   │   │   ├── LLMSuggestions.tsx   # AI improvement tips
│   │   │   └── ErrorBoundary.tsx    # React error recovery
│   │   ├── lib/
│   │   │   └── utils.ts             # cn(), getScoreColor(), etc.
│   │   ├── App.tsx                  # Main dashboard layout
│   │   ├── main.tsx                 # Entry point + providers
│   │   └── index.css                # Tailwind CSS v4
│   ├── package.json
│   ├── vite.config.ts               # Proxy + Tailwind plugin
│   └── tsconfig.json
├── .github/workflows/
│   └── ci.yml                       # GitHub Actions CI
├── docker-compose.yml               # Docker orchestration
├── backend.Dockerfile
├── frontend.Dockerfile
├── nginx.conf                       # Production reverse proxy
├── .gitignore
├── LICENSE                          # MIT
└── README.md
```

---

## Tech Stack

| Layer | Technology | Purpose |
|-------|-----------|---------|
| Backend | FastAPI + Pydantic v2 | Async API framework |
| PDF Parsing | pdfplumber | Text + table + image detection |
| DOCX Parsing | python-docx | Structured text extraction |
| Keyword Matching | rapidfuzz | Fuzzy string matching |
| Scoring | scikit-learn | TF-IDF vectorization |
| LLM | httpx + OpenAI | Optional AI suggestions |
| Frontend | React + TypeScript | UI framework |
| Build | Vite | Dev server + bundler |
| Styling | Tailwind CSS v4 | Utility-first CSS |
| State | @tanstack/react-query | Server state management |
| Upload | react-dropzone | Drag-and-drop files |
| Notifications | react-hot-toast | Toast messages |

---

## Score Breakdown

The overall score is a weighted composite:

| Component | Weight | How It's Calculated |
|-----------|--------|-------------------|
| **Keyword Score** | 50% | (matched + 0.5 × weak) / total JD keywords |
| **Section Score** | 25% | expected sections found / total expected |
| **ATS Score** | 25% | 100 - (issues × severity), capped at 3 per category |

### Score Ranges

| Score | Rating | Meaning |
|-------|--------|---------|
| 80–100 | Excellent | Strong match, minor improvements possible |
| 70–79 | Good | Solid match, some gaps to address |
| 50–69 | Fair | Moderate match, several improvements needed |
| 30–49 | Needs Work | Significant gaps, major revisions recommended |
| 0–29 | Poor | Weak match, consider tailoring resume substantially |

---

## Contributing

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Commit your changes (`git commit -m 'Add amazing feature'`)
4. Push to the branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

---

## License

This project is licensed under the MIT License — see the [LICENSE](LICENSE) file for details.

---

<div align="center">

**Built with FastAPI + React + Tailwind CSS**

</div>
