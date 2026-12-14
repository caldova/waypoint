"""Offline document resolver for demo mode.

Stands in for the OneLake corpus client. Every ref resolves through an explicit allowlist built by
the bundle generator (source_ref -> bundled file), so a citation either opens real bundled text or
resolves to nothing. Nothing outside the allowlist is ever read from disk.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ...common.onelake import ResolvedBytes, ResolvedDocument

SOURCE_LOCAL = "local"
SOURCE_URI_ONLY = "uri-only"


@dataclass(frozen=True)
class LocalDocument:
    ref: str
    title: str
    media_type: str
    provenance: str
    path: Path


def normalize_ref(ref: str | None) -> str | None:
    if not ref:
        return None
    return ref.strip().split("#", 1)[0] or None


class LocalDocumentClient:
    """Duck-typed replacement for :class:`app.common.onelake.OneLakeClient`."""

    corpus_prefix = ""

    def __init__(self, repo_root: Path, documents: dict[str, dict[str, str]]) -> None:
        self._documents: dict[str, LocalDocument] = {}
        for ref, entry in documents.items():
            self._documents[ref] = LocalDocument(
                ref=ref,
                title=entry["title"],
                media_type=entry["media_type"],
                provenance=entry["provenance"],
                path=(repo_root / entry["path"]).resolve(),
            )

    @property
    def configured(self) -> bool:
        return True

    def lookup(self, ref: str | None) -> LocalDocument | None:
        key = normalize_ref(ref)
        return self._documents.get(key) if key else None

    def index(self) -> list[LocalDocument]:
        return [self._documents[key] for key in sorted(self._documents)]

    def read_text(self, ref: str | None) -> str | None:
        document = self.lookup(ref)
        if document is None or document.media_type == "application/pdf":
            return None
        return document.path.read_text(encoding="utf-8")

    def resolve_document(self, uri: str | None, category: str) -> ResolvedDocument:
        text = self.read_text(uri)
        if text is None:
            return ResolvedDocument(text=None, content_source=SOURCE_URI_ONLY, path=uri)
        return ResolvedDocument(text=text, content_source=SOURCE_LOCAL, path=uri)

    def resolve_document_bytes(self, uri: str | None, category: str) -> ResolvedBytes:
        document = self.lookup(uri)
        if document is None:
            return ResolvedBytes(data=None, content_source=SOURCE_URI_ONLY, path=uri)
        return ResolvedBytes(data=document.path.read_bytes(), content_source=SOURCE_LOCAL, path=uri)
