import os
os.environ["TOKENIZERS_PARALLELISM"] = "false"
os.environ["OMP_NUM_THREADS"] = "1"
os.environ["HF_HUB_DISABLE_SYMLINKS"] = "1"

import sys
import traceback
import streamlit as st
from memory.database import init_db
from memory.manager import MemoryManager
from memory.embeddings import ensure_loaded
from memory.consolidator import MemoryConsolidator
from llm.prompt import build_prompt, extract_facts_prompt
from llm.provider import LLMProvider
from llm.query import QueryAnalyzer
from llm.summarizer import summarize_conversation, extractive_summary
from config import Config

init_db()

with st.spinner("Loading AI model..."):
    try:
        ensure_loaded()
    except Exception as e:
        st.error(f"Failed to load embedding model: {e}")
        st.stop()

st.set_page_config(
    page_title="MAG Assistant",
    page_icon="🧠",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown("""
<style>
    .stApp { background: #0a0a0f; }
    .stApp > header { background: #101018; border-bottom: 1px solid #1e1e2e; }
    section[data-testid="stSidebar"] { background: #101018; border-right: 1px solid #1e1e2e; }
    section[data-testid="stSidebar"] > div { padding: 1.5rem 1rem; }
    section[data-testid="stSidebar"] hr { border-color: #1e1e2e; margin: 1rem 0; }
    .stSidebar .stMarkdown p { font-size: 0.75rem; text-transform: uppercase; letter-spacing: 0.5px; color: #555570; font-weight: 600; margin-bottom: 0.25rem; }
    .stTextInput > div > div, .stSelectbox > div > div, .stSlider > div { background: #0e0e16 !important; border-color: #1e1e2e !important; border-radius: 8px; }
    .stTextInput input, .stSelectbox select { color: #e8e8ed !important; font-size: 0.85rem; }
    .stTextInput input:focus, .stSelectbox select:focus { border-color: #00c896 !important; box-shadow: 0 0 0 2px rgba(0,200,150,0.15) !important; }
    .stSlider div[data-testid="stThumbValue"] { color: #00c896 !important; font-weight: 600; }
    .stSlider div[role="slider"] { background: #00c896 !important; }
    .stButton > button { background: #00c896 !important; color: #000 !important; border: none !important; border-radius: 8px !important; font-weight: 600 !important; font-size: 0.85rem !important; padding: 0.4rem 1.2rem !important; transition: all 0.2s !important; }
    .stButton > button:hover { background: #00b386 !important; }
    div[data-testid="stChatMessage"] { border: none !important; margin-bottom: 0.5rem; }
    div[data-testid="stChatMessage"] > div:first-child { padding: 0.75rem 1rem !important; border-radius: 16px !important; }
    .stChatFadeIn { animation: none !important; }
    div[data-testid="stChatInput"] { background: #0e0e16 !important; border: 1px solid #1e1e2e !important; border-radius: 12px !important; padding: 0.25rem 0.25rem 0.25rem 1rem !important; }
    div[data-testid="stChatInput"]:focus-within { border-color: #00c896 !important; box-shadow: 0 0 0 3px rgba(0,200,150,0.1) !important; }
    div[data-testid="stChatInput"] input { color: #e8e8ed !important; font-size: 0.9rem; }
    div[data-testid="stChatInput"] button { background: #00c896 !important; border-radius: 8px !important; color: #000 !important; }
    .memory-caption { font-size: 0.7rem; color: #00c896; margin-top: 0.5rem; padding-top: 0.5rem; border-top: 1px solid #1e1e2e; }
    .streamlit-expanderHeader { background: #141420 !important; border: 1px solid #1e1e2e !important; border-radius: 8px !important; color: #8888a0 !important; font-size: 0.8rem !important; font-weight: 600 !important; }
    .streamlit-expanderContent { border: 1px solid #1e1e2e !important; border-top: none !important; border-radius: 0 0 8px 8px !important; background: #0e0e16 !important; }
    .memory-card { background: #141420; border: 1px solid #1e1e2e; border-radius: 8px; padding: 0.6rem 0.8rem; margin-bottom: 0.4rem; font-size: 0.8rem; color: #8888a0; transition: border-color 0.2s; }
    .memory-card:hover { border-color: #00c896; }
    .memory-card .badge { display: inline-block; font-size: 0.65rem; padding: 0.1rem 0.5rem; border-radius: 8px; background: rgba(0,200,150,0.12); color: #00c896; font-weight: 500; margin-top: 0.25rem; }
    .memory-card .badge.medium { background: rgba(255,183,77,0.12); color: #ffb74d; }
    .memory-card .badge.low { background: rgba(85,85,112,0.12); color: #555570; }
    .memory-card .time { font-size: 0.65rem; color: #555570; margin-left: 0.5rem; }
    .welcome { text-align: center; padding: 4rem 2rem; color: #555570; }
    .welcome h2 { color: #8888a0; font-size: 1.3rem; margin-bottom: 0.5rem; font-weight: 600; }
    .welcome p { font-size: 0.9rem; }
    .status-ok { color: #00c896; font-weight: 600; }
    .status-err { color: #ef4444; font-weight: 600; }
    ::-webkit-scrollbar { width: 5px; }
    ::-webkit-scrollbar-track { background: transparent; }
    ::-webkit-scrollbar-thumb { background: #1e1e2e; border-radius: 3px; }
    ::-webkit-scrollbar-thumb:hover { background: #2a2a3e; }
</style>
""", unsafe_allow_html=True)

# ===== Session State =====
if "messages" not in st.session_state:
    st.session_state.messages = []
if "user_id" not in st.session_state:
    st.session_state.user_id = None
if "llm" not in st.session_state:
    st.session_state.llm = LLMProvider()
if "provider" not in st.session_state:
    st.session_state.provider = Config.LLM_PROVIDER
if "model_name" not in st.session_state:
    st.session_state.model_name = Config.MODEL
if "username" not in st.session_state:
    st.session_state.username = "default_user"

# ===== Sidebar =====
with st.sidebar:
    st.markdown("""
    <div style="display:flex;align-items:center;gap:10px;margin-bottom:0.5rem">
        <svg width="28" height="28" viewBox="0 0 32 32" fill="none">
            <circle cx="16" cy="16" r="14" stroke="#00c896" stroke-width="2"/>
            <path d="M10 16l4 4 8-8" stroke="#00c896" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/>
        </svg>
        <div>
            <div style="font-size:1.3rem;font-weight:800;color:#00c896;letter-spacing:-0.5px">MAG</div>
            <div style="font-size:0.6rem;color:#555570;text-transform:uppercase;letter-spacing:1px">Memory-Augmented</div>
        </div>
    </div>
    """, unsafe_allow_html=True)

    st.markdown("---")

    username = st.text_input("Username", value=st.session_state.get("username", "default_user"), key="username")

    provider = st.selectbox(
        "Provider",
        ["ollama", "openai", "gemini"],
        index=["ollama", "openai", "gemini"].index(st.session_state.provider),
        key="provider_sel",
    )
    model_name = st.text_input("Model", value=st.session_state.model_name, key="model_input")

    conn_ok, conn_msg = st.session_state.llm.test_connection()
    status_class = "status-ok" if conn_ok else "status-err"
    st.markdown(f"<div class='{status_class}' style='font-size:0.8rem;padding:0.25rem 0'>{'●' if conn_ok else '○'} {conn_msg}</div>", unsafe_allow_html=True)

    if provider == "ollama" and conn_ok:
        available = st.session_state.llm.list_ollama_models()
        if available:
            st.caption(f"Available models: {', '.join(available)}")

    if st.button("Test Connection", use_container_width=True):
        ok, msg = st.session_state.llm.test_connection()
        if ok:
            st.success(f"Connected: {msg}")
        else:
            st.error(f"Failed: {msg}")

    threshold = st.slider("Importance Threshold", 0.0, 1.0, Config.MEMORY_IMPORTANCE_THRESHOLD, 0.05)
    top_k = st.slider("Memory Retrieval Count", 1, 15, Config.TOP_K_MEMORIES, 1)

    col1, col2 = st.columns(2)
    with col1:
        if st.button("New Chat", use_container_width=True):
            st.session_state.messages = []
            st.rerun()
    with col2:
        if st.button("Consolidate", use_container_width=True):
            with st.spinner("Consolidating memories..."):
                mgr_c = MemoryManager()
                try:
                    user = mgr_c.get_or_create_user(st.session_state.username)
                    consolidator = MemoryConsolidator()
                    result = consolidator.consolidate(user.id)
                    consolidator.close()
                    st.success(f"Merged {result['duplicates_removed']}, pruned {result['low_importance_pruned']}")
                    mgr_c.close()
                    st.rerun()
                except Exception as e:
                    st.error(f"Consolidation failed: {e}")
                finally:
                    mgr_c.close()

    st.markdown("---")

    with st.expander("Recent Memories", expanded=False):
        memories_placeholder = st.empty()

    with st.expander("Important Memories", expanded=False):
        important_placeholder = st.empty()

    mem_count_placeholder = st.empty()

# ===== Apply sidebar settings to LLM provider =====
if provider != st.session_state.provider or model_name != st.session_state.model_name:
    st.session_state.provider = provider
    st.session_state.model_name = model_name
    st.session_state.llm.reconfigure(provider, model_name)

# ===== Main Chat =====
chat_container = st.container()

with chat_container:
    if not st.session_state.messages:
        st.markdown("""
        <div class="welcome">
            <h2>Memory-Augmented Generation</h2>
            <p>I remember our conversations. Ask me anything and I'll recall what matters.</p>
        </div>
        """, unsafe_allow_html=True)

    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            caption = ""
            if msg.get("intent") and msg["intent"] != "general":
                caption += f"🎯 {msg['intent']}"
            if msg.get("sentiment") and msg["sentiment"] != "neutral":
                emoji = "😊" if msg.get("sentiment") == "positive" else "😟"
                caption += f" {emoji}"
            if msg.get("memories"):
                if caption:
                    caption += " · "
                caption += f"🧠 {msg['memories']} memory(s)"
            if caption:
                st.markdown(
                    f'<div class="memory-caption">{caption}</div>',
                    unsafe_allow_html=True,
                )


def render_memories():
    if st.session_state.user_id is None:
        return

    mgr = MemoryManager()
    try:
        recent = mgr.get_recent_memories(st.session_state.user_id)
        important = mgr.get_important_memories(st.session_state.user_id)

        total = len(recent) + len(important)
        mem_count_placeholder.markdown(
            f"<div style='font-size:0.75rem;color:#555570;text-align:center;padding:0.5rem'>"
            f"{total} memory{'ies' if total != 1 else 'y'} stored</div>",
            unsafe_allow_html=True,
        )

        def render_list(memories, container):
            if not memories:
                container.markdown(
                    "<div style='font-size:0.8rem;color:#555570;font-style:italic;padding:0.5rem'>"
                    "No memories yet</div>",
                    unsafe_allow_html=True,
                )
                return
            items = ""
            for m in memories[:5]:
                imp_class = "high" if m.importance >= 0.8 else ("medium" if m.importance >= 0.5 else "low")
                pct = f"{m.importance * 100:.0f}%"
                time_str = m.created_at.strftime("%b %d") if m.created_at else ""
                items += (
                    f'<div class="memory-card">'
                    f'<div>{m.text[:80]}{"..." if len(m.text) > 80 else ""}</div>'
                    f'<span class="badge {imp_class}">{pct}</span>'
                    f'<span class="time">{time_str}</span>'
                    f'</div>'
                )
            container.markdown(items, unsafe_allow_html=True)

        render_list(recent, memories_placeholder)
        render_list(important, important_placeholder)

    finally:
        mgr.close()


render_memories()

# ===== Chat Input =====
if prompt := st.chat_input("Type your message..."):
    mgr = MemoryManager()
    try:
        user = mgr.get_or_create_user(st.session_state.username)
        st.session_state.user_id = user.id

        analysis = QueryAnalyzer.analyze(prompt)
        intent_str = ", ".join(analysis["intents"]) if analysis["intents"] else "general"
        sentiment = analysis.get("sentiment", {})

        st.session_state.messages.append({
            "role": "user", "content": prompt, "memories": 0,
            "intent": intent_str, "sentiment": sentiment.get("label", "neutral"),
        })
        with st.chat_message("user"):
            st.markdown(prompt)

        memories = mgr.retrieve_memories(prompt, user.id, k=top_k, expanded_query=analysis["expanded_query"])
        history = mgr.get_conversation_history(user.id)

        if len(history) > 5:
            summary = extractive_summary(history)
        else:
            summary = ""

        full_prompt = build_prompt(memories, history, prompt, query_analysis=analysis)

        with st.chat_message("assistant"):
            try:
                placeholder = st.empty()
                collected = ""
                for token in st.session_state.llm.generate_stream(full_prompt):
                    collected += token
                    placeholder.markdown(collected + "▌")
                placeholder.markdown(collected)
                full_response = collected
            except Exception as e:
                full_response = f"Error: {e}"
                st.error(f"LLM call failed: {e}")
                st.markdown(f"<details style='background:#141420;padding:1rem;border-radius:8px;font-size:0.8rem;color:#888'>"
                            f"<pre>{traceback.format_exc()}</pre></details>", unsafe_allow_html=True)

        memories_used = len(memories)

        mgr.add_conversation(user.id, "user", prompt)
        mgr.add_conversation(user.id, "assistant", full_response)

        if not full_response.startswith("Error:"):
            try:
                fact_prompt_text = extract_facts_prompt(f"User: {prompt}\nAssistant: {full_response}")
                facts_text = st.session_state.llm.generate(fact_prompt_text)
                for line in facts_text.strip().split("\n"):
                    line = line.strip().strip("- ").strip()
                    if line and len(line) > 10:
                        mgr.save_memory(user.id, line)
            except Exception:
                pass

            mgr.save_memory(user.id, prompt)
            mgr.save_memory(user.id, full_response)

        st.session_state.messages.append({
            "role": "assistant",
            "content": full_response,
            "memories": memories_used,
            "intent": intent_str,
            "sentiment": sentiment.get("label", "neutral"),
        })

        render_memories()
    except Exception as e:
        st.error(f"Error: {e}")
        st.markdown(f"<details style='background:#141420;padding:1rem;border-radius:8px;font-size:0.8rem;color:#888'>"
                    f"<pre>{traceback.format_exc()}</pre></details>", unsafe_allow_html=True)
    finally:
        mgr.close()
