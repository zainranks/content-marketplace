---
# ===== إعدادات بتقراها السكريبتات (YAML) — عدّل القيم، ما تغيّرش أسماء المفاتيح =====
name: {{name}}
domain: {{domain}}
language_code: {{language_code}}   # كود اللغة في DataForSEO (ar, en, ...)
location_code: {{location_code}}   # كود الدولة في DataForSEO (مصر 2818 · السعودية 2682 · الإمارات 2784)
device: mobile                     # السيرب بيتسحب موبايل افتراضيًا
default_content_type: blog_post

# معايير الكتابة: default (القواعد العامة وقوالب البلجن) أو seo-acuity (معايير SEO Acuity: بلوبرنت ثابت،
# خطة قبل الكتابة في البريف، Take Away وCTA وFAQ، وفحوصات أسلوب وهيكل)
writing_standards: {{writing_standards}}
# الروابط الداخلية في المقالات: true أو false. لو اتشالت: true (إرشادات الكتابة ما بتقبلش مقال من غير روابط داخلية).
# false = البريف من غير روابط داخلية والمقال ما فيهوش روابط ومفيش تقرير يتامى (orphans)
{{internal_links_line}}

# استيراد الماستر شيت (اختياري): الأمر `content-agent import mastersheet <ملف أو لينك>`
# دور الصفحة: money (صفحة تحويل) أو informational (محتوى معلوماتي). الأولوية لبداية الرابط، وبعدها التبويب
# لو الدور مش معروف الصفحة بتتحط في reports/import.md تحت "دور غير معروف"
page_roles: {}
# مثال: page_roles: {money: ["/courses/"], informational: ["/blog/"]}
tab_roles: {}
# مثال: tab_roles: {Courses: money}
# كلمات في خلية بتدل إن الصفحة موجودة فعلًا (الافتراضي: existing, existing page, صفحة موجودة)
# existing_marker: [existing, live]
# تبويبات بتتخطى (الافتراضي: redirection, All old Urls, Template, Sheet2, Writer)
# skip_tabs: [redirection, Template]
# روابط بتتخطى (الافتراضي: الصفحة الرئيسية "/" بس)
# skip_urls: ["/", "/about/"]
# قالب الصفحة حسب بداية الرابط (اسم ملف في formats/)، وأكواد الـ CTA (بيستخدمهم تجهيز البريفات لاحقًا)
page_templates: {}
# مثال: page_templates: {"/courses/": course-page}
cta_codes: {}
# مثال: cta_codes: {default: "[cta-courses]"}
# بوكس الـ CTA بتاع العميل (HTML) ومكتبة الفيديوهات (اختياري، مع seo-acuity): الكاتب بيحط بوكسين وفيديوهين
# في كل مقال، والإكسبورت بيحط كود البوكس مكان سطر [CTA box]. التفاصيل في niche-config.md
# cta_box: sources/cta-box.html
# videos: sources/videos.md

# أنواع المحتوى اللي الموقع يقدر يعملها. أي كيوورد السيرب بتاعها نوع غير دول = not a fit
# الأنواع الجاهزة: blog_post, service_page, product_page, category_page, landing_page, tool, video, forum, hub
supported_types: {{supported_types}}

# أنواع خاصة بالنيتش (اختياري). كل نوع محتاج قالب في formats/<id>.md جوه فولدر النيتش
custom_types: []
# مثال:
# custom_types:
#   - id: text_page
#     label: صفحة نص
#     intent: informational
#     title_patterns: ["مكتوبة", "كاملة"]     # كلمات في عنوان النتيجة بتدل على النوع
#     url_patterns: ["/surah/"]               # أجزاء من الرابط بتدل على النوع
#     domains: ["quran.com"]                  # دومينات صفحاتها دايمًا من النوع ده

# 3-5 منافسين أساسيين (دومين بس)
competitors: {{competitors}}

# أسماء البراندات: براندك وبراندات المنافسين بكل صيغها (عربي وإنجليزي).
# أي كلمة فيها اسم من دول بتتستبعد من تحليل الفجوة (gap) لأنها بحث عن براند مش عن موضوع.
# مثال: brand_terms: ["اسم موقعك", "yoursite", "اسم المنافس"]
brand_terms: []

# حدود الأرقام. سيبها فاضية عشان تاخد القيم الافتراضية، أو اكتب اللي عايز تغيّره بس
thresholds: {}
# مثال:
# thresholds:
#   min_search_volume: 10            # أقل حجم بحث مقبول
#   semantic_coverage: 0.85          # حد التغطية السيمانتك في المراجعة
#   min_shared_urls: 4               # عدد اللينكات المشتركة عشان كيووردين يبقوا صفحة واحدة
#   type_dominance_share: 0.60       # نسبة الوزن اللي تخلّي نوع الصفحة معتمد
#   classification_max_age_days: 60  # بعدها البريف يعيد فحص السيرب
#   serp_cache_ttl_days: 30

# فحص صحة المعلومات (اختياري لكن مهم جدًا في النيتشات الحساسة). التفاصيل في docs/fact-check.md
fact_check: {}
# مثال (نيتش القرآن):
# fact_check:
#   corpora:
#     - id: quran
#       file: sources/quran-uthmani-qurancom.txt  # sura|aya|text: `content-agent niche quran-corpus` (Quran.com, full tashkeel)
#       exact: true                               # every quoted verse is the Quran.com text, character for character
#       quote_pattern: "﴿(?P<text>[^﴾]+)﴾"
#       citation_pattern: "\\[(?P<name>[^:\\]]+):\\s*(?P<ref>[0-9٠-٩\\-–، ,]+)\\]"
#       names_file: sources/surah-names.csv       # name,key
#       require_citation: true
#   rules:
#     - id: hadith-source
#       severity: error
#       trigger_patterns: ["قال رسول الله", "قال النبي", "عن النبي", "في الحديث"]
#       require_patterns: ["رواه\\s+\\S+", "متفق عليه", "صحيح|حسن|ضعيف"]
#       message: "حديث من غير مصدر أو درجة"
#   reference_links:                               # لينك لكل آية أو حديث على صفحته بالظبط
#     - id: quran-link
#       citation_pattern: "\\((?:Quran|Qur.an)\\s+(?P<name>\\d{1,3}):(?P<ref>[0-9\\-–]+)"
#       names_file: sources/surah-names.csv
#       link_patterns: ["quran\\.com/(?P<name>\\d{1,3})/(?P<ref>[0-9\\-]+)"]
#       link_example: "https://quran.com/{key}/{ref}"
---
# Niche: {{name}}

> الجزء اللي فوق إعدادات للسكريبتات. الجزء اللي تحت بيقراه الكاتب والمراجِع (الإيجنتس) قبل أي مقال.
> اكتب كل قسم بوضوح. القسم الفاضي معناه مفيش قاعدة.

## الجمهور

## التون والأسلوب

## المصادر المعتمدة
{{sources_note}}
## قواعد صارمة

## ممنوعات

## CTA الافتراضي
{{cta_note}}

## أمثلة لكتابة ممتازة
