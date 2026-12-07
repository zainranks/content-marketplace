# content-marketplace

ماركت بليس خاص بفريق المحتوى فيه بلجن واحدة: **content-agent**. البلجن بتشغّل الورك فلو كله لأي نيتش:
تحقق من الكيووردز من السيرب الحقيقي ← توبيكال ماب ← فجوة المنافسين ← بريف ← كتابة ← ريفيو بدرجات وفحص
معلومات ← أوديت للتغطية. وفي كل بوابة فيه **إنسان بيوافق**، والسكريبتات هي اللي بتحسب، مش الموديل.

الخطة الكاملة: [`PLAN.md`](PLAN.md) · التصميم التقني: [`docs/dev/DESIGN.md`](docs/dev/DESIGN.md) ·
فحص المعلومات: [`docs/fact-check.md`](docs/fact-check.md) · التغييرات: [`CHANGELOG.md`](CHANGELOG.md)

## المتطلبات (على جهاز كل عضو)

- Claude Code.
- [uv](https://docs.astral.sh/uv/) (مفضّل)، أو Python 3.10+ متسطب عليه `pyyaml` و`jsonschema`.
- Node.js (عشان `npx` يشغّل سيرفر DataForSEO MCP).
- `python3` بتاع الجهاز (حتى 3.9 ينفع) — الحارس (الهوك) بيشتغل بيه.
- حساب DataForSEO.

## التثبيت للفريق

الريبو ده private على GitHub، فكل عضو لازم يكون عامل `gh auth login` (أو عنده SSH key) عشان الكلون يشتغل.

```text
/plugin marketplace add <org>/content-marketplace
/plugin install content-agent@content-marketplace
```

(`<org>` = اسم الأورجنايزيشن على GitHub.) ممكن كمان تتحط في `.claude/settings.json` بتاع البروجكت عن
طريق `extraKnownMarketplaces` و`enabledPlugins` عشان تتعرض على أي حد يفتح الفولدر —
الشكل الدقيق في [توثيق الإعدادات](https://code.claude.com/docs/en/settings).

## الكريدنشيالز

في ملف الشِل بتاعك (`~/.zshrc` مثلًا)، **مش في الريبو أبدًا**:

```sh
export DATAFORSEO_LOGIN="..."
export DATAFORSEO_PASSWORD="..."
```

بعدها افتح Claude Code من جديد واتأكد: `content-agent doctor --online` (بيعرض الرصيد، ببلاش).
لو المتغيرات دي مش موجودة، السكريبتات بتاخد الحساب من إعدادات سيرفر `dataforseo` MCP في
`~/.claude.json` على جهازك (نفس الحساب اللي الـ MCP بتاعك شغّال بيه). مفيش كريدنشيالز بتتطبع أو بتتكتب في أي حتة.
الحساب ده بيشتغل مع السكريبتات بس: سيرفر الـ MCP بتاع البلجن (اللي الـ seo-researcher بيدوّر بيه) بياخد
المتغيرات من البيئة بس، فلو عايزه شغّال حط المتغيرين في الشِل.

## الورك فلو

كل مرحلة ليها سكيل. اكتب اسمها أو اطلب الحاجة بكلامك والسكيل المناسبة هتشتغل.

| المرحلة | السكيل | اللي بيحصل | مين بيوافق |
| :--- | :--- | :--- | :--- |
| A | `/content-agent:setup-niche` | فولدر النيتش و`niche.md` (اللغة، الدولة، الأنواع المدعومة، المنافسين) | — |
| B | `/content-agent:validate-keywords` | سيرب + حجم بحث + نوع الصفحة لكل كيوورد، اقتراح قرار، تقارير | `approve validation` |
| C | `/content-agent:build-topical-map` | بيلرز، كلسترز، صفحات، لينكات داخلية، أولويات | `approve map` |
| D | `/content-agent:gap-analysis` | كيووردز المنافسين اللي مش في الماب | `approve gap` |
| E | `/content-agent:content-brief` | قراءة السيرب + الأسئلة الثابتة + البريف | `approve brief:<page-id>` |
| F | `/content-agent:write-content` | الكاتب بيكتب على البريف والقالب | — |
| G | `/content-agent:review-content` | فحوصات + حكم أعمى + فحص معلومات، 3 جولات بالكتير | — |
| H | `/content-agent:coverage-audit` | نسبة التغطية، الصفحات الناقصة، تغيّر النية | `coverage keep` |
| — | `/content-agent:import-mastersheet` | الماستر شيت ← استيراد ← تحقق ← ماب (بالتقدير قبل أي صرف) | `approve validation` |
| — | `/content-agent:content-status` | فين وصلنا، إيه اللي مستني موافقة، الصرف | — |

### الأوتوبايلوت

`/content-agent:autopilot` بياخد صفحات (أو `--tab` أو `--cluster` أو `--next N`) ويمشّيها من الماب لحد صفحة
متراجعة ومتصدّرة: بحث لكل صفحة ← **رسالة أسئلة واحدة** لكل الصفحات ← إجاباتك ← سطر موافقة واحد
← بريف وفحص ← كتابة ← ريفيو (لحد 3 جولات) ← إكسبورت ← جدول نهائي. بيقف بس عند الأسئلة، أو تكلفة فوق حد
الـ requests، أو خطأ مش قادر يصلحه.

الموافقات اللي بتكتبها انت، سطر واحد لإجابات كل الصفحات:

```text
! content-agent approve interview:all-pending --by "اسمك"
```

والبريف بيتوافق عليه تلقائيًا بس لو موافقتك على الإجابات لسه سارية، وفحص البريف نضيف، والبريف مطابق للإجابات.
تعديل الإجابات بعد الموافقة بيلغي الموافقتين. وموافقة الـ validation بتسجّل بصمة المدخلات: لو المدخلات اتغيّرت
بعدها لازم توافق تاني. قالب صفحة الخدمة اللي اتسحب من موقع العميل (`content-agent template capture`) بتوافق عليه بإيدك:
`approve template:<name>`.

### القرارات اللي إنسان بس بياخدها

البلجن **بترفض** إن الموديل يشغّل الأوامر دي. انت اللي بتكتبها، في الشات بـ `!` قبلها أو في التيرمنال:

```text
! content-agent approve validation --by "اسمك"
! content-agent publish <page-id> --url <الرابط> --by "اسمك"
```

لو الرابط على دومين غير دومين النيتش، `publish` بيرفض ومش بيحفظ حاجة لحد ما تضيف `--other-domain`. ولو كتبت
رابط غلط، شغّل `publish` تاني بالرابط الصح وهو بيصلّحه. والصفحات اللي بتلينك عليها بتتصدّر من جديد: الصق
الإكسبورت الجديد بتاعها مكان النسخة اللي على الموقع.

ولو الشِل مش لاقي `content-agent`، الحارس بيطبع نفس الأمر بالمسار الكامل — انسخه زي ما هو. ولو أمر `!`
اترفض لأي سبب، شغّله من التيرمنال بتاعك عادي.

## الفلوس

- كيووردز جديدة حوالين الكيووردز الأساسية: `content-agent validate ideas --estimate` الأول، وبعد موافقتك
  `validate ideas` بيضيف أفكار DataForSEO Labs (Related Keywords وKeyword Suggestions) اللي حجمها كفاية لـ
  `decisions/suggestions.csv`، وانت بتكتب `new` قدام اللي عايزه.
- الأوامر الكبيرة اللي بتصرف (`validate run`، `validate ideas`، `gap fetch`) ليها تقدير ببلاش قبلها
  (`estimate` أو `--estimate`)، وأي عملية فوق **50 request** بتقف وتستنى موافقتك على التقدير. `brief data`
  صفحة واحدة (سيرب واحد + قراية التوب 5) فمالوش تقدير منفصل، و`coverage audit --recheck-serp` بيعيد بس
  الصفحات اللي سيربها عدّى عليه 30 يوم.
- السيرب بيتخزن 30 يوم، والأحجام 90 يوم، فمفيش حاجة بتتشترى مرتين. `--refresh` بس لما تطلب داتا جديدة.
- كل request مدفوع بيتسجل في `spend.jsonl` بتاع النيتش، و`content-agent status` بيعرض المجموع.
- تجربة حقيقية: 9 كيووردز عربي (مصر) ≈ 0.28$، و5 كيووردز إنجليزي (أمريكا) ≈ 0.03$.

## الحارس (`hooks/`)

هوك بيقرا كل أمر قبل ما يتنفذ وبيحافظ على 4 وعود: قرارات الإنسان بيكتبها الإنسان، إيجنت واحد بس
(seo-researcher) هو اللي بيصرف، ملفات السكريبتات (الماب، الموافقات، الكاش، الصرف) بتتغير بالسكريبتات بس،
ومحدش بيقيّم شغله بنفسه.

**حدوده:** مش sandbox. أمر متحضّر على كذا خطوة، أو اسم ملف بيتبني وقت التشغيل، أو برامج بتشتغل على فولدر
كامل (`git checkout .`، `git clean`، فك أرشيف) — دي مش بيشوفها. وكمان بيراقب سيرفر DataForSEO MCP بتاع
البلجن بس: لو عندك سيرفر DataForSEO MCP تاني متسطب (زي `mcp__dataforseo__*`)، الحارس مش بيمنع حد يصرف منه،
والصرف ده مش بيتسجل في `spend.jsonl`. التفاصيل في `docs/dev/DESIGN.md` §8.

لتقليل رسايل الإذن، ممكن تسمح لأوامر البلجن في إعداداتك — الحارس بيفضل شغّال وبيرفض اللي لازم يترفض:

```json
{ "permissions": { "allow": ["Bash(content-agent *)"] } }
```

## فولدر النيتش

```text
<niche>/
  niche.md               الإعدادات (YAML فوق) + الجمهور والتون والمصادر (نص)
  keywords-input.csv     الكيووردز اللي داخلة (keyword, type, notes)
  decisions/             ملفات القرارات اللي الإنسان بيراجعها ويوافق عليها
  reports/               تقارير للقراية
  topical-map.json       الماب (بيكتبه السكريبت بس)
  briefs/ drafts/ reviews/ exports/
  serp-cache/ runs/ spend.jsonl   (بيكتبهم السكريبت بس)
```

## معايير الكتابة (SEO Acuity) واللينكات الداخلية

إعدادين في `niche.md` (فوق في الـ YAML):

```yaml
writing_standards: seo-acuity   # أو default (لو مش مكتوب = default)
internal_links: false           # لو مش مكتوب: false مع seo-acuity، و true مع default
```

- `default`: القواعد العامة وقوالب الفورمات العادية، زي ما كانت.
- `seo-acuity`: معايير SEO Acuity Content Writing Standards كاملة:
  - **البريف** بيطلب نوع المقال والتون، و search intent statement، و 3 information gain على الأقل، و originality signal، و 10-15 topic terms و 5-10 audience terms.
  - **البريف** كمان بيطلب السؤال اللي كل قسم بيجاوبه، وخطة التحويل: العرض، 2-3 soft CTA، الاعتراضات، عنوان الـ hard CTA وكود الزرار.
  - **الكاتب** بيمشي على `standards/seo-acuity.md` وقوالب `formats/seo-acuity/`، اللي بتخلص بـ hard CTA ← خلاصة ← FAQ ← مصادر.
  - **المراجعة** بتزود 3 فحوصات:
    - `standards_structure`: الترتيب والأقسام.
    - `standards_style`: طول الفقرات، الكلمات الممنوعة، المصطلحات.
    - `standards_judgment`: 16 معيار بيحكم عليهم المراجِع باقتباس من الدرافت، والسكريبت بيتأكد إن الاقتباس موجود فعلًا.
- `internal_links: false`: الدرافت ممنوع يبقى فيه لينك داخلي، والبريف مش بيطلب لينكات، و `coverage audit` مش بيعدّ لينكات ناقصة ولا صفحات يتيمة.

`content-agent niche init --writing-standards seo-acuity` بيكتبهم لك، و `niche check` بيوريهم.

## ملاحظات من أول تشغيل حقيقي

- في السيرب العربي في مصر، بوستات فيسبوك وإنستجرام ويوتيوب بتاخد وزن، فكتير من الكيووردز بتطلع
  `mixed` وبتروح لإنسان يقرر. ده المقصود لحد ما المعايرة تتعمل: صنّف أول 50 كيوورد بإيدك
  (`content-agent calibrate init`)، ولو التطابق أقل من 90% عدّل الحدود في `niche.md`.
- Google Ads أحيانًا مالوش أي داتا لكيوورد عربي بكل كتاباته؛ الحجم بيفضل "مجهول" ومش بيتخمّن.

## للمطورين

```sh
uv sync
uv run ruff check plugins
uv run pytest --cov
claude plugin validate .
```

الـ CI (`.github/workflows/ci.yml`) بيشغّل نفس الحاجات، وبيتأكد إن الحارس شغّال على Python 3.9.
