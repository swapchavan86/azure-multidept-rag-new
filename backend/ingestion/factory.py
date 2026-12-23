from backend.ingestion.providers.azure_document_intelligence import AzureDocumentIntelligenceParser
from backend.ingestion.providers.gemini import GeminiVisionParser
from backend.ingestion.providers.openai import OpenAIVisionParser
from backend.ingestion.providers.anthropic import AnthropicVisionParser

class ParserFactory:
    """Build configured extraction providers without creating clients until needed."""
    def __init__(self, config: dict, settings):
        self.config = config.get("providers", {})
        self.settings = settings

    def available(self):
        providers = []
        azure = self.config.get("azure_document_intelligence", {})
        if (self.settings.AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT
                and self.settings.AZURE_DOCUMENT_INTELLIGENCE_KEY
                and azure.get("enabled", True)):
            providers.append(("azure_document_intelligence", lambda: AzureDocumentIntelligenceParser(
                self.settings.AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT,
                self.settings.AZURE_DOCUMENT_INTELLIGENCE_KEY,
                azure.get("model", "prebuilt-layout"))))

        gemini = self.config.get("gemini", {})
        if self.settings.GEMINI_API_KEY and gemini.get("enabled", True):
            providers.append(("gemini", lambda: GeminiVisionParser(
                self.settings.GEMINI_API_KEY, gemini.get("model", "gemini-3.1-flash-lite"))))

        openai = self.config.get("openai", {})
        if self.settings.OPENAI_API_KEY and openai.get("enabled", True):
            providers.append(("openai", lambda: OpenAIVisionParser(
                self.settings.OPENAI_API_KEY, openai.get("model", "gpt-6.1-terra"))))

        anthropic = self.config.get("anthropic", {})
        if self.settings.ANTHROPIC_API_KEY and anthropic.get("enabled", True):
            providers.append(("anthropic", lambda: AnthropicVisionParser(
                self.settings.ANTHROPIC_API_KEY, anthropic.get("model", "claude-haiku-5-5"))))
        return providers
