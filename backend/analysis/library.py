"""The report library: the uploaded CDC reports and the vector index built from them.

Storage on disk (under Settings.data_dir):
  uploads/       the PDF files as uploaded
  index/         the FAISS vector index, saved after every change
  reports.json   one entry per report: file name, pages, chunks, opening text
"""
import json
import shutil
from pathlib import Path
from typing import Dict, List, Optional

from langchain.document_loaders import PyPDFLoader
from langchain.schema import Document
from langchain.text_splitter import RecursiveCharacterTextSplitter
from langchain.vectorstores import FAISS

from .config import Settings


class UnreadableReport(ValueError):
    """Raised when an upload is not a PDF, or holds no text (for example a scanned document)."""


class ReportLibrary:
    def __init__(self, settings: Settings, embeddings=None, embeddings_factory=None):
        """`embeddings` is the embedding model; alternatively `embeddings_factory` creates it on
        first use, so that listing or clearing the library works before an API key is set."""
        self.settings = settings
        self._embeddings = embeddings
        self._embeddings_factory = embeddings_factory
        self.settings.ensure_directories()
        self._store: Optional[FAISS] = None
        self._splitter = RecursiveCharacterTextSplitter(
            chunk_size=settings.chunk_size,
            chunk_overlap=settings.chunk_overlap,
        )

    @property
    def embeddings(self):
        if self._embeddings is None:
            self._embeddings = self._embeddings_factory()
        return self._embeddings

    # ------------------------------------------------------------------ manifest

    def reports(self) -> List[Dict]:
        """The uploaded reports, in upload order."""
        if not self.settings.manifest_path.exists():
            return []
        return json.loads(self.settings.manifest_path.read_text(encoding="utf-8"))["reports"]

    def report_names(self) -> List[str]:
        return [report["file"] for report in self.reports()]

    def opening_text(self, file_name: str) -> str:
        """The first characters of a report: where its title and year are printed."""
        for report in self.reports():
            if report["file"] == file_name:
                return report["opening_text"]
        raise KeyError(file_name)

    def _write_manifest(self, reports: List[Dict]) -> None:
        self.settings.manifest_path.write_text(
            json.dumps({"reports": reports}, indent=2), encoding="utf-8"
        )

    # ------------------------------------------------------------------ changes

    def add_report(self, file_name: str, data: bytes) -> Dict:
        """Stores one PDF, embeds its text and adds it to the index.

        Uploading a file name that already exists replaces that report. If anything fails,
        the library is left as it was before the call.
        """
        path = self.settings.uploads_dir / file_name
        replaced = file_name in self.report_names()
        previous = path.read_bytes() if path.exists() else None
        path.write_bytes(data)

        try:
            pages = self._load_pages(path)
            chunks = self._splitter.split_documents(pages)
            entry = {
                "file": file_name,
                "pages": len(pages),
                "chunks": len(chunks),
                "opening_text": "\n".join(page.page_content for page in pages)[
                    : self.settings.opening_characters
                ],
            }

            if replaced:
                # The old chunks of this report must leave the index, so it is built again.
                store = self._build_store(self.report_names())
                reports = [entry if r["file"] == file_name else r for r in self.reports()]
            else:
                store = self._load_store()
                if store is None:
                    store = FAISS.from_documents(chunks, self.embeddings)
                else:
                    store.add_documents(chunks)
                reports = self.reports() + [entry]
        except Exception:
            if previous is None:
                path.unlink(missing_ok=True)
            else:
                path.write_bytes(previous)
            raise

        self._store = store
        store.save_local(str(self.settings.index_dir))
        self._write_manifest(reports)
        return entry

    def clear(self) -> None:
        """Removes every report, the index and the generated result files."""
        self._store = None
        for directory in (self.settings.uploads_dir, self.settings.index_dir, self.settings.results_dir):
            shutil.rmtree(directory, ignore_errors=True)
        self.settings.manifest_path.unlink(missing_ok=True)
        self.settings.ensure_directories()

    # ------------------------------------------------------------------ search

    def search(self, query: str, k: Optional[int] = None, report: Optional[str] = None) -> List[Document]:
        """The chunks closest in meaning to the query, optionally from one report only."""
        store = self._load_store()
        if store is None:
            return []

        k = k or self.settings.retrieved_chunks
        if report is None:
            return store.similarity_search(query, k=k)

        # FAISS filters after the vector search, so the search has to look at every chunk
        # to be sure of finding the k best ones of this report.
        return store.similarity_search(
            query, k=k, filter={"source": report}, fetch_k=store.index.ntotal
        )

    # ------------------------------------------------------------------ internals

    def _load_pages(self, path: Path) -> List[Document]:
        try:
            pages = PyPDFLoader(str(path)).load()
        except Exception as exception:
            raise UnreadableReport(f"{path.name} is not a readable PDF file.") from exception
        readable = []
        for page in pages:
            if page.page_content.strip():
                # Keep the file name (not the server path) and a page number that starts at 1.
                page.metadata = {"source": path.name, "page": page.metadata.get("page", 0) + 1}
                readable.append(page)
        if not readable:
            raise UnreadableReport(f"No text could be read from {path.name}.")
        return readable

    def _load_store(self) -> Optional[FAISS]:
        if self._store is None and (self.settings.index_dir / "index.faiss").exists():
            self._store = FAISS.load_local(str(self.settings.index_dir), self.embeddings)
        return self._store

    def _build_store(self, file_names: List[str]) -> FAISS:
        chunks: List[Document] = []
        for name in file_names:
            chunks.extend(self._splitter.split_documents(self._load_pages(self.settings.uploads_dir / name)))
        return FAISS.from_documents(chunks, self.embeddings)


def format_context(chunks: List[Document]) -> str:
    """Renders chunks for a prompt, each one labelled with its report and page."""
    return "\n\n".join(
        f"[{chunk.metadata['source']}, page {chunk.metadata['page']}]\n{chunk.page_content.strip()}"
        for chunk in chunks
    )
