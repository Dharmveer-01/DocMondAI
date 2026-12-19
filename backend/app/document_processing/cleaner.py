import re
import unicodedata
from collections import Counter
from typing import List, Set, Tuple


def clean_text(text: str) -> str:
    """Cleans extracted text by normalizing whitespace, removing null bytes,

    fixing line-break hyphenations, and standardizing unicode characters while
    preserving equations, formulas, and paragraph structure.
    """
    if not text:
        return ""

    text = unicodedata.normalize("NFKC", text)
    text = text.replace("\x00", "")
    text = "".join(
        ch for ch in text
        if ch == "\n" or ch == "\t" or ch == "\r" or unicodedata.category(ch)[0] != "C"
    )
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"(\b\w+)-\n(\w+\b)", r"\1\2", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = "\n".join(line.strip() for line in text.splitlines())
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _normalize_margin_line(line: str) -> str:
    """Normalizes digits and whitespace to detect repeating headers/footers like 'Page 1 of 20'."""
    s = line.strip().lower()
    s = re.sub(r"\d+", "#", s)
    s = re.sub(r"\s+", " ", s)
    return s


def detect_repeated_margins(
    margin_samples: List[Tuple[List[str], List[str]]],
    total_pages: int,
) -> Tuple[Set[str], Set[str]]:
    """Detects repeating header and footer patterns from lightweight per-page top/bottom line samples."""
    if total_pages < 3:
        return set(), set()

    top_candidates: Counter = Counter()
    bottom_candidates: Counter = Counter()

    for top_lines, bottom_lines in margin_samples:
        for l in top_lines[:2]:
            if len(l.strip()) <= 70:
                top_candidates[_normalize_margin_line(l)] += 1
        for l in bottom_lines[-2:]:
            if len(l.strip()) <= 70:
                bottom_candidates[_normalize_margin_line(l)] += 1

    threshold = max(3, int(len(margin_samples) * 0.5))
    repeated_top = {k for k, v in top_candidates.items() if v >= threshold and len(k) >= 2}
    repeated_bottom = {k for k, v in bottom_candidates.items() if v >= threshold and len(k) >= 2}
    return repeated_top, repeated_bottom


def strip_margin_lines_from_page(
    text: str,
    repeated_top: Set[str],
    repeated_bottom: Set[str],
) -> str:
    """Strips previously detected repeated headers/footers from a single page."""
    if not text or (not repeated_top and not repeated_bottom):
        return text

    lines = text.splitlines()
    non_empty_count = sum(1 for l in lines if l.strip())
    if non_empty_count < 3:
        return clean_text(text)

    non_empty_seen = 0
    new_lines: List[str] = []
    for line in lines:
        stripped = line.strip()
        if stripped and non_empty_seen < 2:
            non_empty_seen += 1
            if len(stripped) <= 70 and _normalize_margin_line(stripped) in repeated_top:
                continue
        new_lines.append(line)

    non_empty_tail = 0
    final_rev: List[str] = []
    for line in reversed(new_lines):
        stripped = line.strip()
        if stripped and non_empty_tail < 2:
            non_empty_tail += 1
            if len(stripped) <= 70 and _normalize_margin_line(stripped) in repeated_bottom:
                continue
        final_rev.append(line)

    result = clean_text("\n".join(reversed(final_rev)))
    return result if result else clean_text(text)


def strip_repeated_headers_footers(page_texts: List[str]) -> List[str]:
    """Detects and removes repeated headers/footers across multi-page documents (>= 3 pages)."""
    if len(page_texts) < 3:
        return page_texts

    samples: List[Tuple[List[str], List[str]]] = []
    for text in page_texts:
        lines = [l for l in text.splitlines() if l.strip()]
        samples.append((lines[:2], lines[-2:]))

    repeated_top, repeated_bottom = detect_repeated_margins(samples, len(page_texts))
    if not repeated_top and not repeated_bottom:
        return page_texts

    return [strip_margin_lines_from_page(t, repeated_top, repeated_bottom) for t in page_texts]
