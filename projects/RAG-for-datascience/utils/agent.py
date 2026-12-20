from utils.llm import call_llm


def decide_task(user_query):
    prompt = f"""
    You are an AI agent.

    Classify the user request into one of these tasks:
    - EDA
    - TRAIN_MODEL
    - PREDICT
    - DASHBOARD
    - GENERAL

    Only return ONE word from the list.

    Query:
    {user_query}
    """

    response = call_llm(prompt)

    # Clean response
    task = response.strip().split("\n")[0].upper()

    return task


def run_agent(user_query, df):
    task = decide_task(user_query)
    return task