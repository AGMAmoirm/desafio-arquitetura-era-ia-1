"""Governança por chave virtual: limite de requisições por janela e orçamento em microdólares.

O orçamento funciona em duas fases:
1. reserve: antes de cada tentativa, reserva o teto possível (entrada estimada + max_tokens de saída)
   e recusa com 402 se o teto não couber. Assim a recusa acontece antes de o pedido chegar ao provider.
2. settle: depois da tentativa, troca a reserva pelo custo real calculado do `usage` devolvido pelo
   provider. Se o provider respondeu erro sem gerar nada, a reserva é devolvida inteira. Se a tentativa
   terminou sem `usage` conhecido (timeout, conexão caída, erro no meio do stream), a reserva fica
   debitada: não dá para saber quanto o provider cobrou, e o lado conservador é não devolver.
"""
import time
from collections import defaultdict, deque

# USD por milhão de tokens (README do provider-fake) = microdólares por token.
PRICES = {
    "gpt-fake-large": (2.50, 10), "gpt-fake-mini": (0.15, 0.60),
    "claude-fake-large": (3, 15), "claude-fake-mini": (0.80, 4)
}
windows = defaultdict(deque)
spent = defaultdict(float)


class Refused(Exception):
    def __init__(self, status, code, message):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def admit(key, policy):
    """Janela móvel de 60 s por chave. Conta pedidos ao gateway, não tentativas."""
    if "rpm" not in policy:
        return
    now = time.monotonic()
    window = windows[key]
    while window and window[0] <= now - 60:
        window.popleft()
    if len(window) >= policy["rpm"]:
        raise Refused(429, "rate_limit_exceeded", "Limite de requisições da chave excedido")
    window.append(now)


def input_tokens(payload):
    """Mesma regra do provider: ceil(caracteres/4) sobre todas as mensagens e o system."""
    text = payload.get("system", "") + "".join(m["content"] for m in payload["messages"])
    return (len(text) + 3) // 4


def cost(model, tokens_in, tokens_out):
    price_in, price_out = PRICES[model]
    return tokens_in * price_in + tokens_out * price_out


def reserve(key, policy, payload):
    """Reserva o teto da tentativa. Devolve o valor reservado (0 para chave sem orçamento)."""
    if "budget" not in policy:
        return 0.0
    ceiling = cost(payload["model"], input_tokens(payload), payload["max_tokens"])
    if spent[key] + ceiling > policy["budget"]:
        raise Refused(402, "budget_exceeded", "Orçamento da chave esgotado")
    spent[key] += ceiling
    return ceiling


def settle(key, reserved, model, usage):
    """Reconcilia a reserva com o uso real. usage=None mantém a reserva (custo desconhecido)."""
    if not reserved or usage is None:
        return
    spent[key] += cost(model, *usage) - reserved


def remaining(key, policy):
    if "budget" not in policy:
        return None
    return max(policy["budget"] - spent[key], 0)
