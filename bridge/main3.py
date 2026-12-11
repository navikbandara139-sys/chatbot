# improve main2.py by defining reuasble functions
import json
from urllib.request import Request, urlopen

url = "http://localhost:11434/api/chat"

def ask_llama(question):
    payload = {
        "model": "llama3.2:1b",
        "messages": [
            {
                "role": "user",
                "content": question
            }
        ],
        "stream": False
    }   

    request = Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST"
    )

    with urlopen(request) as response:
        result = json.loads(response.read().decode("utf-8"))

    return result["message"]["content"]

while True:
    question = input("You: ").strip()

    if question.lower() == "exit":
        print("Llama: Goodbye")
        break

    answer = ask_llama(question)
    print(f"Llama: {answer}")




