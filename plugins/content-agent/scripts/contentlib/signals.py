"""Pattern tables for SERP classification (plan §5.3, tables A and B).

General web knowledge only: nothing here belongs to one niche (niche page types come from
`custom_types` in niche.md). Text patterns run on `textutils.normalize_text` output: lowercase,
Arabic letters unified (أ→ا, ة→ه, ى→ي), punctuation removed. `references/classification-rules.md`
in the validate-keywords skill explains every table in prose.
"""
from __future__ import annotations

import re

# ---- Sites. Registered domains; marketplace names match the first label (amazon.sa, amazon.eg).
MARKETPLACE_NAMES = {
    "amazon", "noon", "jumia", "ebay", "aliexpress", "temu", "etsy", "walmart", "trendyol",
    "desertcart", "ubuy", "opensooq", "dubizzle", "haraj", "olx", "bayut", "propertyfinder",
    "aqarmap", "souq", "shein",
}
RETAILER_DOMAINS = {
    "extra.com", "jarir.com", "sharafdg.com", "carrefourksa.com", "carrefouregypt.com",
    "carrefouruae.com", "luluhypermarket.com", "btech.com", "2b.com.eg", "raneen.com",
    "namshi.com", "centrepointstores.com", "homecentre.com", "xcite.com", "virginmegastore.ae",
    "virginmegastore.sa", "nahdionline.com", "al-dawaa.com", "bestbuy.com", "target.com",
    "homedepot.com", "currys.co.uk", "argos.co.uk", "johnlewis.com", "ikea.com", "panda.com.sa",
}
FORUM_DOMAINS = {
    "reddit.com", "quora.com", "stackexchange.com", "stackoverflow.com", "hsoub.com",
    "ejaaba.com", "answers.com", "zhihu.com",
}
FORUM_HOST_PREFIXES = ("forum.", "forums.", "community.")
VIDEO_DOMAINS = {"youtube.com", "youtu.be", "tiktok.com", "vimeo.com", "dailymotion.com"}
SOCIAL_DOMAINS = {
    "facebook.com", "instagram.com", "x.com", "twitter.com", "linkedin.com", "pinterest.com",
    "snapchat.com", "threads.net", "t.me", "telegram.org",
}
REFERENCE_DOMAINS = {"wikipedia.org", "britannica.com", "wiktionary.org", "almaany.com"}
DIRECTORY_DOMAINS = {
    "yelp.com", "yellowpages.com", "yellowpages.ae", "tripadvisor.com", "clutch.co", "goodfirms.co",
    "designrush.com", "sortlist.com", "trustpilot.com", "g2.com", "capterra.com", "foursquare.com",
    "daleeli.com", "yellowpages.com.eg", "yellowpages-uae.com", "cybo.com",
}
PUBLISHER_DOMAINS = {
    "nytimes.com", "forbes.com", "cnet.com", "techradar.com", "rtings.com", "tomsguide.com",
    "goodhousekeeping.com", "seriouseats.com", "wikihow.com", "healthline.com", "webmd.com",
    "mawdoo3.com", "almrsal.com", "sayidaty.net", "arageek.com", "webteb.com", "altibbi.com",
    "youm7.com", "masrawy.com", "alarabiya.net", "aljazeera.net", "sabq.org", "okaz.com.sa",
    "albayan.ae", "emaratalyoum.com", "bbc.com", "cnn.com", "theguardian.com", "medium.com",
}

# ---- URL paths (matched on the decoded, Arabic-normalized path).
PRODUCT_PATH = re.compile(
    r"/(?:products?|p|dp|item|pd|sku|gp/product|product-page|منتج)/[^/]+"
    r"|/p-?\d{5,}/?$|-p-\d+|/n\d+[a-z]/p/?$|-\d{6,}\.html$"
)
CATEGORY_PATH = re.compile(
    r"/(?:collections?|category|categories|product-category|cat|catalog|catalogue|department|"
    r"departments|browse|shop|store|brands?|search|zgbs|bestsellers|تصنيف|تصنيفات|قسم|اقسام)(?:/|$)"
    r"|/(?:c|b|s)/[^/]+|/s$|/c\d{5,}/?$"
)
SEARCH_QUERY = re.compile(r"(?:^|&)(?:k|q|query|search|keyword|s)=")
HUB_PATH = re.compile(r"/(?:tags?|topics?|archives?|sections?|hub|series|وسم|وسوم|موضوعات|ملف|ملفات)(?:/|$)")
ARTICLE_PATH = re.compile(
    r"/(?:blogs?|news|articles?|guides?|learn|magazine|insights|resources|stories|posts?|how-to|tips|"
    r"reviews?|journal|knowledge|academy|wiki|fatwa|fatwas|fatawa|answers?|questions?|qa|"
    r"مقالات|مقال|مدونه|المدونه|اخبار|نصايح|فتوي|فتاوي|سوال|اسيله)(?:/|$)"
    r"|/20\d{2}/\d{1,2}/"
)
SERVICE_PATH = re.compile(r"/(?:services?|solutions?|our-services|what-we-do|خدمات|خدمه|خدماتنا)(?:/|$)")
TOOL_PATH = re.compile(r"/(?:tools?|calculators?|converters?|generators?|حاسبه|ادوات)(?:/|$)")
_LANGUAGE_SEGMENT = r"[a-z]{2}(?:[-_][a-z]{2})?"  # /ar, /en-us: a language root is still the homepage
HOMEPAGE_PATH = re.compile(
    rf"^/(?:{_LANGUAGE_SEGMENT}(?:/{_LANGUAGE_SEGMENT})?/?)?$|^/(?:index\.(?:html?|php)|home)/?$"
)
FILE_PATH = re.compile(r"\.(?:pdf|docx?|xlsx?|pptx?|zip|rar|mp3|mp4)$")

