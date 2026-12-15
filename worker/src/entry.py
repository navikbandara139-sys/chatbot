import logging
import uuid
import httpx
from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel
from workers import WorkerEntrypoint, asgi
from fastapi.responses import Response, StreamingResponse   
from typing import Literal
from prompts import SYSTEM_PROMPT, TITLE_PROMPT
from history import trim_history

logger = logging.getLogger(__name__)
app = FastAPI()


class CreateConversation(BaseModel):
    title: str = "New chat"

class CreateMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str

class ChatRequest(BaseModel):
    conversation_id: str
    content: str

class UpdateConversationTitle(BaseModel):
    title: str

def get_db(request: Request):
    return request.app.state.db

def bridge_url(request: Request, path:str) -> str:
    env = request.scope["env"]
    return env.BRIDGE_URL.strip().rstrip("/") + path

def bridge_headers(request: Request) -> dict:
    env = request.scope["env"]
    return {"X-Bridge-Secret": env.BRIDGE_SECRET}

async def ask_workers_ai(
    request: Request, 
    messages: list,
    max_tokens: int = 1024,
) -> tuple[str, float]:
    env = request.scope["env"]

    result = await env.AI.run(
        env.AI_MODEL,
        {"messages": messages, "max_tokens": max_tokens},
    )

    text = result["choices"][0]["message"]["content"] or ""
    neurons = result["usage"]["neurons"]

    return text, neurons


async def neurons_used_today(db) -> float:
    result = await db.prepare(
        "SELECT neurons FROM ai_usage WHERE day = date('now')"
    ).run()

    if not result.results:
        return 0.0

    return float(result.results[0]["neurons"])

async def record_neurons(db, neurons:float):
    await db.prepare(
        """
        INSERT INTO ai_usage (day, neurons, requests)
        VALUES (date('now'), ?, 1)
        ON CONFLICT(day) DO UPDATE SET
            neurons = neurons + excluded.neurons,
            requests = requests + 1
        """
    ).bind(neurons).run()

async def generate_title(request: Request, db, first_message: str) -> str:
    # try local model via the bridge
    try:
        async with httpx.AsyncClient(timeout=35.0) as client:
            response = await client.post(
                bridge_url(request, "/generate-title"),
                headers= bridge_headers(request),
                json={"message": first_message},
            )

            response.raise_for_status()
            return response.json().get("title", "").strip()

    except Exception:
        logger.exception("Bridge title failed, trying workers AI")

    # faalback to workers AI (within daily limit)
    env = request.scope["env"]

    if await neurons_used_today(db) >= float(env.AI_DAILY_NEURON_LIMIT):
        return ""

    try:
        text, neurons = await ask_workers_ai(
            request,
            [
                {"role": "system", "content": TITLE_PROMPT},
                {"role": "user", "content": first_message[:500]}
            ],
            max_tokens=20,
        )

    except Exception:
        logger.exception("workers AI title failed")
        return ""

    await record_neurons(db, neurons)
    return text.strip().strip("\"'")

@app.get("/health")
async def root():
    return {"message": "Chatbot API is running"}


@app.get("/db-check")
async def db_check(request: Request):
    db = get_db(request)

    await db.prepare(
        "SELECT COUNT(*) FROM conversations"
    ).run()

    return {"database": "connected"}

@app.get("/bridge-check")
async def bridge_check(request: Request):
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            response= await client.get(
                bridge_url(request, "/"),
                headers=bridge_headers(request)
            )
        return {
            "bridge_status" : response.status_code,
            "bridge_response": response.json(),
        }
    except Exception as error:
        raise HTTPException(
            status_code = 502,
            detail= f"Could not reach local Llama bridge: {error}",
        )

# @app.get("/ai-check") comment out to prevent looping this since its public and waste daily allowance
# async def ai_check(request: Request):
#     text, neurons = await ask_workers_ai(
#         request,
#         [
#             {"role": "system", "content": SYSTEM_PROMPT},
#             {"role": "user", "content": "what is a variable in Python?"},
#         ],
#     )

#     return {"text": text, "neurons": neurons}


@app.post("/conversations")
async def create_conversation(
    data: CreateConversation,
    request: Request,
):
    db = get_db(request)
    conversation_id = str(uuid.uuid4())

    await db.prepare(
        """
        INSERT INTO conversations (id, title)
        VALUES (?, ?)
        """
    ).bind(conversation_id, data.title).run()

    return {
        "id": conversation_id,
        "title": data.title,
    }



@app.get("/conversations")
async def list_conversations(request: Request):
    db = get_db(request)

    result = await db.prepare(
        """
        SELECT id, title, created_at, updated_at
        FROM conversations
        ORDER BY updated_at DESC
        """
    ).run()

    return result.results


@app.delete("/conversations/{conversation_id}")
async def delete_conversation(conversation_id:str, request:Request):
    db = get_db(request)

    await db.prepare(
        """
        DELETE FROM conversations
        WHERE id = ?
        """
    ).bind(conversation_id).run()

@app.get("/conversations/{conversation_id}/messages")
async def get_conversation_messages(
    conversation_id: str,
    request: Request,
):
    db = get_db(request)

    # 1. Check that the conversation exists.
    conversation = await db.prepare(
        "SELECT id FROM conversations WHERE id = ?"
    ).bind(conversation_id).run()

    if not conversation.results:
        raise HTTPException(
            status_code=404,
            detail="Conversation not found",
        )

    # 2. Retrieve its messages in chronological order.
    result = await db.prepare(
        """
        SELECT id, role, content, created_at, source
        FROM messages
        WHERE conversation_id = ?
        ORDER BY created_at ASC, rowid ASC
        """
    ).bind(conversation_id).run()

    return result.results

