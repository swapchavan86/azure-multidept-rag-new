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
                self.settings.AZURE_DOCUMENT_INTELLIGENCE_MODEL)))

        gemini = self.config.get("gemini", {})
        if self.settings.GEMINI_API_KEY and gemini.get("enabled", True):
            providers.append(("gemini", lambda: GeminiVisionParser(
                self.settings.GEMINI_API_KEY, self.settings.GEMINI_VISION_MODEL)))

        openai = self.config.get("openai", {})
        if self.settings.OPENAI_API_KEY and openai.get("enabled", True):
            providers.append(("openai", lambda: OpenAIVisionParser(
                self.settings.OPENAI_API_KEY, self.settings.OPENAI_VISION_MODEL)))

        anthropic = self.config.get("anthropic", {})
        if self.settings.ANTHROPIC_API_KEY and anthropic.get("enabled", True):
            providers.append(("anthropic", lambda: AnthropicVisionParser(
                self.settings.ANTHROPIC_API_KEY, self.settings.ANTHROPIC_VISION_MODEL)))
        return providers
