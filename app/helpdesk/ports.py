from collections.abc import AsyncIterator, Awaitable
from typing import Protocol


class Completion(Protocol):
    """Pede a uma capacidade lógica do gateway a resposta completa para o prompt."""

    def __call__(self, capability: str, prompt: str, max_tokens: int) -> str: ...


class Batch(Protocol):
    def __call__(self, capability: str, prompt: str, max_tokens: int) -> Awaitable[str]: ...


class Stream(Protocol):
    def __call__(self, capability: str, prompt: str, max_tokens: int) -> AsyncIterator[str]: ...
