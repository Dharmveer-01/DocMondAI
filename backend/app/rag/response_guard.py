import re
import logging
from typing import List, Tuple, Set

logger = logging.getLogger("docmind.rag.guard")

# Protected block pattern: fenced code, display math, inline math, inline code, or quoted source snippet
_PROTECTED_PATTERN = re.compile(
    r"(```[\s\S]*?```|\$\$[\s\S]*?\$\$|`[^`\n]+`|\$[^$\n]+\$)",
    re.MULTILINE,
)

_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")

# Phonetic Devanagari -> Roman Hinglish transliteration maps
_INDEPENDENT_VOWELS = {
    "अ": "a", "आ": "aa", "इ": "i", "ई": "ee", "उ": "u", "ऊ": "oo",
    "ऋ": "ri", "ए": "e", "ऐ": "ai", "ओ": "o", "औ": "au",
    "ऑ": "o", "ऍ": "e",
}

_MATRAS = {
    "ा": "aa", "ि": "i", "ी": "ee", "ु": "u", "ू": "oo",
    "ृ": "ri", "े": "e", "ै": "ai", "ो": "o", "ौ": "au",
    "ॉ": "o", "ॅ": "e", "्": "",  # halant suppresses inherent 'a'
}

_CONSONANTS = {
    "क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "n",
    "च": "ch", "छ": "chh", "ज": "j", "झ": "jh", "ञ": "ny",
    "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n",
    "त": "t", "थ": "th", "द": "d", "ध": "dh", "न": "n",
    "प": "p", "फ": "ph", "ब": "b", "भ": "bh", "म": "m",
    "य": "y", "र": "r", "ल": "l", "व": "v",
    "श": "sh", "ष": "sh", "स": "s", "ह": "h",
    "क्ष": "ksh", "त्र": "tr", "ज्ञ": "gy", "श्र": "shr",
    # Nukta variants
    "क़": "q", "ख़": "kh", "ग़": "gh", "ज़": "z", "ड़": "r", "ढ़": "rh", "फ़": "f",
}

_MODIFIERS = {
    "ं": "n", "ँ": "n", "ः": "h", "़": "",
    "।": ".", "॥": ".",
    "०": "0", "१": "1", "२": "2", "३": "3", "४": "4",
    "५": "5", "६": "6", "७": "7", "८": "8", "९": "9",
}


def contains_devanagari(text: str) -> bool:
    return bool(text and _DEVANAGARI_RE.search(text))


def _transliterate_devanagari_word(word: str) -> str:
    """Transliterates a single Devanagari token to natural Roman-script Hinglish."""
    out: List[str] = []
    n = len(word)
    i = 0
    while i < n:
        # Check two-char conjuncts / nukta first
        if i + 1 < n and word[i:i + 2] in _CONSONANTS:
            cons = _CONSONANTS[word[i:i + 2]]
            i += 2
            if i < n and word[i] in _MATRAS:
                out.append(cons + _MATRAS[word[i]])
                i += 1
            else:
                # Schwa deletion at end of word
                out.append(cons if i >= n else cons + "a")
            continue

        ch = word[i]
        if ch in _INDEPENDENT_VOWELS:
            out.append(_INDEPENDENT_VOWELS[ch])
            i += 1
        elif ch in _CONSONANTS:
            cons = _CONSONANTS[ch]
            i += 1
            if i < n and word[i] in _MATRAS:
                out.append(cons + _MATRAS[word[i]])
                i += 1
            else:
                # Inherent 'a' unless at word end or followed by modifier at end
                is_word_end = (i >= n) or (i == n - 1 and word[i] in _MODIFIERS)
                out.append(cons if (is_word_end and len(out) > 0) else cons + "a")
        elif ch in _MATRAS:
            out.append(_MATRAS[ch])
            i += 1
        elif ch in _MODIFIERS:
            out.append(_MODIFIERS[ch])
            i += 1
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def transliterate_devanagari_prose(text: str) -> str:
    """Transliterates Devanagari segments in prose to Roman Hinglish."""
    return re.sub(r"[\u0900-\u097F]+", lambda m: _transliterate_devanagari_word(m.group(0)), text)


def enforce_language_compliance(text: str, target_language: str) -> Tuple[str, bool]:
    """Ensures generated prose obeys the target language script without corrupting code, math, or quotes.

    Returns (compliant_text, was_modified).
    """
    if not text or (target_language or "").lower() != "hinglish":
        return text, False

    if not contains_devanagari(text):
        return text, False

    parts = _PROTECTED_PATTERN.split(text)
    modified = False
    rebuilt: List[str] = []

    for idx, part in enumerate(parts):
        # Odd indices are protected code/math spans captured by _PROTECTED_PATTERN
        if idx % 2 == 1:
            rebuilt.append(part)
        else:
            if contains_devanagari(part):
                modified = True
                rebuilt.append(transliterate_devanagari_prose(part))
            else:
                rebuilt.append(part)

    result = "".join(rebuilt)
    if modified:
        logger.info("Language compliance guard normalized Devanagari prose into Roman-script Hinglish.")
    return result, modified


def _normalize_for_dedup(s: str) -> str:
    return re.sub(r"[^\w\u0900-\u097F]+", " ", s.lower()).strip()


