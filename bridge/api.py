from fastapi import FastAPI
from fastapi.responses import StreamingResponse, FileResponse
from pydantic import BaseModel
from pathlib import Path
from typing import Literal

from ollama_client import stream_llama
from prompts import SYSTEM_PROMPT

app = FastAPI()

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


@app.post("/generate-title")
async def generate_title_endpoint(request: TitleRequest):
    from ollama_client import generate_title

    title = await generate_title(request.message)

    return {"title": title}




@app.post("/chat")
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