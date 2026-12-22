from backend.ingestion.providers.gemini import GeminiVisionParser
from backend.ingestion.providers.anthropic import AnthropicVisionParser

class ParserFactory:
    """Build configured vision providers without creating clients until needed."""
    def __init__(self, config: dict, settings):
        self.config = config.get("providers", {})
        self.settings = settings

    def available(self):
        providers = []
        gemini = self.config.get("gemini", {})
        anthropic = self.config.get("anthropic", {})
        if self.settings.GEMINI_API_KEY and gemini.get("enabled", True):
            providers.append(("gemini", lambda: GeminiVisionParser(
                self.settings.GEMINI_API_KEY, gemini.get("model", "gemini-3.1-flash-lite"))))
        if self.settings.ANTHROPIC_API_KEY and anthropic.get("enabled", True):
            providers.append(("anthropic", lambda: AnthropicVisionParser(
                self.settings.ANTHROPIC_API_KEY, anthropic.get("model", "claude-haiku-5-5"))))
        return providers
