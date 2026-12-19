import os
import re
from dataclasses import dataclass, field
from typing import Iterator, List, Optional, Tuple
import fitz  # PyMuPDF
import docx
from app.document_processing.cleaner import (
    clean_text,
    detect_repeated_margins,
    strip_margin_lines_from_page,
    strip_repeated_headers_footers,
)


class EmptyOrScannedDocumentError(ValueError):
    """Raised when a document contains no extractable text (e.g., scanned/image-only PDF)."""
    pass


class DocumentLimitExceededError(ValueError):
    """Raised when a document exceeds configured page or extracted-text limits."""
    pass


@dataclass
class ExtractedPage:
    page_number: int
    text: str
    char_count: int


@dataclass
class ExtractedDocument:
    file_name: str
    file_type: str
    page_count: int
    total_characters: int
    pages: List[ExtractedPage] = field(default_factory=list)


def _extract_pdf_page_text(page: fitz.Page) -> str:
    """Extracts text from a single PyMuPDF page, preserving tables when vector grid cues exist."""
    raw_text = page.get_text("text") or ""
    cleaned = clean_text(raw_text)

    # Only run table detector when page drawings indicate actual table borders/lines
    try:
        if hasattr(page, "find_tables") and len(page.get_drawings()) >= 4:
            tables = page.find_tables()
            if tables and tables.tables:
                table_blocks: List[str] = []
                for tbl in tables.tables:
                    rows = tbl.extract() or []
                    md_rows = []
                    for r_idx, row in enumerate(rows):
                        cells = [clean_text(str(c or "")).replace("\n", " ") for c in row]
                        if any(cells):
                            md_rows.append("| " + " | ".join(cells) + " |")
                            if r_idx == 0:
                                md_rows.append("| " + " | ".join(["---"] * len(cells)) + " |")
                    if md_rows:
                        table_blocks.append("\n".join(md_rows))
                for tb in table_blocks:
                    if tb and tb[:30] not in cleaned:
                        cleaned = (cleaned + "\n\n" + tb).strip()
    except Exception:
        pass

    return cleaned


def inspect_pdf_page_count(file_path: str) -> int:
    """Fast PDF header/page-count inspection without extracting page text into RAM."""
    try:
        doc = fitz.open(file_path)
    except Exception as e:
        raise ValueError(f"Unable to open PDF file (corrupted or invalid format): {str(e)}")

    try:
        if doc.needs_pass or doc.is_encrypted:
            # Try empty password in case of owner-only restrictions
            if not doc.authenticate(""):
                raise ValueError("PDF is password-protected/encrypted. Please decrypt it before uploading.")
        page_count = len(doc)
        if page_count == 0:
            raise EmptyOrScannedDocumentError("PDF contains 0 pages.")
        return page_count
    finally:
        doc.close()


