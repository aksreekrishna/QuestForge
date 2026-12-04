"""Keep conversations inside a token budget by dropping the oldest turns."""


def estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4)  # rough heuristic: ~4 characters per token


def trim_messages(messages: list[dict[str, str]], budget: int) -> list[dict[str, str]]:
    kept: list[dict[str, str]] = []
    used = 0
    for m in reversed(messages):
        cost = estimate_tokens(m["content"])
        if kept and used + cost > budget:
            break
        kept.append(m)
        used += cost
    kept.reverse()
    while len(kept) > 1 and kept[0]["role"] != "user":  # a conversation must open with a user turn
        kept.pop(0)
    return kept
