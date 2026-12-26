"""Provider-neutral chat completion adapter selected through environment settings."""
from anthropic import Anthropic
from google import genai
from google.genai import types
from openai import OpenAI

from backend.config import settings


def generate_text(system_prompt: str, user_message: str, max_tokens: int = 2048) -> str:
    provider = settings.LLM_PROVIDER
    model = settings.LLM_MODEL
    if provider == "anthropic":
        response = Anthropic(api_key=settings.ANTHROPIC_API_KEY).messages.create(
            model=model, max_tokens=max_tokens, system=system_prompt,
            messages=[{"role": "user", "content": user_message}],
        )
        result = "\n".join(
            block.text for block in response.content
            if getattr(block, "type", None) == "text" and hasattr(block, "text")
        ).strip()
    elif provider == "gemini":
        response = genai.Client(api_key=settings.GEMINI_API_KEY).models.generate_content(
            model=model, contents=user_message,
            config=types.GenerateContentConfig(
                system_instruction=system_prompt, max_output_tokens=max_tokens,
            ),
        )
        result = (response.text or "").strip()
    elif provider == "openai":
        response = OpenAI(api_key=settings.OPENAI_API_KEY).responses.create(
            model=model, instructions=system_prompt, input=user_message,
            max_output_tokens=max_tokens,
        )
        result = (response.output_text or "").strip()
    else:
        raise ValueError(f"Unsupported LLM provider: {provider}")
    if not result:
        raise RuntimeError(f"{provider} returned an empty model response.")
    return result
