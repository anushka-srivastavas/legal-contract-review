"""
Model-role config. Code refers to roles ("analyst", "judge", "embed"),
never hardcoded model names, so swapping providers later (DeepSeek API ->
local Ollama, etc.) is a change in this one file, not in the code that uses it.
"""
import os
from openai import OpenAI

DEEPSEEK_BASE_URL = "https://api.deepseek.com"

# Role -> model name actually sent to the API.
MODEL_ROLES = {
    "analyst": "DeepSeek-V4.1-Flash-1214",
    "judge": "DeepSeek-V4.1-Flash-1214",
    "embed": "text-embedding-3-small",
}

_client = None
_embed_client = None


def get_client() -> OpenAI:
    """Returns a cached OpenAI-compatible client pointed at DeepSeek's API.
    Used for the "analyst" and "judge" roles (contract review + chat answers)."""
    global _client
    if _client is None:
        api_key = os.environ.get("DEEPSEEK_API_KEY")
        if not api_key:
            raise RuntimeError("Missing env var DEEPSEEK_API_KEY")
        _client = OpenAI(api_key=api_key, base_url=DEEPSEEK_BASE_URL)
    return _client


def get_embedding_client() -> OpenAI:
    """Returns a cached client pointed at the real OpenAI API (no base_url
    override). Used only for the "embed" role (clause embeddings for the
    RAG chatbot) - a separate API/account from the DeepSeek client above."""
    global _embed_client
    if _embed_client is None:
        api_key = os.environ.get("OPENAI_API_KEY")
        if not api_key:
            raise RuntimeError("Missing env var OPENAI_API_KEY")
        _embed_client = OpenAI(api_key=api_key)
    return _embed_client
