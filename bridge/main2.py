# remove hard code questiona and get user to input question
import json
from urllib.request import Request, urlopen

url = "http://localhost:11434/api/chat"

question = input("You: ").strip()

while question.lower != "exit":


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

    print(result["message"]["content"])

    question = input("You: ").strip

print("Goodbye")