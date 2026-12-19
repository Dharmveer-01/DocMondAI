import re
from dataclasses import dataclass
from typing import List, Optional
from app.core.config import settings
from app.document_processing.cleaner import clean_text
from app.document_processing.extractor import ExtractedPage


@dataclass
class DocumentChunkData:
    chunk_index: int
    page_number: int
    text: str
    token_count: int
    char_start: int
    char_end: int


# Token estimation: standard English/Hindi text averages ~4 characters per token
CHARACTERS_PER_TOKEN = 4
# multilingual-e5-small max sequence length is 512 tokens; keep safe ceiling at 460 tokens
MAX_E5_SAFE_TOKENS = 460


def estimate_tokens(text: str) -> int:
    """Estimates token count based on word and character counts."""
    if not text:
        return 0
    words = len(text.split())
    char_tokens = len(text) / CHARACTERS_PER_TOKEN
    word_tokens = words * 1.3
    return max(1, int((char_tokens + word_tokens) / 2))


def _is_heading_line(block: str) -> bool:
    """Detects whether a short block is a section/unit heading that should stay attached to its body."""
    s = block.strip()
    if not s or len(s) > 100 or "\n" in s:
        return False
    if s.startswith("#"):
        return True
    if re.match(r"^(unit|chapter|module|section|topic|part)\s+[\dIVX]+", s, re.IGNORECASE):
        return True
    if re.match(r"^\d+(\.\d+)*\s+[A-Z]", s) and not s.endswith("."):
        return True
    if s.isupper() and len(s.split()) <= 10:
        return True
    return False


def _merge_headings_with_paragraphs(blocks: List[str]) -> List[str]:
    """Attaches standalone heading blocks to the following paragraph so headings are never orphaned."""
    merged: List[str] = []
    i = 0
    while i < len(blocks):
        curr = blocks[i].strip()
        if not curr:
            i += 1
            continue
        if _is_heading_line(curr) and i + 1 < len(blocks):
            nxt = blocks[i + 1].strip()
            if nxt:
                merged.append(f"{curr}\n{nxt}")
                i += 2
                continue
        merged.append(curr)
        i += 1
    return merged


def split_text_recursive(
    text: str,
    max_chars: int,
    overlap_chars: int,
    separators: Optional[List[str]] = None,
) -> List[str]:
    """Structure-aware recursive splitter prioritizing paragraph & heading integrity,

    then sentence ends (English & Hindi danda), then whitespace.
    """
    if separators is None:
        separators = ["\n\n", "\n", ". ", "! ", "? ", "। ", "; ", " "]

    if len(text) <= max_chars:
        cleaned = clean_text(text)
        return [cleaned] if cleaned else []

    chosen_sep = ""
    for sep in separators:
        if sep in text:
            chosen_sep = sep
            break

    splits = text.split(chosen_sep) if chosen_sep else list(text)

    # Keep headings attached to their body paragraphs when splitting by paragraph/line
    if chosen_sep in ("\n\n", "\n"):
        splits = _merge_headings_with_paragraphs(splits)

    chunks: List[str] = []
    current_chunk: List[str] = []
    current_length = 0

    for segment in splits:
        # If a single segment exceeds max_chars, recurse with finer separators
        if len(segment) > max_chars and chosen_sep != " ":
            if current_chunk:
                chunk_str = chosen_sep.join(current_chunk).strip()
                if chunk_str:
                    chunks.append(chunk_str)
                current_chunk = []
                current_length = 0
            next_seps = separators[separators.index(chosen_sep) + 1:] if chosen_sep in separators else [" "]
            sub_chunks = split_text_recursive(
                segment,
                max_chars=max_chars,
                overlap_chars=overlap_chars,
                separators=next_seps or [" "],
            )
            chunks.extend(sub_chunks)
            continue

        segment_len = len(segment) + len(chosen_sep)
        if current_length + segment_len > max_chars and current_chunk:
            chunk_str = chosen_sep.join(current_chunk).strip()
            if chunk_str:
                chunks.append(chunk_str)

            # Calculate overlap: retain trailing segments from current_chunk up to overlap_chars
            overlap_segments: List[str] = []
            overlap_len = 0
            for prev_seg in reversed(current_chunk):
                if overlap_len + len(prev_seg) <= overlap_chars:
                    overlap_segments.insert(0, prev_seg)
                    overlap_len += len(prev_seg) + len(chosen_sep)
                else:
                    break
            current_chunk = overlap_segments
            current_length = sum(len(s) + len(chosen_sep) for s in current_chunk)

        current_chunk.append(segment)
        current_length += segment_len

    if current_chunk:
        chunk_str = chosen_sep.join(current_chunk).strip()
        if chunk_str:
            chunks.append(chunk_str)

    return chunks


def chunk_extracted_pages(
    pages: List[ExtractedPage],
    chunk_size_tokens: Optional[int] = None,
    chunk_overlap_tokens: Optional[int] = None,
) -> List[DocumentChunkData]:
    """Transforms ExtractedPage objects into structure-aware, page-attributed DocumentChunkData.

    Respects E5's 512-token ceiling and preserves exact 1-indexed page attribution.
    """
    chunk_size = min(chunk_size_tokens or settings.CHUNK_SIZE_TOKENS, MAX_E5_SAFE_TOKENS)
    chunk_overlap = min(chunk_overlap_tokens or settings.CHUNK_OVERLAP_TOKENS, chunk_size // 2)

    max_chars = chunk_size * CHARACTERS_PER_TOKEN
    overlap_chars = chunk_overlap * CHARACTERS_PER_TOKEN

    all_chunks: List[DocumentChunkData] = []
    global_chunk_idx = 0
    seen_exact: set[str] = set()

    for page in pages:
        page_text = page.text.strip()
        if not page_text:
            continue

        raw_chunks = split_text_recursive(
            text=page_text,
            max_chars=max_chars,
            overlap_chars=overlap_chars,
        )

        char_offset = 0
        for chunk_text in raw_chunks:
            cleaned_chunk = chunk_text.strip()
            if not cleaned_chunk:
                continue

            # Avoid indexing verbatim duplicate chunks on the same/different pages
            dedup_key = f"{page.page_number}:{cleaned_chunk}"
            if dedup_key in seen_exact:
                continue
            seen_exact.add(dedup_key)

            start_pos = page_text.find(cleaned_chunk[:30], char_offset)
            if start_pos == -1:
                start_pos = char_offset
            end_pos = min(len(page_text), start_pos + len(cleaned_chunk))
            char_offset = max(char_offset, start_pos + 1)

            token_count = estimate_tokens(cleaned_chunk)

            all_chunks.append(
                DocumentChunkData(
                    chunk_index=global_chunk_idx,
                    page_number=page.page_number,
                    text=cleaned_chunk,
                    token_count=token_count,
                    char_start=start_pos,
                    char_end=end_pos,
                )
            )
            global_chunk_idx += 1

    return all_chunks
