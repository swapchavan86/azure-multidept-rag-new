import logging
import time
from backend.ingestion.preprocessing import prepare_pages, DocumentValidationError
from backend.ingestion.schemas import ExtractedDocument
from backend.ingestion.providers.native import NativeDocumentParser
from backend.ingestion.factory import ParserFactory
from backend.ingestion.quality import document_confidence

logger = logging.getLogger("ingestion")


def merge_page_extractions(native: ExtractedDocument, candidate: ExtractedDocument) -> tuple[ExtractedDocument, bool]:
    """Select the higher-scoring extraction independently for each logical page."""
    candidate_by_page = {page.page_number: page for page in candidate.pages}
    merged_pages = []
    improved = False
    for native_page in native.pages:
        candidate_page = candidate_by_page.get(native_page.page_number)
        if candidate_page:
            native_text = native_page.text.strip()
            candidate_text = candidate_page.text.strip()
            native_table_size = sum(
                sum(len(cell) for cell in table.headers)
                + sum(sum(len(cell) for cell in row) for row in table.rows)
                for table in native_page.tables
            )
            candidate_table_size = sum(
                sum(len(cell) for cell in table.headers)
                + sum(sum(len(cell) for cell in row) for row in table.rows)
                for table in candidate_page.tables
            )
            preserves_native_text = not native_text or native_text in candidate_text
            adds_content = (
                preserves_native_text
                and (
                    len(candidate_text) > len(native_text)
                    or candidate_table_size > native_table_size
                )
            )
            if candidate_page.confidence > native_page.confidence or adds_content:
                merged_pages.append(candidate_page.model_copy(deep=True))
                improved = True
            else:
                merged_pages.append(native_page.model_copy(deep=True))
        else:
            merged_pages.append(native_page.model_copy(deep=True))
    merged = ExtractedDocument(
        filename=native.filename,
        pages=merged_pages,
        confidence=document_confidence(merged_pages),
        provider_used=", ".join(dict.fromkeys(page.provider for page in merged_pages)),
        fallback_triggered=any(page.provider != "native" for page in merged_pages),
        warnings=list(native.warnings) + list(candidate.warnings),
    )
    return merged, improved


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
        needs_vision = any(asset.image_bytes or asset.embedded_images for asset in assets) or native.confidence < threshold
        if not needs_vision:
            logger.info("document_extracted", extra={"provider_used": "native",
                "fallback_triggered": False, "overall_confidence": native.confidence,
                "latency_ms": round((time.perf_counter() - started) * 1000)})
            return native

        errors = []
        best = native
        for name, build in self.factory.available():
            try:
                candidate = build().parse(file_bytes, filename)
                candidate.provider_used = name
                merged, improved = merge_page_extractions(best, candidate)
                if improved:
                    best = merged
                    logger.info("extraction_provider_improved_pages", extra={
                        "provider_used": name, "fallback_triggered": True,
                        "overall_confidence": best.confidence,
                        "latency_ms": round((time.perf_counter() - started) * 1000)})
                if best.confidence >= threshold and all(
                    page.text or page.tables for page in best.pages
                ):
                    break
            except Exception as exc:
                message = str(exc).lower()
                status_code = getattr(exc, "status_code", None)
                if status_code in (401, 403) or any(term in message for term in (
                    "invalid api key", "unauthorized", "authentication", "permission denied"
                )):
                    raise RuntimeError(name + " provider authentication/configuration failed") from exc
                errors.append(name + ": " + type(exc).__name__)
                logger.warning("extraction_provider_failed", extra={
                    "provider": name, "error_type": type(exc).__name__})

        if errors:
            best.warnings.extend(errors)
        if not any(page.text or page.tables for page in best.pages):
            raise DocumentValidationError("No extraction provider returned usable text. " + "; ".join(errors))
        if any(not page.text and not page.tables for page in best.pages):
            best.warnings.append("One or more pages could not be extracted.")
        best.confidence = document_confidence(best.pages)
        best.fallback_triggered = any(page.provider != "native" for page in best.pages)
        logger.info("document_extracted", extra={"provider_used": best.provider_used,
            "fallback_triggered": best.fallback_triggered,
            "overall_confidence": best.confidence,
            "latency_ms": round((time.perf_counter() - started) * 1000)})
        return best
