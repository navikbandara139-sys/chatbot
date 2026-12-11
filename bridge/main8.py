# start organising the application


from prompts import SYSTEM_PROMPT
from ollama_client import ask_llama


messages = [
    {
        "role": "system",
        "content": SYSTEM_PROMPT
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

    





