import os
from dotenv import load_dotenv

load_dotenv()

_BASE_DIR = os.path.dirname(os.path.abspath(__file__))


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "mag-secret-key-change-in-production")
    OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
    MODEL = os.getenv("MODEL", "gpt-4.1-mini")
    EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "all-MiniLM-L6-v2")
    LLM_PROVIDER = os.getenv("LLM_PROVIDER", "openai")
    OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
    MEMORY_IMPORTANCE_THRESHOLD = float(os.getenv("MEMORY_IMPORTANCE_THRESHOLD", "0.65"))
    TOP_K_MEMORIES = int(os.getenv("TOP_K_MEMORIES", "5"))

    DATABASE_URL = os.getenv("DATABASE_URL") or f"sqlite:///{os.path.join(_BASE_DIR, 'instance', 'memory.db')}"
    FAISS_INDEX_PATH = os.getenv("FAISS_INDEX_PATH") or os.path.join(_BASE_DIR, "instance", "faiss.index")
