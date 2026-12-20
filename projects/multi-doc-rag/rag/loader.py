# ✅ UPDATED IMPORTS

from langchain_community.document_loaders import PyPDFLoader, Docx2txtLoader


def load_document(path):
    if path.endswith(".pdf"):
        loader = PyPDFLoader(path)

    elif path.endswith(".docx"):
        loader = Docx2txtLoader(path)

    else:
        raise ValueError("Unsupported file")

    return loader.load()