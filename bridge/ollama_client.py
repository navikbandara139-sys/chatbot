import json
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
import httpx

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
        method= "POST"
    )

    full_answer = ""

    try:
        with urlopen(request, timeout= 30) as response:
            for line in response:
                if not line.strip():
                    continue

                chunk = json.loads(line.decode("utf-8"))
                content = chunk.get("message", {}).get("content", "")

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


async def stream_llama(messages):
    payload = {
        "model": "llama3.2:1b",
        "messages": messages,
        "stream": True
    }

    try: 
        async with httpx.AsyncClient() as client:
            async with client.stream(
                "POST",
                url,
                json=payload,
                timeout = None,
            ) as response:
                response.raise_for_status()

                async for line in response.aiter_lines():
                    if not line.strip():
                        continue

                    chunk = json.loads(line)
                    content = chunk.get("message",{}).get("content", "")

                    if content:
                        yield content
    except (httpx.HTTPError, json.JSONDecodeError):
        yield "\nSorry, something went wrong while generating the response."


async def generate_title(first_message: str) -> str:
    messages = [
        {
            "role" : "system",
            "content": ( "Generate a short title for a chatbot conversation " 
                        "based on the user's first message. " "Use 3 to 6 words. " 
                        "Return only the title, without quotation marks " 
                        "or explanations."
            ),
        },
        {
            "role": "user",
            "content": first_message,
        },
    ]

    payload = {
        "model": "llama3.2:1b",
        "messages": messages,
        "stream": False,
    }

    async with httpx.AsyncClient() as client:
        response = await client.post(
            url,
            json = payload,
            timeout = 30.0,
        )

        response.raise_for_status()
        data= response.json()

    title = data.get("message", {}).get("content", "").strip()

    title = title.strip("\"'")

    if not title:
        return "New Chat"

    return title[:80].strip()

                        