# ---- Titles.
COMMERCE_TITLE = re.compile(
    r"\b(?:buy|shop|price|prices|sale|deals?|order|discount|offers?)\b|اشتري|تسوق|سعر|اسعار|عروض|خصم|اطلب"
)
SERVICE_TITLE = re.compile(
    r"\b(?:services?|agency|company|contractors?|consult(?:ant|ing|ancy)|repair|maintenance|"
    r"installation|cleaning|near me|hire)\b|شركه|شركات|خدمه|خدمات|مكتب|صيانه|تركيب|تنظيف|موسسه|مقاول"
)
TOOL_TITLE = re.compile(r"\b(?:calculator|converter|generator|checker|estimator)\b|حاسبه|محول|مولد")
CTA_TITLE = re.compile(
    r"\b(?:sign up|free trial|get started|book a demo|request a quote|download now)\b"
    r"|سجل الان|احجز الان|اشترك الان|اطلب الان|ابدا الان"
)

# ---- Article formats (plan table B). Order matters: the first match wins.
STARTS_HOW_TO = re.compile(r"^(?:how to|how do|كيف|كيفيه|طريقه)\b")
STARTS_WHAT_IS = re.compile(r"^(?:what is|what are|ما هو|ما هي|ما معني)\b")
CHOICE_WORD = re.compile(r"(?<!\w)(?:ايهما|ايهم)(?!\w)")
OR_WITH_CHOICE = re.compile(r"(?:افضل|احسن).*(?<!\w)ام(?!\w)|(?<!\w)ام(?!\w).*(?:افضل|احسن)")
FORMAT_PATTERNS = (
    ("comparison", re.compile(r"\bvs\b|\bversus\b|\bcompar(?:e|ed|ison)\b|مقارنه|الفرق بين")),
    ("listicle", re.compile(r"^\d+\s|\b(?:best|top|cheapest)\b|\bways to\b|افضل|احسن|اشهر|اقوي|ارخص|اهم \d+")),
    ("review", re.compile(r"\breviews?\b|\breviewed\b|\btested\b|\bhands on\b|مراجعه|تقييم|تجربتي|تجربه")),
    ("how_to", re.compile(r"\bhow to\b|\bstep by step\b|\bsteps to\b|\btutorial\b|(?<!\w)كيف|كيفيه|طريقه|خطوات")),
    ("what_is", re.compile(r"\bwhat (?:is|are)\b|\bmeaning\b|\bdefinition\b|ما هو|ما هي|معني|تعريف|ما المقصود")),
    ("guide", re.compile(
        r"\bguide\b|\bultimate\b|\bcomplete\b|\beverything you need\b|\bexplained\b"
        r"|دليل|شامل|كل ما تريد معرفته|كل ما تحتاج")),
    ("news", re.compile(r"\bannounce[sd]?\b|\blaunch(?:es|ed)?\b|\bbreaking\b|اخبار|عاجل")),
    ("template", re.compile(r"\btemplates?\b|\bsamples?\b|قالب|قوالب|نموذج|نماذج|صيغه")),
)
FORMATS_WITH_STRONG_TITLES = ("how_to", "what_is", "guide", "comparison", "review", "news", "template")

# ---- Content angles (plan §5.2): id, Arabic label, English label, pattern.
ANGLES = (
    ("beginners", "للمبتدئين", "for beginners", re.compile(r"مبتدي|\bbeginners?\b|\bfor dummies\b")),
    ("kids", "للأطفال", "for kids", re.compile(r"للاطفال|الاطفال|للصغار|\bkids\b|\bchildren\b")),
    ("budget", "رخيص", "budget", re.compile(
        r"رخيص|ارخص|اقتصادي|باقل سعر|\bcheap\b|\baffordable\b|\bbudget\b|\bunder \d+")),
    ("fast", "سريع", "fast", re.compile(r"سريع|بسرعه|في دقايق|\bfast\b|\bquick(?:ly)?\b|\bin \d+ (?:minutes|days)\b")),
    ("step_by_step", "خطوة بخطوة", "step by step", re.compile(r"خطوه بخطوه|بالخطوات|\bstep by step\b")),
    ("free", "مجاني", "free", re.compile(r"مجانا|مجاني|\bfree\b")),
    ("with_pictures", "بالصور", "with pictures", re.compile(r"بالصور|\bwith (?:pictures|photos)\b")),
    ("at_home", "في المنزل", "at home", re.compile(r"في المنزل|في البيت|\bat home\b")),
    ("easy", "بسهولة", "easy", re.compile(r"بسهوله|\beasy\b|\beasily\b")),
    ("pdf", "PDF", "PDF", re.compile(r"\bpdf\b")),
)
YEAR = re.compile(r"\b(20\d{2})\b")

# ---- SERP features (plan table A): what each one points to.
LOCAL_FEATURES = ("local_pack", "map", "local_services")
SHOPPING_FEATURES = ("shopping", "popular_products", "commercial_units", "product_considerations")
