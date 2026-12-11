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

    # Add the new user message to the model's context.
    messages.append({
        "role": "user",
        "content": data.content,
    })

    # 3. Save the user's message in D1.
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

    # Update the conversation's last activity time.
    await db.prepare(
        """
        UPDATE conversations
        SET updated_at = CURRENT_TIMESTAMP
        WHERE id = ?
        """
    ).bind(data.conversation_id).run()

    # 4. Ask the local FastAPI bridge to generate a reply.
    try:
        async with httpx.AsyncClient(timeout=120.0) as client:
            response = await client.post(
                "http://127.0.0.1:8000/chat",
                json={"messages": messages},
            )

            response.raise_for_status()
            assistant_content = response.text.strip()

    except httpx.HTTPError as error:
        raise HTTPException(
            status_code=502,
            detail=f"Could not generate a Llama response: {error}",
        )

    if not assistant_content:
        raise HTTPException(
            status_code=502,
            detail="Llama returned an empty response",
        )

    # 5. Save the assistant's completed response in D1.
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

    return {
        "conversation_id": data.conversation_id,
        "user_message": {
            "id": user_message_id,
            "role": "user",
            "content": data.content,
        },
        "assistant_message": {
            "id": assistant_message_id,
            "role": "assistant",
            "content": assistant_content,
        },
    }

