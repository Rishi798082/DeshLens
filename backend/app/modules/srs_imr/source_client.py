from __future__ import annotations

from dataclasses import dataclass

from .schemas import SourceDocument


@dataclass(slots=True)
class SourceFetchResult:
    document: SourceDocument
    local_path: str | None = None
    raw_bytes: bytes | None = None


class SourceClient:
    """Deterministic interface for fetching an SRS source document."""

    def __init__(self, source_url: str | None = None) -> None:
        self.source_url = source_url

    def fetch_document(self, source_url: str | None = None) -> SourceFetchResult:
        target = source_url or self.source_url
        if not target:
            raise ValueError("A source URL is required to fetch the SRS report.")

        raise NotImplementedError(
            "SRS document downloading is intentionally not implemented yet."
        )
