import logging
import time
from backend.ingestion.preprocessing import prepare_pages
from backend.ingestion.schemas import ExtractedDocument
from backend.ingestion.providers.native import NativeDocumentParser
from backend.ingestion.providers.gemini import GeminiVisionParser
from backend.ingestion.providers.anthropic import AnthropicVisionParser

logger = logging.getLogger("ingestion")

class FallbackRouter:
    def __init__(self, config: dict, settings):
        self.config = config
        self.settings = settings
        self.native = NativeDocumentParser()

    def parse(self, file_bytes: bytes, filename: str) -> ExtractedDocument:
        started = time.perf_counter()
        native = self.native.parse(file_bytes, filename)
        assets = prepare_pages(file_bytes, filename)
        threshold = float(self.config.get("quality", {}).get("min_confidence", 0.75))
        needs_vision = any(asset.image_bytes for asset in assets) or native.confidence < threshold
        if not needs_vision:
            logger.info("document_extracted", extra={"provider_used": "native",
                "fallback_triggered": False, "overall_confidence": native.confidence,
                "latency_ms": round((time.perf_counter() - started) * 1000)})
            return native

        providers = []
        provider_config = self.config.get("providers", {})
        gemini_cfg = provider_config.get("gemini", {})
        anthropic_cfg = provider_config.get("anthropic", {})
        if self.settings.GEMINI_API_KEY and gemini_cfg.get("enabled", True):
            providers.append(("gemini", lambda: GeminiVisionParser(
                self.settings.GEMINI_API_KEY, gemini_cfg.get("model", "gemini-2.5-flash"))))
        if self.settings.ANTHROPIC_API_KEY and anthropic_cfg.get("enabled", True):
            providers.append(("anthropic", lambda: AnthropicVisionParser(
                self.settings.ANTHROPIC_API_KEY, anthropic_cfg.get("model", "claude-3-5-haiku-latest"))))

        errors = []
        for name, build in providers:
            try:
                parsed = build().parse(file_bytes, filename)
                if parsed.confidence >= threshold and any(p.text or p.tables for p in parsed.pages):
                    parsed.fallback_triggered = True
                    logger.info("document_extracted", extra={"provider_used": name,
                        "fallback_triggered": True, "overall_confidence": parsed.confidence,
                        "latency_ms": round((time.perf_counter() - started) * 1000)})
                    return parsed
                errors.append(name + ": extraction confidence below threshold")
            except Exception as exc:
                errors.append(name + ": " + type(exc).__name__)
                logger.warning("extraction_provider_failed", extra={"provider": name,
                    "error_type": type(exc).__name__})

        if any(p.text or p.tables for p in native.pages):
            native.warnings.extend(errors)
            native.fallback_triggered = bool(providers)
            return native
        raise ValueError("No extraction provider returned usable text. " + "; ".join(errors))
