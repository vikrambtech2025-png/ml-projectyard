from typing import List, Optional
from memory.models import Conversation


def build_conversation_text(history: List[Conversation]) -> str:
    lines = []
    for msg in history:
        role = "User" if msg.role == "user" else "Assistant"
        lines.append(f"{role}: {msg.message}")
    return "\n".join(lines)


def summarize_conversation(history: List[Conversation], llm_generate) -> Optional[str]:
    if not history or len(history) < 4:
        return None

    text = build_conversation_text(history[-10:])

    prompt = f"""Summarize this conversation concisely. Include key topics discussed, personal information shared, and any decisions or conclusions reached.

Conversation:
{text}

Summary:"""

    try:
        summary = llm_generate(prompt)
        summary = summary.strip()
        if len(summary) > 20:
            return summary
    except Exception:
        pass
    return None


def extractive_summary(history: List[Conversation], max_turns: int = 4) -> str:
    important_msgs = []
    for msg in list(history)[-10:]:
        text = msg.message
        if any(kw in text.lower() for kw in ["my name", "i am", "i'm", "i live", "i work",
                                              "i like", "i love", "i hate", "important",
                                              "remember", "favorite", "never", "always"]):
            important_msgs.append(msg)

    if len(important_msgs) > max_turns:
        important_msgs = important_msgs[-max_turns:]

    if not important_msgs:
        return ""

    lines = []
    for msg in important_msgs:
        role = "User" if msg.role == "user" else "Assistant"
        lines.append(f"{role}: {msg.message}")
    return "\n".join(lines)
