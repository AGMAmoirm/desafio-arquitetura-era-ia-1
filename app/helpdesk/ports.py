from collections.abc import AsyncIterator, Awaitable
from typing import Protocol


class Completion(Protocol):
    def __call__(self, task: str, content: str) -> str: ...

class Batch(Protocol):
    def __call__(self, content: str) -> Awaitable[str]: ...


class Stream(Protocol):
    def __call__(self, text: str) -> AsyncIterator[str]: ...
