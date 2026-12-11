# initialise chatbot
import json
from urllib.request import Request, urlopen

url = "http://localhost:11434/api/chat"

payload = {
    "model": "llama3.2:1b",
    "messages": [
        {
            "role": "user",
            "content": "Explain what an transformer is in two sentences."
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