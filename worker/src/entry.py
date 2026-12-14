import logging
import uuid
import httpx
from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel
from workers import WorkerEntrypoint, asgi
from fastapi.responses import Response, StreamingResponse   
from typing import Literal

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

@app.get("/ai-check")
async def ai_check(request: Request):
    env = request.scope["env"]

    result = await env.AI.run(
        env.AI_MODEL,
        {
            "messages":[
                {"role": "user", "content": "Say hello in five words."},
            ],
            "max_tokens": 50,
        },
    )
    return {"type": str(type(result)), "result": str(result)}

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
        SELECT id, role, content, created_at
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
        try:
            async with httpx.AsyncClient(timeout=35.0) as title_client:
                title_response = await title_client.post(
                    bridge_url(request, "/generate-title"),
                    headers=bridge_headers(request),
                    json={"message": data.content},
                )

                title_response.raise_for_status()
                title = title_response.json().get("title", "").strip()

            if title and title != "New Chat":
                await db.prepare(
                    """
                    UPDATE conversations
                    SET title = ?
                    WHERE id = ?
                    """
                ).bind(title[:80], data.conversation_id).run()

        except (httpx.HTTPError, ValueError):
            logger.exception("Could not generate conversaiton title")
    
    
    
    
    # 4. Open a streaming connection to the FastAPI bridge.
    client = httpx.AsyncClient(timeout=120.0)

    try:
        bridge_request = client.build_request(
            "POST",
            bridge_url(request, "/chat"),
            headers=bridge_headers(request),
            json={"messages": messages},
        )

        bridge_response = await client.send(
            bridge_request,
            stream=True,
        )

        bridge_response.raise_for_status()

    except httpx.HTTPError as error:
        await client.aclose()

        raise HTTPException(
            status_code=502,
            detail=f"Could not generate a Llama response: {error}",
        )

    # 5. Forward chunks to the browser and collect the full answer.
    async def generate_response():
        assistant_content = ""
        completed = False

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
                    (id, conversation_id, role, content)
                VALUES (?, ?, ?, ?)
                """
            ).bind(
                assistant_message_id,
                data.conversation_id,
                "assistant",
                assistant_content,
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