def iter_pdf_page_batches(
    file_path: str,
    batch_size: int = 20,
    max_pages: Optional[int] = None,
    max_chars: Optional[int] = None,
) -> Iterator[Tuple[int, List[ExtractedPage]]]:
    """Memory-efficient generator yielding (total_pages, batch_of_ExtractedPage) incrementally.

    Avoids holding all pages of a 500-1000 page PDF in RAM simultaneously while still
    detecting and stripping repeating headers/footers.
    """
    try:
        doc = fitz.open(file_path)
    except Exception as e:
        raise ValueError(f"Unable to open PDF file (corrupted or invalid format): {str(e)}")

    try:
        if doc.needs_pass or doc.is_encrypted:
            if not doc.authenticate(""):
                raise ValueError("PDF is password-protected/encrypted. Please decrypt it before uploading.")

        page_count = len(doc)
        if page_count == 0:
            raise EmptyOrScannedDocumentError("PDF contains 0 pages.")
        if max_pages and page_count > max_pages:
            raise DocumentLimitExceededError(
                f"PDF has {page_count} pages, exceeding the configured limit of {max_pages} pages."
            )

        # Lightweight margin sample pass (only top-2 & bottom-2 lines from up to 60 sampled pages)
        repeated_top = set()
        repeated_bottom = set()
        if page_count >= 3:
            step = max(1, page_count // 60)
            samples = []
            for idx in range(0, page_count, step):
                p = doc.load_page(idx)
                txt = p.get_text("text") or ""
                lines = [l.strip() for l in txt.splitlines() if l.strip()]
                samples.append((lines[:2], lines[-2:]))
            repeated_top, repeated_bottom = detect_repeated_margins(samples, page_count)

        total_chars = 0
        total_alnum = 0
        bs = max(1, batch_size)

        for start_idx in range(0, page_count, bs):
            end_idx = min(page_count, start_idx + bs)
            batch: List[ExtractedPage] = []

            for page_idx in range(start_idx, end_idx):
                page = doc.load_page(page_idx)
                text = _extract_pdf_page_text(page)
                if repeated_top or repeated_bottom:
                    text = strip_margin_lines_from_page(text, repeated_top, repeated_bottom)

                char_count = len(text)
                total_chars += char_count
                total_alnum += len(re.findall(r"[\w\u0900-\u097F]", text))

                if max_chars and total_chars > max_chars:
                    raise DocumentLimitExceededError(
                        f"Extracted text exceeds configured limit of {max_chars:,} characters."
                    )

                batch.append(
                    ExtractedPage(
                        page_number=page_idx + 1,
                        text=text,
                        char_count=char_count,
                    )
                )

            yield page_count, batch

        if total_alnum < 10:
            raise EmptyOrScannedDocumentError(
                "No extractable text found in this PDF. It appears to be empty or a scanned image-only PDF requiring OCR."
            )
    finally:
        doc.close()


def extract_pdf(file_path: str) -> ExtractedDocument:
    """Extracts text page-by-page from a PDF document using PyMuPDF (fitz)."""
    pages: List[ExtractedPage] = []
    page_count = 0
    total_chars = 0

    for total_p, batch in iter_pdf_page_batches(file_path, batch_size=25):
        page_count = total_p
        for p in batch:
            pages.append(p)
            total_chars += p.char_count

    return ExtractedDocument(
        file_name=os.path.basename(file_path),
        file_type="pdf",
        page_count=page_count,
        total_characters=total_chars,
        pages=pages,
    )


def extract_single_pdf_page(file_path: str, page_number: int) -> tuple[int, str]:
    """Fast single-page PDF extraction for citation previews without reading all pages."""
    doc = fitz.open(file_path)
    try:
        total_pages = len(doc)
        if page_number < 1 or page_number > total_pages:
            raise IndexError(f"Page {page_number} out of range (1..{total_pages})")
        page = doc.load_page(page_number - 1)
        return total_pages, _extract_pdf_page_text(page)
    finally:
        doc.close()


def extract_docx(file_path: str) -> ExtractedDocument:
    """Extracts text from a Microsoft Word (.docx) document."""
    try:
        doc = docx.Document(file_path)
    except Exception as e:
        raise ValueError(f"Unable to open DOCX file: {str(e)}")

    pages: List[ExtractedPage] = []
    current_page_text: List[str] = []
    current_page_num = 1

    for p in doc.paragraphs:
        p_text = p.text.strip()
        style_name = (p.style.name or "").lower() if p.style else ""
        if p_text and "heading" in style_name:
            level = 2 if "2" in style_name else 3 if "3" in style_name else 1
            p_text = f"{'#' * level} {p_text}"

        has_page_break = False
        for run in p.runs:
            if "w:br" in run._r.xml and 'w:type="page"' in run._r.xml:
                has_page_break = True
                break

        if p_text:
            current_page_text.append(p_text)

        if has_page_break and current_page_text:
            full_page_text = clean_text("\n\n".join(current_page_text))
            if full_page_text:
                pages.append(
                    ExtractedPage(
                        page_number=current_page_num,
                        text=full_page_text,
                        char_count=len(full_page_text),
                    )
                )
                current_page_num += 1
                current_page_text = []

    table_texts: List[str] = []
    for table in doc.tables:
        rows_md: List[str] = []
        for r_idx, row in enumerate(table.rows):
            row_cells = [clean_text(cell.text).replace("\n", " ") for cell in row.cells]
            if any(row_cells):
                rows_md.append("| " + " | ".join(row_cells) + " |")
                if r_idx == 0:
                    rows_md.append("| " + " | ".join(["---"] * len(row_cells)) + " |")
        if rows_md:
            table_texts.append("\n".join(rows_md))

    if table_texts:
        current_page_text.append("\n\n".join(table_texts))

    if current_page_text:
        full_page_text = clean_text("\n\n".join(current_page_text))
        if full_page_text:
            pages.append(
                ExtractedPage(
                    page_number=current_page_num,
                    text=full_page_text,
                    char_count=len(full_page_text),
                )
            )

    if not pages:
        raise EmptyOrScannedDocumentError("The DOCX file contains no extractable text.")

    total_chars = sum(p.char_count for p in pages)
    return ExtractedDocument(
        file_name=os.path.basename(file_path),
        file_type="docx",
        page_count=len(pages),
        total_characters=total_chars,
        pages=pages,
    )


def extract_txt(file_path: str) -> ExtractedDocument:
    """Extracts text from a plain text (.txt) document."""
    raw_content = ""
    for enc in ["utf-8", "utf-8-sig", "latin-1", "cp1252"]:
        try:
            with open(file_path, "r", encoding=enc) as f:
                raw_content = f.read()
            break
        except UnicodeDecodeError:
            continue

    if not raw_content.strip():
        raise EmptyOrScannedDocumentError("The text file is empty.")

    if "\x0c" in raw_content or "\f" in raw_content:
        raw_pages = raw_content.replace("\x0c", "\f").split("\f")
    else:
        if len(raw_content) > 4000:
            paragraphs = raw_content.split("\n\n")
            raw_pages = []
            curr_chunk: List[str] = []
            curr_len = 0
            for p in paragraphs:
                curr_chunk.append(p)
                curr_len += len(p)
                if curr_len >= 3000:
                    raw_pages.append("\n\n".join(curr_chunk))
                    curr_chunk = []
                    curr_len = 0
            if curr_chunk:
                raw_pages.append("\n\n".join(curr_chunk))
        else:
            raw_pages = [raw_content]

    pages: List[ExtractedPage] = []
    total_chars = 0
    for idx, page_raw in enumerate(raw_pages):
        cleaned = clean_text(page_raw)
        if not cleaned and len(raw_pages) > 1:
            continue
        char_count = len(cleaned)
        total_chars += char_count
        pages.append(
            ExtractedPage(
                page_number=idx + 1,
                text=cleaned,
                char_count=char_count,
            )
        )

    if total_chars == 0:
        raise EmptyOrScannedDocumentError("The text file contains no readable content.")

    return ExtractedDocument(
        file_name=os.path.basename(file_path),
        file_type="txt",
        page_count=len(pages),
        total_characters=total_chars,
        pages=pages,
    )


def extract_document(file_path: str, file_type: Optional[str] = None) -> ExtractedDocument:
    """Unified entrypoint that dispatches to the correct extractor based on file extension."""
    if not file_type:
        ext = os.path.splitext(file_path)[1].lower().lstrip(".")
        file_type = ext

    file_type = file_type.lower()
    if file_type == "pdf":
        return extract_pdf(file_path)
    elif file_type in ["docx", "doc"]:
        return extract_docx(file_path)
    elif file_type in ["txt", "text", "md"]:
        return extract_txt(file_path)
    else:
        raise ValueError(f"Unsupported document format: .{file_type}. Supported formats: .pdf, .docx, .txt")
