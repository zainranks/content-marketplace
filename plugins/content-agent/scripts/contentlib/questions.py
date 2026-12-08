"""What a person must answer for a page (plan Task 13), kept apart from the facts the system knows.

`for_page` returns the facts read from `briefs/<id>.data.json` (never asked) and the questions, each with
a suggestion and where it comes from. Task 14 turns the lists of several pages into one interview round.
"""
from __future__ import annotations

from contentlib import brief_recheck, currentpage, fanout
from contentlib import writing_standards as ws
from contentlib.errors import UserFixableError
from contentlib.formats import MONEY_ROLE, template_for_page
from contentlib.niche import Niche

CTA_DEFAULT_KEY = "default"
TEMPLATE_QUESTION = "template"
NO_TEMPLATE = "wait"
# answers that mean "wait for a template" (spec §6.3), compared after strip + casefold
WAIT_ANSWERS = (NO_TEMPLATE, "نستنى", "استنى", "ننتظر", "انتظر")
WAITING_FOR_TEMPLATE = (
    "template: الشخص اختار نستنى قالب للصفحة دي (wait)، فالبريف مايتوافقش عليه ومفيش كتابة. الحل: "
    "content-agent template capture <url> --name <name>، واربط بداية رابط الصفحة بالقالب في page_templates "
    "في niche.md، والشخص يوافق على القالب؛ أو اسأل الشخص تاني لو عايز service-page."
)

OUTLINE_CURRENT_PAGE, OUTLINE_SERP, OUTLINE_FORMAT = "current_page", "serp_headings", "format"

SOURCE_PERSON = "person"  # nothing to suggest: only the person knows
# shown with the suggestion the model drafts for a person-only question (the person decided every question
# carries a suggestion; this one is a draft from the facts, not the client's own knowledge)
DRAFT_LABEL = "مسودة من الحقائق مش من العميل: استبدلها باللي العميل بس يعرفه (خبرته، عرضه، أسعاره، أرقامه الحقيقية)"
SOURCE_SERP = "serp_check"
SOURCE_NICHE = "niche"
SOURCE_MAP = "map"

CLASSIFICATION_CHOICE = "classification_choice"

# (id, Arabic question) in the order they are asked.
_ANGLE = ("angle", "إيه الزاوية اللي عايز المقال يتميّز بيها عن اللي في النتائج؟")
_GAIN = ("information_gain", "إيه المعلومة أو الخبرة الأصلية اللي عندك وما تلاقيهاش عند المنافسين؟")
_CTA = ("cta", "عايز القارئ يعمل إيه في آخر الصفحة (الدعوة لاتخاذ إجراء)؟")
_SOURCES = ("sources", "إيه المصادر أو المراجع اللي تعتمد عليها؟")
_FORBIDDEN = ("forbidden", "في كلام أو ادعاءات ممنوع تتقال في الصفحة؟")
_TONE = ("tone", "إيه نبرة الصوت المطلوبة للصفحة دي؟ اختار واحدة بس: " + "، ".join(ws.TONES))
_OFFER = ("offer", "إيه العرض أو الخدمة اللي الصفحة بتبيعها بالظبط، ولمين؟")
_PRICING = ("pricing_proof", "إيه الأسعار أو الأدلة (أرقام، عملاء، نتايج) اللي تتذكر في الصفحة؟")
_OBJECTIONS = ("objections", "إيه اعتراضات العميل المعتادة اللي لازم الصفحة ترد عليها؟")
_TEMPLATE = (TEMPLATE_QUESTION, "تستخدم أنهي قالب لصفحة الخدمة دي؟")
_SOURCE_CONTENT = ("source_content", "فين المحتوى اللي العميل مدّاه (ملف أو رابط) ونكتب منه الصفحة؟")
_CTA_CODE = ("cta_code", "إيه كود الدعوة لاتخاذ إجراء (CTA) اللي يتحط في الصفحة؟")
_CLASSIFICATION = (CLASSIFICATION_CHOICE, "نتيجة جوجل اختلفت عن نوع الصفحة في الخريطة: نمشي على اللي جوجل بيعرضه "
                   "(reclassify) ولا نفضل على المخطط (keep)؟")

