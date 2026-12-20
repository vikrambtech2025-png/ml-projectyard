from rag import retrieve
from llm import call_llm
from tools import get_time, web_search

def react_agent(query, memory):

    context = retrieve(query)

    prompt = f"""
    You are an advanced AI assistant using ReAct reasoning.

    You can:
    - search (web search)
    - time (current time)
    - rag (document context)

    Follow this format:

    Thought: think
    Action: search / time / rag / none
    Action Input: input
    Observation: result

    (Repeat max 3 times)

    Final Answer: give final answer

    Context: {context}
    Memory: {memory}
    Query: {query}
    """

    response = call_llm(prompt)

    return response