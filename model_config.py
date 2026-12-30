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
    "analyst": "deepseek-flash",
    "judge": "deepseek-flash",
    # "embed": filled in when we build the RAG chatbot step
}

_client = None


def get_client() -> OpenAI:
    """Returns a cached OpenAI-compatible client pointed at DeepSeek's API."""
    global _client
    if _client is None:
        api_key = os.environ.get("DEEPSEEK_API_KEY")
        if not api_key:
            raise RuntimeError("Missing env var DEEPSEEK_API_KEY")
        _client = OpenAI(api_key=api_key, base_url=DEEPSEEK_BASE_URL)
    return _client
