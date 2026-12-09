"""Writing-standards profiles: which rules a niche's articles are written and reviewed by.

`niche.md` picks one with `writing_standards:` — `default` (general-rules.md and the plugin's format
templates) or `seo-acuity` (the SEO Acuity Content Writing Standards: its blueprint, its brief plan,
its style rules and its QA checklist). Every stage reads the profile's constants from here, so the
brief, the writer's templates, the scripts' checks and the reviewer agree on one set of numbers and ids.
"""
from __future__ import annotations

DEFAULT = "default"
SEO_ACUITY = "seo-acuity"
PROFILES = (DEFAULT, SEO_ACUITY)
RULES_FILES = {  # relative to the plugin root; the brief names the one its writer must read
    DEFAULT: "skills/write-content/references/general-rules.md",
    SEO_ACUITY: "skills/write-content/references/standards/seo-acuity.md",
}

# ------------------------------------------------------------------ article types (standards §3, §13)

INFORMATIONAL = "informational"
COMPARISON = "comparison"
HOW_TO = "how-to"
COMMERCIAL = "commercial-service"
ARTICLE_TYPES = (INFORMATIONAL, COMPARISON, HOW_TO, COMMERCIAL)
FORMAT_ARTICLE_TYPE = {
    "what_is": INFORMATIONAL, "hub": INFORMATIONAL, "listicle": INFORMATIONAL, "review": INFORMATIONAL,
    "comparison": COMPARISON, "how_to": HOW_TO, "guide": HOW_TO, "service_page": COMMERCIAL,
}
TONES = ("formal-specialist", "friendly", "motivational")

# ------------------------------------------------------------------ the blueprint's closing sections (§6)

HARD_CTA_SECTION = "hard_cta"
CONCLUSION_SECTION = "conclusion"
FAQ_SECTION = "faq"
SOURCES_SECTION = "sources"
CLOSING_SECTIONS = (HARD_CTA_SECTION, CONCLUSION_SECTION, FAQ_SECTION, SOURCES_SECTION)  # in this order

CTA_PLACEHOLDER = "[CTA button placeholder]"
MARKETING_IMAGE = "[image: marketing visual]"
MARKER_PREFIXES = ("image:", "infographic:")  # [image: …], [infographic: …]
FIXED_MARKERS = ("customer review screenshot", "CTA button placeholder", "product/service")

# ------------------------------------------------------------------ numbers (§5, §6, §9, §11)

WORDS_PER_LINE = 20  # the standards count lines; a line of a Google Doc holds about this many words
PARAGRAPH_MAX_LINES = 3
PARAGRAPH_MAX_WORDS = PARAGRAPH_MAX_LINES * WORDS_PER_LINE
FAQ_ANSWER_MAX_LINES = 4
FAQ_ANSWER_MAX_WORDS = FAQ_ANSWER_MAX_LINES * WORDS_PER_LINE
BULLET_MAX_WORDS = 30  # "bullets only for points shorter than about 1.5 lines"
INTRO_MAX_PARAGRAPHS = 4
TAKEAWAY_MIN_BULLETS, TAKEAWAY_MAX_BULLETS = 3, 5
FAQ_MIN_QUESTIONS, FAQ_MAX_QUESTIONS = 3, 6
DEFINITION_MIN_WORDS, DEFINITION_MAX_WORDS = 40, 55
INFORMATION_GAIN_MIN_ITEMS = 3
TOPIC_TERMS_MIN, TOPIC_TERMS_MAX = 10, 15
AUDIENCE_TERMS_MIN, AUDIENCE_TERMS_MAX = 5, 10
SOFT_CTA_MIN, SOFT_CTA_MAX = 2, 3
OBJECTIONS_MIN, OBJECTIONS_MAX = 2, 3
RESEARCH_PAGES_MAX = 10
TERMS_MIN_SHARE = 0.8  # share of the brief's topic_terms and audience_terms the article must use
# The team's writing guide (2026-12-09): the floor range per article type; a competitor target may be longer,
# except a commercial-service page, which stays within its ceiling.
LENGTH_FLOOR: dict[str, tuple[int, int]] = {
    INFORMATIONAL: (1500, 2000), COMPARISON: (1500, 2000), HOW_TO: (2000, 3000), COMMERCIAL: (800, 1200),
}
LENGTH_CEILING_TYPES = (COMMERCIAL,)

# ------------------------------------------------------------------ banned language (§12)

BANNED_EN = (
    "realm", "tapestry", "delve", "embark", "game-changer", "unlock", "landscape", "robust", "leverage",
    "paradigm", "navigate the world of", "in today's fast-paced",
)
BANNED_AR = (
    "في عالمنا المتسارع", "مما لا شك فيه", "لا يخفى على أحد", "غني عن التعريف", "نقلة نوعية",
    "حجر الزاوية", "آفاق جديدة",
)

# ------------------------------------------------------------------ the reviewer's criteria (§8, §10, §11, §14)

PRESENCE = "presence"  # pass: true needs a quote that shows it; pass: false needs none
VIOLATION = "violation"  # pass: false needs a quote of the offending text; pass: true needs none
CRITERIA: dict[str, tuple[str, str]] = {
    "intent_match": (VIOLATION, "the article answers the brief's search_intent_statement and nothing off-topic"),
    "entity_definitions": (PRESENCE, "key concepts are defined in one '[X] is [Y]' sentence, early"),
    "chunk_self_sufficiency": (VIOLATION, "each paragraph makes sense read alone, without robotic repetition"),
    "one_question_per_section": (VIOLATION, "each section answers exactly one question, then stops"),
    "signpost_headings": (VIOLATION, "every heading explains itself, carries the topic term, no metaphor"),
    "answer_first": (VIOLATION, "a question heading is answered by the first sentence below it"),
    "expert_detail": (PRESENCE, "every major section has an expert-level, non-generic detail"),
    "practitioner_detail": (PRESENCE, "a common mistake, decision criterion or implementation note"),
    "originality_signal": (PRESENCE, "the brief's originality_signal is in the article"),
    "information_gain_items": (PRESENCE, "every information_gain_items entry of the brief is in the article"),
    "soft_ctas": (PRESENCE, "2-3 benefit-led soft mentions of the client's offer in the body"),
    "objections_defused": (PRESENCE, "the brief's objections are answered in the body or the FAQ"),
    "hard_cta_heading": (VIOLATION, "the hard CTA heading is a command verb that names the value"),
    "single_tone": (VIOLATION, "one tone (the brief's) and one language throughout"),
    "no_fake_proof": (VIOLATION, "no invented urgency, scarcity, reviews, testimonials or numbers"),
    "answers_directly": (PRESENCE, "the intro's first paragraph answers the main question directly, before any hook"),
    "no_padding": (VIOLATION, "no paragraph repeats a point or fills space without new information"),
    "no_hype": (VIOLATION, "no hype, filler or figurative language (for example رحلة or عالم as metaphors)"),
    "conclusion_takeaway": (PRESENCE, "the conclusion states the Take Away message: what the reader should "
                                      "leave with, not only a recap"),
}


def is_seo_acuity(niche: object) -> bool:
    return getattr(niche, "writing_standards", DEFAULT) == SEO_ACUITY


def internal_links_default(_profile: str) -> bool:
    """Every profile keeps internal links on: the team's writing guide does not accept an article without them."""
    return True


def article_type_for(format_id: str) -> str | None:
    return FORMAT_ARTICLE_TYPE.get(format_id)
