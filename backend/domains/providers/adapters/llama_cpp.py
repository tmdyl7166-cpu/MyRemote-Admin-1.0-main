from __future__ import annotations

import time
from typing import Any

import httpx

from backend.domains.model_runtimes.adapters.llama_cpp_adapter import LlamaCppRuntimeAdapter
from backend.domains.model_runtimes.registry import get_runtime_adapter


class LocalLlamaCppAdapter:
    def validate_config(self, config: dict[str, Any]) -> tuple[bool, str | None]:
        base_url = (config.get("base_url") or "").strip()
        if not base_url or not base_url.startswith("http"):
            return False, "INVALID_BASE_URL"
        return True, None

    def health_check(self, config: dict[str, Any]) -> dict[str, Any]:
        base_url = (config.get("base_url") or "").rstrip("/")
        t0 = time.perf_counter()
        try:
            with httpx.Client(timeout=config.get("connect_timeout_ms", 5000) / 1000.0, trust_env=False) as c:
                r = c.get(f"{base_url}/health")
            latency = int((time.perf_counter() - t0) * 1000)
            if r.status_code == 200:
                return {"status": "HEALTHY", "latency_ms": latency, "error_code": None}
            return {"status": "UNHEALTHY", "latency_ms": latency, "error_code": f"HTTP_{r.status_code}"}
        except Exception as e:
            return {"status": "UNHEALTHY", "latency_ms": int((time.perf_counter() - t0) * 1000), "error_code": "UNREACHABLE", "error_summary": str(e)[:200]}

    def list_models(self, config: dict[str, Any]) -> list[dict[str, Any]]:
        base_url = (config.get("base_url") or "").rstrip("/")
        try:
            with httpx.Client(timeout=10, trust_env=False) as c:
                r = c.get(f"{base_url}/v1/models")
            if r.status_code == 200:
                data = r.json().get("data", [])
                return [{"id": m.get("id")} for m in data]
        except Exception:
            pass
        return []

    def chat_completion(self, config: dict[str, Any], request: dict[str, Any]) -> dict[str, Any]:
        base_url = (config.get("base_url") or "").rstrip("/")
        payload = {
            "model": request.get("model", "local-model"),
            "messages": request.get("messages", []),
            "max_tokens": request.get("max_tokens", 64),
            "temperature": request.get("temperature", 0.2),
            "stream": False,
        }
        t0 = time.perf_counter()
        with httpx.Client(timeout=config.get("timeout_ms", 30000) / 1000.0, trust_env=False) as c:
            r = c.post(f"{base_url}/v1/chat/completions", json=payload)
        latency = int((time.perf_counter() - t0) * 1000)
        if r.status_code != 200:
            raise RuntimeError(f"HTTP_{r.status_code}")
        data = r.json()
        choice = data["choices"][0]
        usage = data.get("usage", {})
        return {
            "content": choice["message"]["content"],
            "prompt_tokens": usage.get("prompt_tokens"),
            "completion_tokens": usage.get("completion_tokens"),
            "total_tokens": usage.get("total_tokens"),
            "latency_ms": latency,
            "finish_reason": choice.get("finish_reason"),
        }

    def embeddings(self, config: dict[str, Any], request: dict[str, Any]) -> dict[str, Any]:
        raise NotImplementedError("embeddings not supported by local adapter")
