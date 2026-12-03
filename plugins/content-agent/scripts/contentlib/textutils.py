"""Text and URL normalization shared by classification, grouping, scoring and matching.

Arabic letters are normalized (alef/ya/ta-marbuta forms, diacritics, tatweel) so that "أفضل" and
"افضل" compare equal, and a light stemmer conflates the article, attached prepositions and sound
plurals. The stemmer only has to be consistent: both sides of every comparison pass through it.
"""
from __future__ import annotations

import re
from functools import lru_cache
from urllib.parse import parse_qsl, unquote, urlencode, urlsplit

ARABIC_MARKS = re.compile(r"[ؐ-ًؚ-ٰٟۖ-ۭـ‌‍‎‏]")
ARABIC_LETTER = re.compile(r"[ء-ي]")
NON_WORD = re.compile(r"[\W_]+", re.UNICODE)
WORD = re.compile(r"\w+", re.UNICODE)
_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
_ALEF_FORMS = re.compile("[إأآٱ]")
# Query params that identify the content (YouTube video, ?p=123 posts, on-site searches); others are tracking.
IDENTITY_PARAMS = {"v", "id", "p", "page_id", "pid", "product_id", "k", "q", "query", "s"}

STOPWORDS_EN = {
    "a", "an", "the", "for", "of", "in", "on", "to", "and", "or", "with", "by", "at", "from",
    "your", "you", "our", "is", "are", "vs", "it", "this", "that", "as", "be",
}
STOPWORDS_AR = {
    "في", "من", "علي", "عن", "الي", "او", "و", "مع", "ل", "ب", "هو", "هي", "ما", "التي", "الذي",
    "هذا", "هذه", "ذلك", "تلك", "ان", "كان", "كانت", "قد", "لا", "لم", "لن", "ثم", "حتي", "كل",
    "بين", "عند", "بعد", "قبل", "اذا", "كما", "اي", "هل", "يا", "به", "له", "لها", "فيه", "فيها",
    "منه", "منها", "عليه", "عليها", "ايضا", "وهو", "وهي", "ولا", "وما", "هناك", "غير", "الا",
}
STOPWORDS = STOPWORDS_EN | STOPWORDS_AR

AR_PREFIXES = ("وبال", "وكال", "فبال", "ولل", "فلل", "وال", "بال", "كال", "فال", "لل", "ال")
AR_SUFFIXES = ("ات", "ون", "ين", "ان", "ها", "هم", "ه", "ي")
AR_PROCLITICS = frozenset("وفبلك")
MIN_STEM_CHARS = 3
MAX_PROCLITICS = 2
SLUG_MAX_CHARS = 60

_TRANSLIT = {
    "ا": "a", "أ": "a", "إ": "i", "آ": "a", "ٱ": "a", "ب": "b", "ت": "t", "ث": "th", "ج": "j",
    "ح": "h", "خ": "kh", "د": "d", "ذ": "dh", "ر": "r", "ز": "z", "س": "s", "ش": "sh", "ص": "s",
    "ض": "d", "ط": "t", "ظ": "z", "ع": "a", "غ": "gh", "ف": "f", "ق": "q", "ك": "k", "ل": "l",
    "م": "m", "ن": "n", "ه": "h", "و": "w", "ي": "y", "ى": "a", "ة": "a", "ء": "", "ؤ": "w", "ئ": "y",
}


def strip_marks(text: str) -> str:
    """Remove Arabic diacritics, Quranic annotation marks, tatweel and zero-width characters."""
    return ARABIC_MARKS.sub("", text or "")


def normalize_arabic(text: str) -> str:
    text = _ALEF_FORMS.sub("ا", strip_marks(text))
    return text.replace("ى", "ي").replace("ة", "ه").replace("ؤ", "و").replace("ئ", "ي")


def normalize_text(text: str) -> str:
    """Lowercase, normalize Arabic letters and digits, turn punctuation into spaces."""
    text = normalize_arabic((text or "").lower()).translate(_DIGITS)
    return " ".join(NON_WORD.sub(" ", text).split())


def is_arabic(text: str) -> bool:
    return bool(ARABIC_LETTER.search(text or ""))


def tokens(text: str) -> list[str]:
    return normalize_text(text).split()


def word_count(text: str) -> int:
    return len(WORD.findall(strip_marks(text)))


@lru_cache(maxsize=50_000)
def stem(token: str) -> str:
    """Light stem of one normalized token (article/preposition prefixes, sound plural suffixes)."""
    if is_arabic(token):
        return _strip_affix(_strip_affix(token, AR_PREFIXES, prefix=True), AR_SUFFIXES, prefix=False)
    if len(token) > 4 and token.endswith("ies"):
        return token[:-3] + "y"
    if len(token) > 4 and token.endswith(("ches", "shes", "sses", "xes")):
        return token[:-2]
    if len(token) > 3 and token.endswith("s") and not token.endswith("ss"):
        return token[:-1]
    return token


