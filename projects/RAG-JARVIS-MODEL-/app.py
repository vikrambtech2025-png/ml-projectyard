from agent import agent_decision
from voice import speak, listen

def main():
    while True:
        query = listen()
        print("User:", query)

        if "exit" in query:
            break

        response = agent_decision(query)

        print("Jarvis:", response)
        speak(response)

if __name__ == "__main__":
    main()