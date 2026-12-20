"""Contabilidade local em milionésimos de dólar, com reserva antes de cada envio."""
import time
from collections import defaultdict, deque
from fastapi import HTTPException

# USD por milhão de tokens equivale a microdólares por token.
PRICES = {
    "gpt-fake-large": (2.50, 10), "gpt-fake-mini": (0.15, 0.60),
    "claude-fake-large": (3, 15), "claude-fake-mini": (0.80, 4)
}
windows = defaultdict(deque)
spent = defaultdict(float)


def admit(key, policy):
    if "rpm" in policy:
        now = time.monotonic()
        window = windows[key]
        while window and window[0] <= now - 60:
            window.popleft()
        if len(window) >= policy["rpm"]:
            raise HTTPException(429, "rate_limit")
        window.append(now)


def reserve(key, policy, body):
    if "budget" not in policy:
        return
    price_in, price_out = PRICES[body["model"]]
    estimate = (len(body["messages"][0]["content"])+3)//4
    ceiling = estimate*price_in + body["max_tokens"]*price_out
    if spent[key] + ceiling > policy["budget"]:
        raise HTTPException(402, "budget")
    spent[key] += ceiling
