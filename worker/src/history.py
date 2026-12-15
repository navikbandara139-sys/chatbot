def trim_history(messages: list, budget: int) -> list:
    """keep the most recent messages whose combined length fits the budget"""
    kept = []
    used = 0

    #walk backwards from the newest message
    for message in reversed(messages):
        size = len(message["content"])

        #always keep the newest message, even if it is over budget
        if kept and used + size > budget:
            break

        kept.append(message)
        used += size

    kept.reverse()

    # a conversation should not open with a reply to something we dropped
    while kept and kept[0]["role"] == "assistant":
        kept.pop(0)

    return kept