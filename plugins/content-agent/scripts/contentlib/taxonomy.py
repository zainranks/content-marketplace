"""Labels used across the pipeline (plan section 5.2). Niche-specific types are added from niche.md."""
from __future__ import annotations

INTENTS = ("informational", "commercial", "transactional", "navigational")

# Types a site can build.
CONTENT_TYPES = (
    "blog_post", "service_page", "product_page", "category_page", "landing_page",
    "tool", "video", "forum", "hub",
)
# Types we see in SERPs but never build; a SERP they dominate is the wrong intent for content.
OBSERVED_ONLY_TYPES = ("homepage", "social", "directory")

CONTENT_FORMATS = ("guide", "how_to", "listicle", "what_is", "comparison", "review", "news", "template")
DEFAULT_FORMAT = "guide"
TYPES_WITH_FORMATS = ("blog_post",)
COMMERCIAL_FORMATS = ("listicle", "review", "comparison")
UNKNOWN = "unknown"

TYPE_INTENT = {
    "service_page": "transactional",
    "product_page": "transactional",
    "category_page": "transactional",
    "landing_page": "commercial",
    "directory": "commercial",
    "tool": "informational",
    "video": "informational",
    "forum": "informational",
    "hub": "informational",
    "social": "informational",
    "homepage": "navigational",
}

STATUSES = ("proposed", "planned", "briefed", "written", "published", "needs_rewrite")
STATUS_TRANSITIONS = {
    "proposed": ("planned",),
    "planned": ("briefed",),
    "briefed": ("written", "planned"),
    "written": ("published", "briefed"),
    "published": ("needs_rewrite",),
    "needs_rewrite": ("briefed", "published"),  # back to published: a person judged no rewrite is needed
}

PAGE_ROLES = ("hub", "core", "supporting")


def page_kind(content_type: str, content_format: str | None = None) -> str:
    """`type/format` for page types that have formats, the bare type for every other page."""
    return f"{content_type}/{content_format}" if content_type in TYPES_WITH_FORMATS and content_format else content_type


def intent_for(content_type: str, content_format: str = "", custom_intents: dict[str, str] | None = None) -> str:
    """Search intent implied by a page type (and by the format, for articles)."""
    if custom_intents and content_type in custom_intents:
        return custom_intents[content_type]
    if content_type == "blog_post":
        return "commercial" if content_format in COMMERCIAL_FORMATS else "informational"
    return TYPE_INTENT.get(content_type, "")
