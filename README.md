# Chatbot

A chat app that talks to a local Llama model through [Ollama](https://ollama.com), with conversation history stored in Cloudflare D1.

## How it fits together

```
Browser  ->  worker/ (Cloudflare Worker, FastAPI, D1)  ->  bridge/ (FastAPI)  ->  Ollama
             serves the UI, stores conversations           127.0.0.1:8000        localhost:11434
```

- **`bridge/`** is a small FastAPI service that wraps Ollama's chat API. It adds the system prompt, streams the model's reply, and generates conversation titles. It uses the `llama3.2:1b` model.
- **`worker/`** is a Python Cloudflare Worker. It serves the chat UI from `worker/public/`, saves conversations and messages to a D1 database, and forwards chat requests to the bridge.

The worker reaches the bridge at `http://127.0.0.1:8000`, so the full app currently runs only in local development.

## Requirements

- [Ollama](https://ollama.com) with the model pulled: `ollama pull llama3.2:1b`
- Python 3.13 and [uv](https://docs.astral.sh/uv/)
- Node.js (for Wrangler)
- A Cloudflare account with a D1 database

## Running locally

Start all three pieces, each in its own terminal.

**1. Ollama**

```sh
ollama serve
```

**2. Bridge**

```sh
cd bridge
uv venv
uv pip install fastapi uvicorn httpx
uv run uvicorn api:app --port 8000
```

A standalone chat page is available at `http://127.0.0.1:8000/ui`.

**3. Worker**

```sh
cd worker
npm install
uv sync
uv run pywrangler dev
```

Wrangler prints a local URL. The chat UI is at `/index.html` on that URL; `/` itself returns a JSON health check.

### Database

`worker/wrangler.jsonc` points at a specific D1 database. To use your own, create one and put its ID in that file, then apply the schema:

```sh
npx wrangler d1 create llama-chatbot-db
npx wrangler d1 migrations apply llama-chatbot-db --remote
```

## Bridge API

| Method | Path | Purpose |
|--------|------|---------|
| `GET` | `/` | Health check |
| `GET` | `/ui` | Standalone chat page |
| `POST` | `/chat` | Streams a reply for a list of messages |
| `POST` | `/generate-title` | Returns a short title for a first message |

## Worker API

| Method | Path | Purpose |
|--------|------|---------|
| `GET` | `/db-check` | Checks the D1 connection |
| `GET` | `/bridge-check` | Checks the bridge is reachable |
| `GET` | `/conversations` | Lists conversations |
| `POST` | `/conversations` | Creates a conversation |
| `POST` | `/conversations/{id}` | Renames a conversation |
| `DELETE` | `/conversations/{id}` | Deletes a conversation |
| `GET` | `/conversations/{id}/messages` | Lists a conversation's messages |
| `POST` | `/chat` | Saves the message, streams the reply, saves the answer |

## Tests

```sh
cd bridge
python -m unittest tests/test_ollama_client.py
```

## Notes

`bridge/main.py` to `bridge/main8.py` are earlier step-by-step versions of the command-line chatbot, kept for reference. The current code is `api.py`, `ollama_client.py` and `prompts.py`.
