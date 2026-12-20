from utils.data_loader import load_csv, preview_data
from ml.eda import run_eda
from ml.model import train_model
from rag.retriever import retrieve_relevant_knowledge
from utils.llm import call_llm
from cag.memory import store_interaction, retrieve_similar
from utils.agent import run_agent


def main():
    file_path = "data/sample.csv"
    df = load_csv(file_path)

    if df is None:
        print("Failed to load dataset.")
        return

    preview_data(df)

    # 🔥 USER INPUT (dynamic now)
    user_query = input("\n💬 Enter your query: ")

    # 🤖 Agent decides what to do
    task = run_agent(user_query, df)

    # 🔁 Memory check
    cached_response = retrieve_similar(user_query)
    if cached_response:
        print("\n⚡ Retrieved from Memory:")
        print(cached_response)
        return

    response = ""

    # 🎯 Task Routing
    if "EDA" in task:
        run_eda(df)
        response = "EDA completed."

    elif "TRAIN_MODEL" in task:
        model = train_model(df)
        response = "Model trained successfully."

    elif "PREDICT" in task:
        model = train_model(df)
        response = "Prediction logic will be added next step."

    else:
        # 🔍 RAG + LLM fallback
        knowledge = retrieve_relevant_knowledge(user_query)

        prompt = f"""
        You are a data science assistant.

        Dataset Info:
        Columns: {df.columns.tolist()}

        Knowledge:
        {knowledge}

        Question:
        {user_query}
        """

        response = call_llm(prompt)
        print("\n🧠 AI Response:")
        print(response)

    # 💾 Store in memory
    store_interaction(user_query, response)


if __name__ == "__main__":
    main()