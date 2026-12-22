import logging
import time
from backend.ingestion.preprocessing import prepare_pages
from backend.ingestion.schemas import ExtractedDocument
from backend.ingestion.providers.native import NativeDocumentParser
from backend.ingestion.factory import ParserFactory

logger = logging.getLogger("ingestion")

class FallbackRouter:
    def __init__(self, config: dict, settings):
        self.config = config
        self.native = NativeDocumentParser()
        self.factory = ParserFactory(config, settings)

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

        providers = self.factory.available()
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
                message = str(exc).lower()
                if any(term in message for term in ("invalid api key", "unauthorized", "authentication", "permission denied")):
                    raise RuntimeError(name + " provider authentication/configuration failed") from exc
                errors.append(name + ": " + type(exc).__name__)
                logger.warning("extraction_provider_failed", extra={"provider": name,
                    "error_type": type(exc).__name__})

        if any(p.text or p.tables for p in native.pages):
            native.warnings.extend(errors)
            native.fallback_triggered = bool(providers)
            return native
        raise ValueError("No extraction provider returned usable text. " + "; ".join(errors))
