from fastapi import FastAPI
from fastapi.responses import StreamingResponse, FileResponse
from pydantic import BaseModel
from pathlib import Path
from typing import Literal
import os
import secrets
from fastapi import Depends, Header, HTTPException

from ollama_client import stream_llama
from prompts import SYSTEM_PROMPT

app = FastAPI()

BRIDGE_SECRET = os.environ.get("BRIDGE_SECRET","")

def require_secret(x_bridge_secret: str = Header(default="")):
    valid = BRIDGE_SECRET and secrets.compare_digest(
        x_bridge_secret.encode(), BRIDGE_SECRET.encode()
    )
    if not valid:
        raise HTTPException(status_code=401, detail="Invalid bridge secret")

    
BASE_DIR = Path(__file__).resolve().parent

@app.get("/ui")
def home():
    return FileResponse(BASE_DIR / "static" / "index.html")

class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    messages: list[ChatMessage]

class TitleRequest(BaseModel):
    message: str

@app.get("/")
def home():
    return {"status": "Chatbot API is running"}


@app.post("/generate-title", dependencies=[Depends(require_secret)])
async def generate_title_endpoint(request: TitleRequest):
    from ollama_client import generate_title

    title = await generate_title(request.message)

    return {"title": title}



@app.post("/chat", dependencies=[Depends(require_secret)])
def chat(request: ChatRequest):
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
    ]

    messages.extend(
        message.model_dump()
        for message in request.messages
    )

    return StreamingResponse(
        stream_llama(messages),
        media_type="text/plain"
    )