INFORMATIONAL_SET = (_ANGLE, _GAIN, _CTA, _SOURCES, _FORBIDDEN)
MONEY_SET = (_TEMPLATE, _OFFER, _PRICING, _OBJECTIONS, _SOURCE_CONTENT, _CTA_CODE)


def _question(spec: tuple[str, str], source: str = SOURCE_PERSON, prefill: str | None = None,
              options: tuple[str, ...] | None = None) -> dict:
    """One question; `options` (only when the answer must be one of a fixed set) is shown with its choices."""
    asked = {"id": spec[0], "ask_ar": spec[1], "suggestion_source": source, "prefill": prefill}
    asked = {**asked, "suggestion_label": DRAFT_LABEL} if source == SOURCE_PERSON else asked
    return {**asked, "options": list(options)} if options else asked


def require_data(data: object, page_id: str) -> dict:
    """The page's data.json, or the error that says which page needs `brief data`."""
    if not isinstance(data, dict):
        raise UserFixableError(f"No research for '{page_id}': run `content-agent brief data {page_id}` first.")
    return data


def is_wait(answer: object) -> bool:
    """True when the template answer says to wait for a template."""
    return isinstance(answer, str) and answer.strip().casefold() in WAIT_ANSWERS


def _needs_classification_choice(data: dict | None) -> bool:
    return brief_recheck.needs_decision((data or {}).get("classification_check") or {})


def _money_questions(niche: Niche, page: dict) -> list[dict]:
    template = template_for_page(niche, page)
    return [
        _question(_TEMPLATE, SOURCE_NICHE, template or NO_TEMPLATE),
        _question(_OFFER), _question(_PRICING), _question(_OBJECTIONS),
        _question(_SOURCE_CONTENT, SOURCE_MAP, page.get("client_doc") or None),
        _question(_CTA_CODE, SOURCE_NICHE, niche.cta_codes.get(CTA_DEFAULT_KEY)),
    ]


def _informational_questions(niche: Niche, data: dict | None) -> list[dict]:
    cta_prefill = niche.cta_codes.get(CTA_DEFAULT_KEY)
    asked = [_question(spec, SOURCE_NICHE, cta_prefill) if spec is _CTA else _question(spec)
             for spec in INFORMATIONAL_SET]
    return [*asked, _question(_CLASSIFICATION, SOURCE_SERP)] if _needs_classification_choice(data) else asked


def _outline_from(data: dict) -> str:
    if data.get("current_page"):
        return OUTLINE_CURRENT_PAGE
    return OUTLINE_SERP if data.get("common_headings") else OUTLINE_FORMAT


def _facts(niche: Niche, page_id: str, data: dict | None) -> dict:
    found = data or {}
    serp = found.get("serp") or {}
    return {"length": found.get("length"), "format": found.get("format"), "outline_from": _outline_from(found),
            "paa": list(serp.get("paa") or []), "fanout": fanout.load(niche, page_id),
            "snippet": serp.get("snippet"), "current_page": found.get("current_page")}


def for_page(niche: Niche, page: dict, data: dict | None) -> dict:
    """The facts and the questions for one page (nothing is written)."""
    money = page.get("page_role") == MONEY_ROLE
    asked = _money_questions(niche, page) if money else _informational_questions(niche, data)
    if ws.is_seo_acuity(niche):
        asked = [*asked, _question(_TONE, options=ws.TONES)]
    return {"page_id": page["id"], "page_role": page.get("page_role") or "informational",
            "update": currentpage.is_rewrite(page), "facts": _facts(niche, page["id"], data), "questions": asked}
