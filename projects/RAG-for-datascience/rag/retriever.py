import os

KNOWLEDGE_PATH = "rag/knowledge"


def load_knowledge():
    knowledge_base = []

    for file in os.listdir(KNOWLEDGE_PATH):
        if file.endswith(".txt"):
            with open(os.path.join(KNOWLEDGE_PATH, file), "r") as f:
                content = f.read()
                knowledge_base.append(content)

    return knowledge_base


def retrieve_relevant_knowledge(query):
    knowledge_base = load_knowledge()

    results = []

    for doc in knowledge_base:
        if any(word.lower() in doc.lower() for word in query.split()):
            results.append(doc)

    return "\n\n".join(results)
