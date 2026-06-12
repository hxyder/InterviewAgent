from __future__ import annotations

import hashlib
import json
import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree

import pdfplumber
from docx import Document
from pypdf import PdfReader

from shadowtwin_worker.config import get_settings
from shadowtwin_worker.models import DocumentDetailRecord, DocumentRecord, DocumentUpdateRequest
from shadowtwin_worker.rag.store import RagStore


SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".xlsx", ".txt", ".md", ".csv", ".json", ".html", ".htm"}


def document_id_for(name: str, text: str) -> str:
    digest = hashlib.sha256(f"{name}\n{text}".encode("utf-8")).hexdigest()[:16]
    safe_name = "".join(ch if ch.isalnum() else "-" for ch in Path(name).stem).strip("-")
    return f"{safe_name or 'document'}-{digest}"


def extract_text_from_path(path: str | Path) -> tuple[str, str]:
    source = Path(path)
    if not source.exists():
        raise FileNotFoundError(f"Document not found: {source}")

    suffix = source.suffix.lower()
    if suffix in {".txt", ".md", ".csv", ".json"}:
        return source.name, source.read_text(encoding="utf-8", errors="ignore")
    if suffix in {".html", ".htm"}:
        return source.name, _strip_html(source.read_text(encoding="utf-8", errors="ignore"))
    if suffix == ".docx":
        return source.name, _extract_docx(source)
    if suffix == ".xlsx":
        return source.name, _extract_xlsx(source)
    if suffix == ".pdf":
        return source.name, _extract_pdf(source)

    fallback = _extract_text_fallback(source)
    if fallback:
        return source.name, fallback
    supported = ", ".join(sorted(SUPPORTED_EXTENSIONS))
    raise ValueError(f"Unsupported or unreadable document type: {source.suffix or '(none)'}. Supported directly: {supported}")


