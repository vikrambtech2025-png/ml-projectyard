import streamlit as st
import os

from rag.loader import load_document
from rag.pipeline import create_vector_db, create_qa_chain

st.set_page_config(page_title="RAG Chatbot")

st.title("📄 Multi-Document RAG Chatbot")

uploaded_file = st.file_uploader("Upload PDF or DOCX")

if uploaded_file:
    file_path = os.path.join("data", uploaded_file.name)

    with open(file_path, "wb") as f:
        f.write(uploaded_file.getbuffer())

    st.success("File uploaded!")

    docs = load_document(file_path)
    db = create_vector_db(docs)
    qa = create_qa_chain(db)

    query = st.text_input("Ask a question")

    if query:
        answer = qa.run(query)
        st.write("### Answer:")
        st.write(answer)