from typing import Protocol


class Completion(Protocol):
    def __call__(self, task: str, content: str) -> str: ...
