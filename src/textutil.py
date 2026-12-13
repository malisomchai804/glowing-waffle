"""Thai wrapping, timing format, and number checks."""

from __future__ import annotations

import re

NONSPACING = {0x0E31} | set(range(0x0E34, 0x0E3B)) | set(range(0x0E47, 0x0E4F))
DIGIT_RE = re.compile(r"\d[\d,]*")
URL_RE = re.compile(r"https?://\S+")
YEAR_MIN = 2490
YEAR_MAX = 2610


def is_mark(ch: str) -> bool:
    return ord(ch) in NONSPACING


def wrap_thai(text: str, width: int) -> list[str]:
    """Wrap on spaces when possible, and never split a vowel off its base."""
    lines: list[str] = []
    for paragraph in text.split("\n"):
        paragraph = paragraph.strip()
        if not paragraph:
            continue
        if " " in paragraph:
            current = ""
            for word in paragraph.split(" "):
                trial = word if not current else f"{current} {word}"
                if len(trial) <= width:
                    current = trial
                else:
                    if current:
                        lines.append(current)
                    if len(word) <= width:
                        current = word
                    else:
                        lines.extend(_wrap_chars(word, width))
                        current = ""
            if current:
                lines.append(current)
        else:
            lines.extend(_wrap_chars(paragraph, width))
    return lines or [""]


def _thai_words(text: str) -> list[str] | None:
    """Split Thai into words (Thai has no spaces between words). None if PyThaiNLP is missing."""
    try:
        from pythainlp.tokenize import word_tokenize
    except ImportError:
        return None
    return [word for word in word_tokenize(text, engine="newmm", keep_whitespace=True) if word]


def _wrap_chars(text: str, width: int) -> list[str]:
    words = _thai_words(text)
    if words and len(words) > 1:
        lines: list[str] = []
        current = ""
        for word in words:
            if current and len(current + word) > width:
                lines.append(current.strip())
                current = word.lstrip()
            else:
                current += word
        if current.strip():
            lines.append(current.strip())
        # A single word longer than the width still has to be cut somewhere.
        if all(len(line) <= width * 1.25 for line in lines):
            return lines
    return _wrap_chars_plain(text, width)


def _wrap_chars_plain(text: str, width: int) -> list[str]:
    lines: list[str] = []
    current = ""
    for ch in text:
        if len(current) >= width and not is_mark(ch):
            lines.append(current)
            current = ch
        else:
            current += ch
    if current:
        lines.append(current)
    return lines


def ass_escape(text: str) -> str:
    return (
        text.replace("\\", r"\\")
        .replace("{", r"\{")
        .replace("}", r"\}")
        .replace("\n", r"\N")
    )


def ass_time(seconds: float) -> str:
    seconds = max(0.0, seconds)
    cs = int(round(seconds * 100))
    seconds_only, cs = divmod(cs, 100)
    minutes, sec = divmod(seconds_only, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}:{minutes:02d}:{sec:02d}.{cs:02d}"


def srt_time(seconds: float) -> str:
    seconds = max(0.0, seconds)
    ms = int(round(seconds * 1000))
    seconds_only, ms = divmod(ms, 1000)
    minutes, sec = divmod(seconds_only, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02d}:{minutes:02d}:{sec:02d},{ms:03d}"


def clock(seconds: float) -> str:
    seconds = int(seconds)
    minutes, sec = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{sec:02d}"
    return f"{minutes}:{sec:02d}"


def collect_text(script: dict) -> str:
    parts = [
        script.get("title", ""),
        script.get("as_of", ""),
        script.get("description_lead", ""),
    ]
    thumb = script.get("thumbnail") or {}
    parts.extend(thumb.get(key, "") for key in ("kicker", "title", "big"))
    for section in script.get("sections", []):
        parts.append(section.get("heading", ""))
        parts.append(section.get("narration", ""))
        parts.extend(section.get("lines") or [])
    return "\n".join(parts)


def unexpected_numbers(text: str, allowed: set[str], phone_patterns: list[str]) -> list[str]:
    cleaned = URL_RE.sub(" ", text)
    for pattern in phone_patterns:
        cleaned = re.sub(pattern, " ", cleaned)
    bad: list[str] = []
    for match in DIGIT_RE.findall(cleaned):
        token = match.replace(",", "")
        if token in allowed:
            continue
        if token.isdigit() and len(token) == 4 and YEAR_MIN <= int(token) <= YEAR_MAX:
            continue
        bad.append(match)
    return bad


# --- Spoken phrasing -------------------------------------------------------
# Thai scripts have no full stops, so the voice service reads a whole section as
# one breathless sentence. A human narrator breathes after each polite ending
# (ค่ะ, นะคะ) and takes short beats at clause breaks. These helpers recreate that.

SENTENCE_END_RE = re.compile(r"(?<=ค่ะ) |(?<=คะ) |(?<=ครับ) |(?<=[?!]) ")
MONTHS = (
    "มกราคม", "กุมภาพันธ์", "มีนาคม", "เมษายน", "พฤษภาคม", "มิถุนายน",
    "กรกฎาคม", "สิงหาคม", "กันยายน", "ตุลาคม", "พฤศจิกายน", "ธันวาคม",
)
PHRASE_MIN_CHARS = 24  # about two seconds of speech between short beats
TAIL_MIN_CHARS = 12  # no beat right before a sentence ends


def spoken_sentences(text: str) -> list[str]:
    """Split narration after each polite ending, keeping the original words."""
    parts = [part.strip() for part in SENTENCE_END_RE.split(text.strip())]
    return [part for part in parts if part]


def _beat_allowed(left: str, right: str) -> bool:
    if right.startswith("ๆ") or left.endswith("ๆ"):
        return False
    for word in (left, right):
        if len(word) < 3 or DIGIT_RE.fullmatch(word) or word in MONTHS:
            return False
    return True


def with_breath_marks(sentence: str) -> str:
    """Turn some spaces into commas so the voice takes a short beat there.

    A comma on every space sounds choppy, so a beat goes in only after about
    two seconds of speech, never inside a number, a date or a ๆ repeat.
    """
    words = sentence.split(" ")
    if len(words) < 3:
        return sentence
    out = words[0]
    run = len(words[0])
    for index in range(1, len(words)):
        left, right = words[index - 1], words[index]
        tail = sum(len(word) for word in words[index:])
        if run >= PHRASE_MIN_CHARS and tail >= TAIL_MIN_CHARS and _beat_allowed(left, right):
            out += ", " + right
            run = len(right)
        else:
            out += " " + right
            run += len(right) + 1
    return out
