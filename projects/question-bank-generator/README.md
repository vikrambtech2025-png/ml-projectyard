<div align="center">

<img src="assets/icon.svg" width="100%" alt="Question Bank Generator"/>

# Question Bank Generator

**AI-powered question bank generator from PDF documents**

[![Python 3.8+](https://img.shields.io/badge/python-3.8+-3776AB.svg?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![Flask](https://img.shields.io/badge/flask-3.0+-000000.svg?style=for-the-badge&logo=flask&logoColor=white)](https://flask.palletsprojects.com/)
[![PyMuPDF](https://img.shields.io/badge/pymupdf-1.23+-E1393A.svg?style=for-the-badge&logo=pdf&logoColor=white)](https://pymupdf.readthedocs.io/)
[![License: MIT](https://img.shields.io/badge/License-MIT-22c55e.svg?style=for-the-badge)](LICENSE)

Upload PDF documents and automatically generate question banks for exam preparation.

</div>

---

## Overview

Question Bank Generator is a Flask web application that extracts text from PDF documents and generates question banks using NLP-based text processing. Upload study materials and get structured question sets for exam preparation.

---

## Features

| Feature | Description |
|---------|-------------|
| **PDF Processing** | Extracts text from PDF documents using PyMuPDF |
| **Question Generation** | NLP-based question extraction from document content |
| **Subject Organization** | Categorize questions by subject/topic |
| **Web Interface** | Browser-based UI for uploading and managing question banks |
| **Export** | Download generated question banks |
| **History** | SQLite-backed history of generated question banks |

---

## Tech Stack

| Layer | Technology | Purpose |
|-------|-----------|---------|
| Backend | Flask 3.0 | Web framework |
| PDF Parsing | PyMuPDF (fitz) | High-quality text extraction |
| Database | SQLite | Question bank history |
| Deployment | Gunicorn | Production WSGI server |

---

## Quick Start

### Prerequisites

- Python 3.8+
- pip

### Installation

```bash
git clone https://github.com/vikrambtech2025-png/question-bank-generator.git
cd question-bank-generator
python -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### Run

```bash
flask run
```

Open **http://127.0.0.1:5000** in your browser.

---

## Usage

1. **Upload a PDF** — Select a study material or textbook PDF
2. **Select Subject** — Categorize the content by subject
3. **Generate** — The system extracts questions from the document
4. **Review & Export** — View generated questions and download the question bank

---

## Project Structure

```
question-bank-generator/
├── app.py              # Flask routes — upload, generate, export
├── requirements.txt    # Python dependencies
├── uploads/            # Uploaded PDF files
├── templates/
│   └── index.html      # Web interface
└── README.md
```

---

## Contributing

Contributions are welcome! Open an issue or submit a pull request.

## License

MIT

---

<div align="center">

**Built with Flask + PyMuPDF + SQLite**

</div>
