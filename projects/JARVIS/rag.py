from langchain_community.vectorstores import Chroma
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_community.document_loaders import PyPDFLoader
import os

DB_DIR = "db"

def load_pdf(file_path):
    loader = PyPDFLoader(file_path)
    docs = loader.load()

    embedding = HuggingFaceEmbeddings()

    db = Chroma.from_documents(
        docs,
        embedding,
        persist_directory=DB_DIR
    )
    db.persist()

def retrieve(query):
    if not os.path.exists(DB_DIR):
        return ""

    embedding = HuggingFaceEmbeddings()

    db = Chroma(
        persist_directory=DB_DIR,
        embedding_function=embedding
    )

    docs = db.similarity_search(query, k=3)

    return " ".join([doc.page_content for doc in docs])