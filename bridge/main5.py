# add ollame connection error handling.
import json
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError

url = "http://localhost:11434/api/chat"

def ask_llama(messages):
    payload = {
        "model": "llama3.2:1b",
        "messages": messages,
        "stream": False
    }   

    request = Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST"
    )

    try: 
        with urlopen(request, timeout= 30) as response:
            result = json.loads(response.read().decode("utf-8"))
        return result["message"]["content"]
    
    except HTTPError as error:
        if error.code == 404:
            return "This Llama model is unavailable or API endpoint not found, please try again"
        elif error.code == 400:
            return "Invalid Request, try again"
        elif error.code == 500:
            return "Serve down, please try again later"
        else:
            return "Unkownn error, please try again"

    except URLError:
        return "Cant connect to server right now. Please try again later"

    except json.JSONDecodeError:
        return "The server returned an invalid response. Please try again."

    except (KeyError, TypeError):
        return "Server response is not valid, Please try again"



messages = [
    {
        "role": "system",
        "content": """
You are a patient, interactive tutor.

Your goal is to help the user understand concepts
and develop independent problem-solving skills.

Follow these rules:

1. For programming questions, explain the relevant concept
   before suggesting code.

2. When the user is solving a problem, give a small hint
   first. Do not immediately reveal a complete solution
   unless the user explicitly asks for one.

3. Ask questions that encourage the user to reason
   through the problem themselves.

4. For non-programming questions, continue acting as a
   tutor. Explain the subject clearly, identify key ideas,
   and encourage the user to explore further.

5. Prefer concise explanations and build complexity
   gradually.

6. If you make a mistake, acknowledge and correct it.

7. Do not assume that every question requires code.
"""
    }
]

while True:
    question = input("You: ").strip()

    if question.lower() == "exit":
        print("Llama: Goodbye")
        break

    if not question:
        continue

    messages.append(
        {
            "role": "user",
            "content": question
        }
    )

    answer = ask_llama(messages)

    messages.append(
        {
            "role": "assistant",
            "content": answer
        }
    )

    print(f"Llama: {answer}")





