def build_prompt(memories: list, history: list, question: str, query_analysis: dict = None) -> str:
    memory_text = ""
    if memories:
        lines = []
        for i, (score, mem) in enumerate(memories[:5]):
            relevance = f"{score:.0%}" if score <= 1.0 else f"{score:.1f}"
            lines.append(f"[Memory {i+1}] (relevance: {relevance}) {mem.text}")
        memory_text = "\n".join(lines)

    history_text = ""
    if history:
        lines = []
        for msg in history[-6:]:
            role = "User" if msg.role == "user" else "Assistant"
            lines.append(f"{role}: {msg.message}")
        history_text = "\n".join(lines)

    intent_hint = ""
    if query_analysis:
        intents = query_analysis.get("intents", [])
        if "personal_info" in intents:
            intent_hint = "\nThis question is about the user's personal information. Focus on retrieving user-specific memories."
        elif "memory_query" in intents:
            intent_hint = "\nThe user is asking about what you remember. Check your stored memories carefully."
        elif "greeting" in intents and len(intents) == 1:
            intent_hint = "\nThe user is greeting you. Respond warmly."

    prompt = f"""[System]
You are a helpful AI assistant with persistent memory of past conversations.
You remember personal details, preferences, and context shared by the user.
Always use the provided memories and conversation history to give accurate, personalized responses.

[Memory Context]
{memory_text if memory_text else "No relevant memories found for this query."}

[Conversation History]
{history_text if history_text else "This is the start of a new conversation."}{intent_hint}

[Reasoning]
Think step by step:
1. What is the user asking about?
2. Does any memory or history relate to their question?
3. What is the most accurate and helpful answer?

[Answer]
User: {question}

Assistant:"""
    return prompt


def extract_facts_prompt(conversation: str) -> str:
    prompt = f"""Extract important personal facts from this conversation that should be remembered.
Focus on: names, preferences, locations, relationships, important events, user attributes.
Output each fact on a new line, starting with a dash. Be specific and concise.

Conversation:
{conversation}

Facts to remember:"""
    return prompt
