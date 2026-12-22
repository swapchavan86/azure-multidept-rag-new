from abc import ABC, abstractmethod
from backend.ingestion.schemas import ExtractedDocument

class BaseDocumentParser(ABC):
    name = "base"

    @abstractmethod
    def parse(self, file_bytes: bytes, filename: str) -> ExtractedDocument:
        """Extract structured content from a document."""
        raise NotImplementedError