def _is_table_or_heading_or_formula(line: str) -> bool:
    stripped = line.strip()
    if not stripped:
        return True
    if stripped.startswith("|") or stripped.startswith("```") or stripped.startswith("$$"):
        return True
    if stripped.startswith(("- ", "* ", "• ")) and len(stripped) < 25:
        return False
    # Preserve lines that look like mathematical equations or formulas
    if re.search(r"[=+\-*/^∑∫√≈≠≤≥]|\\frac|\\sum", stripped) and len(stripped) < 120:
        return True
    return False


def deduplicate_prose(text: str) -> str:
    """Removes repeated headings, repeated paragraphs, and duplicate sentences from prose

    while leaving fenced code blocks, math blocks, and markdown tables untouched.
    """
    if not text or len(text) < 40:
        return text

    parts = _PROTECTED_PATTERN.split(text)
    seen_sentences: Set[str] = set()
    seen_headings: Set[str] = set()
    recent_token_sets: List[Set[str]] = []

    rebuilt: List[str] = []
    for idx, part in enumerate(parts):
        if idx % 2 == 1:
            rebuilt.append(part)
            continue

        paragraphs = part.split("\n\n")
        kept_paragraphs: List[str] = []

        for para in paragraphs:
            lines = para.splitlines()
            # Keep markdown tables intact
            if any(l.strip().startswith("|") for l in lines):
                kept_paragraphs.append(para)
                continue

            kept_lines: List[str] = []
            for line in lines:
                stripped = line.strip()
                if not stripped:
                    continue

                # Check duplicate headings
                if stripped.startswith("#"):
                    norm_h = _normalize_for_dedup(stripped)
                    if norm_h and norm_h in seen_headings:
                        continue
                    if norm_h:
                        seen_headings.add(norm_h)
                    kept_lines.append(line)
                    continue

                if _is_table_or_heading_or_formula(stripped):
                    kept_lines.append(line)
                    continue

                # Sentence-level deduplication within prose lines
                sentences = re.split(r"(?<=[.!?।])\s+", stripped)
                kept_sents: List[str] = []
                for sent in sentences:
                    norm = _normalize_for_dedup(sent)
                    if len(norm) < 18:
                        kept_sents.append(sent)
                        continue

                    if norm in seen_sentences:
                        continue

                    tokens = set(norm.split())
                    is_near_dup = False
                    if len(tokens) >= 6:
                        for prev_tokens in recent_token_sets[-12:]:
                            union_len = len(tokens | prev_tokens)
                            if union_len > 0 and (len(tokens & prev_tokens) / union_len) >= 0.88:
                                is_near_dup = True
                                break
                    if is_near_dup:
                        continue

                    seen_sentences.add(norm)
                    if len(tokens) >= 6:
                        recent_token_sets.append(tokens)
                    kept_sents.append(sent)

                if kept_sents:
                    kept_lines.append(" ".join(kept_sents))

            if kept_lines:
                kept_paragraphs.append("\n".join(kept_lines))

        rebuilt.append("\n\n".join(kept_paragraphs))

    cleaned = "".join(rebuilt).strip()
    # Collapse excess blank lines
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned


class StreamingRepetitionGuard:
    """Detects abnormal token/sentence repetition loops during streaming generation."""

    def __init__(self, ngram_size: int = 8, max_repeats: int = 3):
        self.ngram_size = ngram_size
        self.max_repeats = max_repeats
        self.buffer: str = ""
        self.seen_sentences: List[str] = []
        self.consecutive_dup_sentences: int = 0
        self.triggered: bool = False

    def feed(self, token: str) -> bool:
        """Feeds a new token delta. Returns True if generation should continue, False if loop detected."""
        if self.triggered:
            return False

        self.buffer += token

        # Skip loop check inside fenced code blocks (open ``` without closing ```)
        if self.buffer.count("```") % 2 == 1:
            return True

        # 1. Check consecutive n-gram phrase loop in recent tail
        words = re.findall(r"[\w\u0900-\u097F]+", self.buffer[-1200:].lower())
        if len(words) >= self.ngram_size * self.max_repeats:
            tail_ngram = tuple(words[-self.ngram_size:])
            # Count occurrences of tail_ngram in the last 60 words
            recent_words = words[-60:]
            occurrences = 0
            for i in range(0, len(recent_words) - self.ngram_size + 1):
                if tuple(recent_words[i:i + self.ngram_size]) == tail_ngram:
                    occurrences += 1
            if occurrences >= self.max_repeats:
                logger.warning("Streaming repetition guard triggered on repeated %d-gram loop.", self.ngram_size)
                self.triggered = True
                return False

        # 2. Check consecutive identical sentences
        if token.endswith((".", "!", "?", "\n")) or "\n" in token:
            sentences = [s.strip() for s in re.split(r"(?<=[.!?।])\s+|\n+", self.buffer) if len(s.strip()) >= 25]
            if len(sentences) >= 2:
                last_norm = _normalize_for_dedup(sentences[-1])
                if len(last_norm) >= 20 and last_norm in self.seen_sentences[-6:]:
                    self.consecutive_dup_sentences += 1
                    if self.consecutive_dup_sentences >= 2:
                        logger.warning("Streaming repetition guard triggered on repeated sentences.")
                        self.triggered = True
                        return False
                else:
                    self.consecutive_dup_sentences = 0
                if last_norm and (not self.seen_sentences or self.seen_sentences[-1] != last_norm):
                    self.seen_sentences.append(last_norm)

        return True