def _strip_affix(token: str, affixes: tuple[str, ...], prefix: bool) -> str:
    for affix in affixes:
        matches = token.startswith(affix) if prefix else token.endswith(affix)
        if matches and len(token) - len(affix) >= MIN_STEM_CHARS:
            return token[len(affix):] if prefix else token[: -len(affix)]
    return token


def content_tokens(text: str) -> list[str]:
    """Stems of the meaningful words (stopwords dropped), in order."""
    return [stem(t) for t in tokens(text) if t not in STOPWORDS]


def token_matches(term: str, word: str) -> bool:
    """True when `word` (from running text) is `term`, allowing attached و/ف/ب/ل/ك on the word."""
    term_stem = stem(term)
    if term_stem == stem(word):
        return True
    if len(term_stem) < MIN_STEM_CHARS:
        return False
    for count in range(1, MAX_PROCLITICS + 1):
        head, rest = word[:count], word[count:]
        if len(rest) >= MIN_STEM_CHARS and set(head) <= AR_PROCLITICS and stem(rest) == term_stem:
            return True
    return False


def _contains_run(needle: list[str], haystack: list[str]) -> bool:
    span = len(needle)
    return any(
        all(token_matches(needle[i], haystack[start + i]) for i in range(span))
        for start in range(len(haystack) - span + 1)
    )


def phrase_match(phrase: str, text: str) -> str:
    """'exact' when the phrase's words appear together in order, 'partial' when all of its
    meaningful words appear somewhere, otherwise 'none'."""
    needle, haystack = tokens(phrase), tokens(text)
    if not needle or not haystack:
        return "none"
    if _contains_run(needle, haystack):
        return "exact"
    meaningful = [t for t in needle if t not in STOPWORDS] or needle
    if all(any(token_matches(t, word) for word in haystack) for t in meaningful):
        return "partial"
    return "none"


def similarity(a: str, b: str) -> float:
    """Jaccard overlap of the two texts' meaningful stems (0 to 1)."""
    left, right = set(content_tokens(a)), set(content_tokens(b))
    if not left or not right:
        return 0.0
    return len(left & right) / len(left | right)


def slugify_ascii(text: str) -> str:
    """ASCII id from any text: Arabic is transliterated letter by letter, the rest lowercased."""
    out = []
    for char in strip_marks(text or "").lower():
        if char in _TRANSLIT:
            out.append(_TRANSLIT[char])
        elif char.isascii() and char.isalnum():
            out.append(char)
        else:
            out.append("-")
    slug = re.sub(r"-+", "-", "".join(out)).strip("-")
    if len(slug) > SLUG_MAX_CHARS:
        slug = slug[:SLUG_MAX_CHARS].rsplit("-", 1)[0]
    return slug


def normalize_url(url: str) -> str:
    """Comparable URL for SERP overlap: no scheme, www/m., fragment, trailing slash or tracking params.

    Identity params are kept so two different YouTube videos (/watch?v=...) don't look like one URL.
    """
    parts = urlsplit((url or "").strip())
    host = parts.netloc.lower()
    for prefix in ("www.", "m."):
        if host.startswith(prefix):
            host = host[len(prefix):]
    path = unquote(parts.path).rstrip("/").lower()
    kept = sorted((k, v) for k, v in parse_qsl(parts.query) if k.lower() in IDENTITY_PARAMS)
    return f"{host}{path}" + (f"?{urlencode(kept)}" if kept else "")


def url_path(url: str) -> str:
    return unquote(urlsplit(url or "").path).lower() or "/"


def url_query(url: str) -> str:
    return urlsplit(url or "").query.lower()


def host_of(value: str) -> str:
    """Bare host from a domain or URL: 'https://www.site.com/ar/' -> 'site.com'."""
    raw = (value or "").strip().lower()
    host = urlsplit(raw).netloc if "://" in raw else raw.split("/")[0]
    host = host.split(":")[0]
    return host[4:] if host.startswith("www.") else host


def registered_domain(domain: str) -> str:
    """'www.amazon.sa' -> 'amazon.sa'; 'blog.example.co.uk' -> 'example.co.uk' (good enough for lookups)."""
    host = (domain or "").lower().split(":")[0]
    for prefix in ("www.", "m."):
        if host.startswith(prefix):
            host = host[len(prefix):]
    labels = host.split(".")
    if len(labels) >= 3 and labels[-2] in {"co", "com", "org", "net", "gov", "edu", "ac"} and len(labels[-1]) == 2:
        return ".".join(labels[-3:])
    return ".".join(labels[-2:]) if len(labels) >= 2 else host