def save_document(name: str, document_type: str, text: str, document_scope: str | None = None) -> str:
    settings = get_settings()
    document_id = document_id_for(name, text)
    scope = _normalize_document_scope(document_scope, document_type)
    target = settings.data_dir / "documents" / f"{document_id}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(
            {
                "document_id": document_id,
                "name": name,
                "document_type": document_type,
                "document_scope": scope,
                "text": text,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    return document_id


def read_saved_document(document_id: str) -> DocumentDetailRecord:
    path = _document_path(document_id)
    if not path.exists():
        raise FileNotFoundError(document_id)
    data = json.loads(path.read_text(encoding="utf-8"))
    return _document_record_from_data(data, include_text=True)


def update_saved_document(document_id: str, payload: DocumentUpdateRequest) -> DocumentDetailRecord:
    path = _document_path(document_id)
    if not path.exists():
        raise FileNotFoundError(document_id)
    data = json.loads(path.read_text(encoding="utf-8"))
    if payload.name is not None:
        data["name"] = payload.name.strip() or data.get("name") or document_id
    if payload.document_type is not None:
        data["document_type"] = payload.document_type
        data["document_scope"] = _scope_for_document_type(payload.document_type)
    if payload.text is not None:
        data["text"] = payload.text
    data["document_id"] = str(data.get("document_id") or document_id)
    data["document_scope"] = _normalize_document_scope(data.get("document_scope"), str(data.get("document_type") or "other"))
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    RagStore().index_document(document_id, str(data.get("text", "")))
    return _document_record_from_data(data, include_text=True)


def delete_saved_document(document_id: str) -> None:
    path = _document_path(document_id)
    if path.exists():
        path.unlink()
    RagStore().delete_document(document_id)


def list_saved_documents(scope: str | None = None) -> list[DocumentRecord]:
    documents_dir = get_settings().data_dir / "documents"
    records: list[DocumentRecord] = []
    for path in sorted(documents_dir.glob("*.json"), key=lambda item: item.stat().st_mtime, reverse=True):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        record = _document_record_from_data(data, include_text=False, fallback_id=path.stem)
        if scope and record.document_scope != scope:
            continue
        records.append(record)
    return records


def _document_record_from_data(data: dict, *, include_text: bool, fallback_id: str = "") -> DocumentDetailRecord | DocumentRecord:
    text = " ".join(str(data.get("text", "")).split())
    raw_text = str(data.get("text", ""))
    payload = {
        "document_id": str(data.get("document_id") or fallback_id),
        "name": str(data.get("name") or fallback_id),
        "document_type": str(data.get("document_type") or "other"),
        "document_scope": _normalize_document_scope(data.get("document_scope"), str(data.get("document_type") or "other")),
        "preview": text[:160],
        "word_count": len(text.split()),
        "section_count": _section_count(raw_text),
    }
    if include_text:
        return DocumentDetailRecord(**payload, text=raw_text)
    return DocumentRecord(**payload)


def _document_path(document_id: str) -> Path:
    safe = "".join(ch if ch.isalnum() or ch in {"-", "_"} else "-" for ch in document_id)
    return get_settings().data_dir / "documents" / f"{safe}.json"


def _scope_for_document_type(document_type: str) -> str:
    if document_type == "jd":
        return "target_jd"
    if document_type in {"resume", "project", "notes"}:
        return "profile"
    return "general"


def _normalize_document_scope(value: object, document_type: str) -> str:
    scope = str(value or "").strip()
    if scope in {"profile", "target_jd", "general"}:
        return scope
    return _scope_for_document_type(document_type)


def _extract_docx(path: Path) -> str:
    doc = Document(str(path))
    paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
    table_cells: list[str] = []
    for table in doc.tables:
        for row in table.rows:
            values = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if values:
                table_cells.append(" | ".join(values))
    return "\n".join([*paragraphs, *table_cells])


def _extract_xlsx(path: Path) -> str:
    lines: list[str] = []
    with zipfile.ZipFile(path) as archive:
        shared_strings = _xlsx_shared_strings(archive)
        sheet_names = sorted(name for name in archive.namelist() if name.startswith("xl/worksheets/sheet") and name.endswith(".xml"))
        for sheet_name in sheet_names:
            root = ElementTree.fromstring(archive.read(sheet_name))
            for row in root.findall(".//{*}row"):
                values: list[str] = []
                for cell in row.findall("{*}c"):
                    value_node = cell.find("{*}v")
                    if value_node is None or value_node.text is None:
                        continue
                    value = value_node.text.strip()
                    if cell.attrib.get("t") == "s":
                        try:
                            value = shared_strings[int(value)]
                        except (ValueError, IndexError):
                            pass
                    if value:
                        values.append(value)
                if values:
                    lines.append(" | ".join(values))
    return "\n".join(lines)


def _xlsx_shared_strings(archive: zipfile.ZipFile) -> list[str]:
    if "xl/sharedStrings.xml" not in archive.namelist():
        return []
    root = ElementTree.fromstring(archive.read("xl/sharedStrings.xml"))
    output: list[str] = []
    for item in root.findall(".//{*}si"):
        parts = [node.text or "" for node in item.findall(".//{*}t")]
        output.append("".join(parts))
    return output


def _extract_pdf(path: Path) -> str:
    try:
        with pdfplumber.open(str(path)) as pdf:
            pages = [page.extract_text() or "" for page in pdf.pages]
        text = "\n".join(page.strip() for page in pages if page.strip())
        if text:
            return text
    except Exception:
        pass

    reader = PdfReader(str(path))
    return "\n".join((page.extract_text() or "").strip() for page in reader.pages).strip()


def _strip_html(text: str) -> str:
    without_scripts = re.sub(r"(?is)<(script|style).*?>.*?</\1>", " ", text)
    without_tags = re.sub(r"(?s)<[^>]+>", "\n", without_scripts)
    return "\n".join(line.strip() for line in without_tags.splitlines() if line.strip())


def _extract_text_fallback(path: Path) -> str:
    try:
        text = path.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return ""
    sample = text[:2000]
    if not sample:
        return ""
    printable = sum(1 for char in sample if char.isprintable() or char in "\n\r\t")
    if printable / max(len(sample), 1) < 0.82:
        return ""
    clean = text.strip()
    return clean if len(clean) >= 20 else ""


def _section_count(text: str) -> int:
    markers = {
        "education",
        "skills",
        "experience",
        "work experience",
        "project",
        "projects",
        "publication",
        "publications",
        "teaching",
        "awards",
        "research",
    }
    count = 0
    for line in text.splitlines():
        normalized = line.strip(" :\t-*•").lower()
        if normalized in markers:
            count += 1
    return count