@app.post("/conversations/{conversation_id}")
async def update_conversation_title(
    conversation_id : str,
    data : UpdateConversationTitle,
    request: Request,
):
    db = get_db(request)

    result = await db.prepare(
        """
        UPDATE conversations
        SET title = ?, updated_at = CURRENT_TIMESTAMP
        WHERE id = ?
        """
    ).bind(data.title,conversation_id).run()

    return {"message": "Conversation title updated"}


@app.post("/chat")
async def chat(data: ChatRequest, request: Request):
    db = get_db(request)

    # 1. Check that the conversation exists.
    conversation = await db.prepare(
        "SELECT id FROM conversations WHERE id = ?"
    ).bind(data.conversation_id).run()

    if not conversation.results:
        raise HTTPException(
            status_code=404,
            detail="Conversation not found",
        )

    # 2. Load the existing conversation history.
    result = await db.prepare(
        """
        SELECT role, content
        FROM messages
        WHERE conversation_id = ?
        ORDER BY created_at ASC, rowid ASC
        """
    ).bind(data.conversation_id).run()

    messages = [
        {"role": row["role"], "content": row["content"]}
        for row in result.results
    ]

    # check if any message exist, if no, then generate title from first message
    is_first_message = not any(
        message["role"] == "user"
        for message in messages
    )


    # Add the new user message to the model's context.
    messages.append({
        "role": "user",
        "content": data.content,
    })

    # 3. Save the user's message in D1 immediately.
    user_message_id = str(uuid.uuid4())

    await db.prepare(
        """
        INSERT INTO messages
            (id, conversation_id, role, content)
        VALUES (?, ?, ?, ?)
        """
    ).bind(
        user_message_id,
        data.conversation_id,
        "user",
        data.content,
    ).run()

    await db.prepare(
        """
        UPDATE conversations
        SET updated_at = CURRENT_TIMESTAMP
        WHERE id = ?
        """
    ).bind(data.conversation_id).run()

    # generate title from first message
    if is_first_message:
        title = await generate_title(request, db, data.content)

        if title and title != "New Chat":
            await db.prepare(
                """
                UPDATE conversations
                SET title = ?
                WHERE id = ?
                """
            ).bind(title[:80], data.conversation_id).run()



    
    
    
    # the worker owns the system prompt and sends it to which ever model answers
    env = request.scope["env"]
    recent_messages = trim_history(messages, int(env.HISTORY_CHAR_BUDGET))
    model_messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        *recent_messages,
    ]
    
    # 4. try the local model first through the bridge
    client = httpx.AsyncClient(timeout=120.0)
    bridge_response = None
    fallback_text = ""

    try:
        bridge_request = client.build_request(
            "POST",
            bridge_url(request, "/chat"),
            headers=bridge_headers(request),
            json={"messages": model_messages},
        )

        bridge_response = await client.send(
            bridge_request,
            stream=True,
        )

        bridge_response.raise_for_status()

    except Exception:
        logger.exception("Bridge unavailable, falling back to workers AI")

        if bridge_response is not None:
            await bridge_response.aclose()
            bridge_response = None

        await client.aclose()

    #4b If the bridge did not answer, ask workers AI instead
    if bridge_response is None:
        env = request.scope["env"]
        limit = float(env.AI_DAILY_NEURON_LIMIT)

        if await neurons_used_today(db) >= limit:
            raise HTTPException(
                status_code=429,
                detail=(
                    "The local model is offline and todays free cloud "
                    "allowance is used up. Try again after midnight UTC"
                ),
            )
        try:
            fallback_text, fallback_neurons = await ask_workers_ai(
                request, model_messages
            )
        except Exception:
            logger.exception("Workers AI fallback failed")

            raise HTTPException(
                status_code=503,
                detail= "The local model is offline and the cloud model could not answer",
            )

        await record_neurons(db, fallback_neurons)

    source = "cloud" if bridge_response is None else "local"
    # 5. Forward chunks to the browser and collect the full answer.
    async def generate_response():
        assistant_content = ""
        completed = False


        if bridge_response is None:
            #workers AI is answered: send the whole reply at once
            assistant_content = fallback_text
            yield fallback_text
            completed = True
        else:

            try:
                async for chunk in bridge_response.aiter_text():
                    if chunk:
                        assistant_content += chunk
                        yield chunk

                completed = True

            except Exception:
                logger.exception("Error while streaming the Llama response")
                raise

            finally:
                await bridge_response.aclose()
                await client.aclose()

        # 6. Save the assistant response only after streaming completes.
        if completed and assistant_content.strip():
            assistant_message_id = str(uuid.uuid4())

            await db.prepare(
                """
                INSERT INTO messages
                    (id, conversation_id, role, content, source)
                VALUES (?, ?, ?, ?, ?)
                """
            ).bind(
                assistant_message_id,
                data.conversation_id,
                "assistant",
                assistant_content,
                source,
            ).run()

            await db.prepare(
                """
                UPDATE conversations
                SET updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """
            ).bind(data.conversation_id).run()

    # Return a stream of plain text instead of a JSON object.
    return StreamingResponse(
        generate_response(),
        media_type="text/plain; charset=utf-8",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Content-Encoding": "identity",
            "X-Model-Source": source,
        },
    )
    




@app.get("/{path:path}")
async def frontend(path: str, request: Request):
    env = request.scope["env"]

    asset_url = f"https://assets.local/{path}"
    response= await env.ASSETS.fetch(asset_url)
    body = await response.bytes()

    return Response(
        content = body,
        status_code = response.status,
        headers=response.headers,
    )
class Default(WorkerEntrypoint):
    async def fetch(self, request):
        app.state.db = self.env.llama_chatbot_db
        return await asgi.fetch(app, request, self.env)