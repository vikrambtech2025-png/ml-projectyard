import streamlit as st
import os
import time

from agent import react_agent
from voice import listen, speak
from rag import load_pdf

st.set_page_config(page_title="Jarvis Agentic RAG", layout="wide")

st.title("🤖 Jarvis - Advanced Agentic RAG")

# Sidebar
with st.sidebar:
    st.header("⚙️ Settings")
    voice_output = st.checkbox("🔊 Voice Output")

# Memory
if "memory" not in st.session_state:
    st.session_state.memory = ""
    
# Disable voice in cloud
if voice_output:
    st.warning("Voice not supported in cloud deployment")

# Messages
if "messages" not in st.session_state:
    st.session_state.messages = []

# CSS
st.markdown("""
<style>
.chat-card {
    padding: 15px;
    border-radius: 15px;
    margin-bottom: 10px;
    color: white;
}
.user-card {
    background-color: #2b313e;
}
.assistant-card {
    background-color: #3a3f4b;
}
</style>
""", unsafe_allow_html=True)

# Show chat
for msg in st.session_state.messages:
    if msg["role"] == "user":
        st.markdown(f'<div class="chat-card user-card">👤 {msg["content"]}</div>', unsafe_allow_html=True)
    else:
        st.markdown(f'<div class="chat-card assistant-card">🤖 {msg["content"]}</div>', unsafe_allow_html=True)

# File upload
uploaded_file = st.file_uploader("📄 Upload PDF", type=["pdf"])

if uploaded_file:
    os.makedirs("data", exist_ok=True)
    file_path = os.path.join("data", uploaded_file.name)

    with open(file_path, "wb") as f:
        f.write(uploaded_file.read())

    st.success("File uploaded!")

    load_pdf(file_path)
    st.success("Document added to RAG!")

# Voice input
if st.button("🎤 Speak"):
    user_input = listen()
    st.write("You said:", user_input)
else:
    user_input = st.text_input("Type your query:")

# Typing effect
def typewriter(text):
    placeholder = st.empty()
    output = ""
    for char in text:
        output += char
        placeholder.markdown(output)
        time.sleep(0.005)

# Process input
if user_input:
    st.session_state.messages.append({"role": "user", "content": user_input})

    with st.spinner("🤖 Thinking deeply..."):
        response = react_agent(user_input, st.session_state.memory)

    st.session_state.messages.append({"role": "assistant", "content": response})

    # Update memory
    st.session_state.memory += f"\nUser: {user_input}\nAssistant: {response}"

    # Display with animation
    typewriter(response)

    # Voice output
    if voice_output:
        speak(response)