from __future__ import annotations

from typing import Any, Optional, Protocol


class ProviderAdapter(Protocol):
    def validate_config(self, config: dict[str, Any]) -> tuple[bool, Optional[str]]:
        ...

    def health_check(self, config: dict[str, Any]) -> dict[str, Any]:
        ...

    def list_models(self, config: dict[str, Any]) -> list[dict[str, Any]]:
        ...

    def chat_completion(self, config: dict[str, Any], request: dict[str, Any]) -> dict[str, Any]:
        ...

    def embeddings(self, config: dict[str, Any], request: dict[str, Any]) -> dict[str, Any]:
        ...
