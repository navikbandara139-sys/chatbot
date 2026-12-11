# make responses streaming 
import json
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError

url = "http://localhost:11434/api/chat"

def ask_llama(messages):
    payload = {
        "model": "llama3.2:1b",
        "messages": messages,
        "stream": True
    }   

    request = Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST"
    )

    full_answer = ""

    try: 
        with urlopen(request, timeout= 30) as response:
            for line in response:
                if not line.strip():
                    continue

                chunk = json.loads(line.decode("utf-8"))
                content = chunk.get("message", {}).get("content","")

                if content:
                    print(content, end="", flush=True)
                    full_answer+=content


        print()
        return full_answer if full_answer else None

    except HTTPError:
        print()
        return None
    except URLError:
        print()
        return None
    except TimeoutError:
        print()
        return None
    except json.JSONDecodeError:
        print()
        return None
    except (KeyError, TypeError):
        print()
        return None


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

    print("Llama: ", end="")
    answer = ask_llama(messages)

    if not answer:
        print("Sorry, something went wrong. Please try again.")

        while not answer:

            retry = input("Would you like to retry? (Y/N): ").strip().upper()
            if retry == "Y":
                print("Llama: ", end="")
                answer = ask_llama(messages)

                if not answer:
                    print("Llama: Retry Failed.")

            elif retry == "N":
                print("Llama: Ok, returning to chat")
                break
            else:
                print("Please enter Y or N: ")      

    if not answer:
            continue

    messages.append(
        {
            "role": "assistant",
            "content": answer
        }
    )

    





