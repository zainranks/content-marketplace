# blog-images

بلجن بتعمل صور المقال كاملة لأي عميل من **البراند كيت** بتاعه: **صورة featured** (ومعاها نسخة Open Graph)
و**2 لـ 4 صور جوه المقال**. الصور كلها illustration، مفيش صور واقعية، وبتطلع بخط البراند وألوانه،
وبتتفحص، وبتتسلّم WebP ومعاها الـ alt text ومكان كل صورة تحت أنهي عنوان.

## بتشتغل إزاي

```text
المقال ← plan.json ← رسم SVG أو برومبتس لموديل صور ← اختيار أحسن نسخة ← تركيب على قالب البراند + فحص ← مراجعة ← تسليم
```

- **النص والحروف العربي واللوجو عمرهم ما بيتولّدوا بالذكاء الاصطناعي.** الكود هو اللي بيكتبهم بخط البراند،
  عشان كده مفيش حروف غلط.
- كل صورة ليها طريقة بتتحدد من الأول:
  - **رسم:** Claude بيرسمها SVG. ده بينفع للصور الـ flat زي الأيقونات والخطوات والمقارنات.
  - **موديل:** بتحتاج موديل صور، زي مشاهد 3D فيها شخصيات.
- **الشغل مايخلصش غير لما الطقم كله يبقى جاهز.** لو صورة ناقصة، أول سطر في التسليم بيقول "جاهز X من Y".

## التثبيت (مرة واحدة)

المتطلبات على جهاز كل عضو: **Claude Code** و**Node.js 20+** و**Google Chrome**.

```text
/plugin marketplace add zainranks/content-marketplace
/plugin install blog-images@content-marketplace
```

اقفل Claude Code وافتحه تاني. أول مرة بتشغّل فيها البلجن، بتنزّل حاجتين صغيرين لوحدها (`playwright-core` و`yaml`).

## الاستخدام

افتح Claude Code **جوه فولدر العميل** وقول بكلامك:

- "اعمل صور للمقال ده: <لينك الجوجل دوك أو مسار الملف>"
- "اعمل براند كيت لعميل جديد من الجايدلاين ده: <PDF أو الموقع>"

## فولدر العميل

```text
<فولدر-العميل>/
  brand-kit/                       البراند كيت (مرة واحدة لكل عميل)
    brand.yaml                     الألوان والخطوط والستايلات والشخصيات والممنوعات وقالب الـ featured
    assets/                        اللوجو والخط وصور الشخصيات
    style-refs/                    صور الكاليبريشن اللي العميل وافق عليها
  blog-images/<slug-المقال>/       فولدر لكل مقال
    plan.json  prompts.md  source/  raw/  final/  manifest.json  qa.json  review.png
```

**البراند كيت مكانه فولدر العميل، مش البلجن،** لأن فيه حاجات ملك العميل، زي اللوجو وصور الشخصيات.
عشان التيم كله يوصل لكيت عميل، شاركوا فولدر العميل نفسه، على Drive أو ريبو private.

المواصفات: [`references/brand-kit-spec.md`](references/brand-kit-spec.md) (فيها خطوات إضافة عميل جديد والكاليبريشن)
و[`references/plan-spec.md`](references/plan-spec.md).

## الأوامر

Claude هو اللي بيشغّلها، بس دي هي لو احتجتها:

```text
blog-images prompts --kit <brand-kit> --job <فولدر المقال>
blog-images draw    --kit <brand-kit> --job <فولدر المقال> [--only featured,<id>]
blog-images compose --kit <brand-kit> --job <فولدر المقال> [--only featured,<id>]
blog-images test
```

## للمطورين

- الكود في `scripts/` (Node, ESM)، والـ tests في `tests/`، وبيتشغّلوا بـ `node --test`.
  أول مرة: `cd scripts && npm ci`.
- البراند كيت التجريبي `tests/fixtures/kit/` فيه خط Plus Jakarta Sans، وده متاح تحت رخصة SIL OFL 1.1،
  والرخصة في `tests/fixtures/kit/assets/OFL.txt`.
