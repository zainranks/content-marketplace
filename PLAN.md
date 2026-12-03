# خطة Content Agent Plugin لـ Claude Code

> **الغرض من الملف:** ده مرجع للفكرة كاملة. يتحط في الـ repo باسم `PLAN.md` ويتقال لـ Claude Code: "اقرأ PLAN.md وابدأ بالمرحلة 1". **الحالة:** مسودة 2\. اتضاف فيها تحديد نوع المحتوى من السيرب (القسم 5). الأجزاء المعلّمة بـ `[ مطلوب ]` لسه محتاجة داتا أو قرار من التيم.

---

## 1\. الهدف

بناء Plugin واحد لـ Claude Code يتشارك مع تيم الكونتنت، ويأتمت إنتاج محتوى عالي الجودة لأي نيتش (مش القرآن بس). الجودة بتتضمن بـ:

- **داتا حقيقية من السيرب** (DataForSEO) بدل تخمين الـ AI.  
- **نوع المحتوى بيتحدد من السيرب**: جايد، هاو تو، ليست، سيرفيس بيدج...، على حسب اللي جوجل بيعرضه فعلًا.  
- **Topical Map** لكل موقع، تضمن التغطية الكاملة وتبني Topical Authority.  
- **Semantic Coverage** مقاسة بأرقام في كل مقال.  
- **Content Gaps** على مستوى الموقع وعلى مستوى المقال.  
- **أسئلة قبل الكتابة** (أسلوب grill-me) عشان مفيش افتراضات غلط.  
- **مراجعة بسكور**، ولو الدرافت ما عدّاش بيرجع للتعديل.

---

## 2\. المفاهيم (تعريفات متفق عليها)

| المفهوم | المعنى عندنا | بيتقاس فين |
| :---- | :---- | :---- |
| **Seed / Main Keywords** | قايمة الكيووردز الأساسية والثانوية اللي التيم بيجهزها (موجودة في ملفات الانستراكشنز). دي **المدخل**، مش الخطة النهائية. | ملف المدخلات |
| **Keyword Validation** | التأكد من كل كيوورد بالسيرب: فيها بحث؟ نيتها إيه؟ تتدمج مع غيرها ولا تبقى صفحة لوحدها؟ | `validate-keywords` |
| **Search Intent** | النية العامة: informational / commercial / transactional / navigational. | `classify_serp.py` |
| **Content Type / Format / Angle** | تفصيل النية لحاجة تتنفذ: نوع الصفحة (مقال / سيرفيس / منتج...)، والفورمات (جايد / هاو تو / ليست...)، والزاوية (للمبتدئين / 2026 / رخيص...). **بيتحدد من السيرب** (القسم 5). | `classify_serp.py` |
| **Topical Map** | القايمة بعد الفاليديشن، متنظمة كشجرة: Pillar ← Cluster ← صفحات، ولكل صفحة كيووردزها ونوعها ولينكاتها الداخلية وحالتها. | `topical-map.json` |
| **Topical Coverage** | نسبة الصفحات المنشورة من الخريطة كلها. | `coverage-audit` |
| **Topical Authority** | النتيجة على المدى الطويل: خريطة مكتملة \+ لينكات داخلية صح \+ جودة ثابتة. مش بتتقاس مباشرة، بتتبني بالتلاتة اللي فوق. | — |
| **Content Gap (موقع)** | كيووردز/مواضيع المنافسين بيرنكوا عليها وإحنا لأ. | `gap-analysis` |
| **Content Gap (مقال)** | عناوين أو أسئلة أو كيانات موجودة عند التوب 10 وناقصة عندنا. | البريف \+ الريفيو |
| **Semantic Coverage** | نسبة عناصر الـ Must Cover (كيانات، Sub-topics، أسئلة) الموجودة فعلًا في الدرافت. | `review-content` |
| **Information Gain** | اللي بنضيفه ومش موجود عند المنافسين. إجباري في كل بريف. | البريف |

### العلاقة بين الكيووردز والخريطة، بمثال

المدخلات (من ملف الكيووردز):

```
فضل سورة الملك
فضل قراءة سورة الملك قبل النوم
سورة الملك مكتوبة
تفسير سورة الملك
```

الفاليديشن بالسيرب:

- أول اتنين بيشتركوا في 7 من التوب 10 ← **مقال واحد** (الأولى Main والتانية Secondary).  
- "مكتوبة" نيتها إن الشخص عايز النص نفسه، مش مقال ← **نوع صفحة مختلف** (صفحة نص).  
- "تفسير" نية مختلفة والسيرب مختلف ← **مقال منفصل**.

الخريطة الناتجة:

```
Pillar: سورة الملك (صفحة Hub)
├── فضل سورة الملك        [article / guide]       ← + فضل قراءتها قبل النوم
├── تفسير سورة الملك      [article / guide]
└── سورة الملك مكتوبة     [text-page]
لينكات داخلية: كل الصفحات ← Hub، والـ Hub ← كل الصفحات، والفضل ↔ التفسير
```

**الخلاصة:** ملف الكيووردز بيقول **إيه** المواضيع. والخريطة بتقول **كام صفحة، وكل صفحة نوعها وشكلها إيه، وبتربط بمين**، وده كله معتمد على السيرب مش على رأي.

---

## 3\. المعمارية

### 3.1 Plugin \= المنطق (مشترك للتيم كله)

```
content-marketplace/                      ← repo خاص على GitHub
├── .claude-plugin/marketplace.json
└── plugins/content-agent/
    ├── .claude-plugin/plugin.json
    ├── .mcp.json                         ← DataForSEO
    ├── agents/
    │   ├── seo-researcher.md             ← أدوات DataForSEO بس
    │   ├── content-writer.md
    │   └── content-reviewer.md
    ├── skills/
    │   ├── setup-niche/                  ← يعمل فولدر نيتش جديد من template
    │   ├── validate-keywords/
    │   │   ├── SKILL.md
    │   │   ├── scripts/cluster_by_serp.py
    │   │   ├── scripts/classify_serp.py  ← نوع/فورمات/نية الصفحة
    │   │   └── references/classification-rules.md
    │   ├── build-topical-map/
    │   ├── gap-analysis/
    │   ├── content-brief/                ← أسئلة grill-me + Must Cover
    │   ├── write-content/
    │   │   ├── SKILL.md                  ← قواعد الكتابة العامة
    │   │   └── references/
    │   │       ├── general-rules.md      ← قواعد مستخرجة من الانستراكشنز
    │   │       └── formats/              ← قالب لكل فورمات (القسم 5.5)
    │   │           ├── guide.md
    │   │           ├── how-to.md
    │   │           ├── listicle.md
    │   │           ├── what-is.md
    │   │           ├── comparison.md
    │   │           ├── review.md
    │   │           └── service-page.md
    │   ├── review-content/
    │   │   ├── SKILL.md
    │   │   └── scripts/semantic_score.py
    │   └── coverage-audit/
    └── templates/
        ├── niche.md
        ├── brief.md
        └── topical-map.schema.json
```

### 3.2 فولدر النيتش \= الداتا (واحد لكل موقع/نيتش)

```
quran-site/
├── niche.md                 ← قواعد النيتش + اللغة/الدولة + المنافسين + أنواع المحتوى المدعومة
├── formats/                 ← (اختياري) فورمات خاصة بالنيتش، زي text-page و audio-page
├── keywords-input.csv       ← Main + Secondary من التيم
├── topical-map.json
├── serp-cache/              ← كل نتيجة DataForSEO بتتحفظ هنا
├── briefs/<slug>.md
├── drafts/<slug>.md
└── reports/                 ← validation / classification / gaps / coverage
```

**القاعدة:** مفيش أي حاجة خاصة بنيتش جوه البلجن. النيتش الجديد معناه فولدر جديد من الـ template، من غير أي تعديل في الكود.

---

## 4\. الـ Pipeline بالتفصيل

### المرحلة A: إعداد النيتش (مرة واحدة)

**`/setup-niche`**: يسأل ويعمل `niche.md`:

- اسم النيتش، الدومين، اللغة، الدولة (`location_code` / `language_code` بتوع DataForSEO).  
- الجمهور، التون، الممنوعات، المصادر المعتمدة.  
- **أنواع المحتوى اللي الموقع يقدر يعملها** (مثلًا: موقع محتوى مش هيعمل صفحات منتجات).  
- 3-5 منافسين أساسيين (أو يطلعهم من السيرب).  
- حدود الأرقام: أقل حجم بحث مقبول، وحد التغطية السيمانتك.

### المرحلة B: Keyword Validation \+ Classification

**`/validate-keywords`**

- **مدخل:** `keywords-input.csv` (keyword, type=main/secondary, notes).  
- **خطوات:**  
  1. حجم البحث \+ الصعوبة لكل كيوورد (DataForSEO Labs: Keyword Overview).  
  2. سحب التوب 10 \+ الـ SERP Features لكل كيوورد (SERP Organic Advanced) وحفظه في `serp-cache/`.  
  3. **التصنيف** (`classify_serp.py`): النية \+ نوع الصفحة \+ الفورمات \+ الزاوية، مع درجة ثقة (القسم 5).  
  4. `cluster_by_serp.py`: أي كيووردز بيشتركوا في **≥ 3 لينكات** في التوب 10 **ونفس الفورمات** يتجمعوا في صفحة واحدة. `[ مطلوب: تأكيد الرقم ]`  
  5. فحص الملاءمة: لو النوع الغالب مش ضمن الأنواع المدعومة في `niche.md` ← `not a fit`.  
  6. سحب PAA \+ Related Searches كاقتراحات كيووردز جديدة.  
- **مخرج:** `reports/validation.md`، وفيه لكل كيوورد: النوع/الفورمات/الثقة \+ قرار واحد من دول: `keep` · `merge → <page>` · `separate page` · `different page type` · `mixed → ✋` · `not a fit` · `drop (no volume / wrong intent)` · `new (من PAA/related)`  
- **موافقة بشرية** قبل ما نكمل، وخصوصًا على الـ `mixed`.

### المرحلة C: بناء الـ Topical Map

**`/build-topical-map`**

- بيحوّل نتيجة الفاليديشن لشجرة Pillar ← Cluster ← Page.  
- كل صفحة بيتسجل فيها النوع والفورمات اللي اتحددوا في المرحلة B.  
- بيحدد اللينكات الداخلية المطلوبة لكل صفحة (لفوق للـ Hub، وللجنب للصفحات القريبة).  
- الأولوية: (حجم البحث × سهولة الترتيب) \+ أهمية الصفحة للـ Pillar.  
- **مخرج:** `topical-map.json` (الـ Schema في القسم 6).  
- **موافقة بشرية** على الخريطة.

### المرحلة D: Content Gap (مستوى الموقع)

**`/gap-analysis`**

- DataForSEO Labs: Domain Intersection / Ranked Keywords للمنافسين اللي في `niche.md`.  
- الكيووردز اللي المنافسين بيرنكوا عليها وإحنا لأ ← تعدّي على نفس الفاليديشن والتصنيف (B) ← تتضاف للخريطة بحالة `proposed`.  
- تتشغل في الأول، وبعدها دوريًا (مثلًا كل شهر).

### المرحلة E: البريف (لكل مقال)

**`/content-brief <page-id>`**: بياخد الصفحة الجاية من الخريطة.

1. **التحقق من التصنيف:** لو التصنيف أقدم من 60 يوم `[ مطلوب ]`، يعيد سحب السيرب ويتأكد إن النوع ما اتغيرش.  
2. **أسئلة (grill-me):** سؤال واحد كل مرة، وما يسألش عن حاجة ممكن يجيبها من الداتا. أسئلة ثابتة: زاوية المقال؟ الـ Information Gain؟ CTA؟ مصادر لازم تتذكر؟ حاجة ممنوعة في المقال ده؟  
3. **من السيرب** (`seo-researcher`):  
   - العناوين (H2/H3) المشتركة في صفحات التوب 10 (OnPage content parsing).  
   - الكيانات والمصطلحات اللي بتتكرر عند أغلب المنافسين.  
   - أسئلة PAA.  
   - شكل الـ Featured Snippet لو موجود (فقرة / ليست / جدول) عشان نستهدفه.  
   - متوسط طول المحتوى عند المنافسين (للاسترشاد بس).  
4. **قالب الفورمات:** البريف بيتبني على `formats/<format>.md` (الأقسام الإجبارية لكل فورمات).  
5. **مخرج:** `briefs/<slug>.md` (الـ Template في القسم 7).  
- **موافقة بشرية** على البريف.

### المرحلة F: الكتابة

**`content-writer`**: بيقرأ: البريف \+ قالب الفورمات \+ `niche.md` \+ قواعد الكتابة العامة. لازم يلتزم بهيكل الفورمات، ويغطي كل الـ Must Cover، ويحط اللينكات الداخلية، ويضيف الـ Information Gain.

### المرحلة G: المراجعة

**`content-reviewer`** \+ `semantic_score.py`

| الفحص | الطريقة | حد النجاح |
| :---- | :---- | :---- |
| هيكل الفورمات | مقارنة بالأقسام الإجبارية في `formats/<format>.md` | 100% |
| Semantic Coverage | سكريبت بيعدّ عناصر الـ Must Cover الموجودة في الدرافت | ≥ 85% `[ مطلوب ]` |
| أسئلة PAA المختارة | سكريبت | 100% |
| استهداف الـ Featured Snippet | فقرة 40-60 كلمة / ليست / جدول حسب شكل السنيبت | موجود |
| اللينكات الداخلية | مقارنة بالخريطة | 100% |
| قواعد النيتش | الإيجنت بالـ checklist بتاعة `niche.md` | مفيش مخالفات |
| Information Gain موجود | الإيجنت | نعم |
| الكيوورد الأساسية في العنوان/المقدمة/H2 | سكريبت | نعم |

لو الدرافت ما عدّاش، بيرجع للرايتر **بقايمة الناقص بالتحديد**، وأقصى حاجة 3 لفات وبعدها يروح لإنسان. لو عدّى، الحالة في الخريطة بتبقى `written`.

### المرحلة H: Coverage Audit (دوري)

**`/coverage-audit`**: نسبة التغطية لكل Pillar، والصفحات الناقصة مترتبة بالأولوية، واللينكات الداخلية المكسورة أو الناقصة، و**الصفحات المنشورة اللي نوع السيرب بتاعها اتغير** (Intent Shift) وبقت محتاجة إعادة كتابة.

### ملخص الفلو

```
[مرة لكل نيتش]  setup-niche → validate-keywords (+ تصنيف) → ✋ → build-topical-map → ✋ → gap-analysis
[لكل مقال]      content-brief (تحقق تصنيف + أسئلة + SERP + قالب الفورمات) → ✋ → writer → reviewer ⟲ → تحديث الخريطة
[دوريًا]        coverage-audit (+ Intent Shift) + gap-analysis
✋ = موافقة بشرية
```

---

## 5\. تحديد نوع المحتوى من السيرب

### 5.1 المبدأ

نوع الصفحة **ما بيتحددش برأي الكاتب ولا بشكل الكيوورد**. بيتحدد من **اللي جوجل بيرنّكه فعلًا** في التوب 10 لنفس الكيوورد، في نفس الدولة ونفس اللغة. جوجل جرّب أنواع كتير وثبّت اللي الناس بتتفاعل معاه، وإحنا بنقرأ النتيجة دي.

### 5.2 التلات طبقات اللي بنصنفها

| الطبقة | السؤال | القيم |
| :---- | :---- | :---- |
| **Content Type** | نوع الصفحة إيه؟ | `blog_post` · `service_page` · `product_page` · `category_page` · `landing_page` · `tool` · `video` · `forum` · `hub` · أنواع خاصة بالنيتش (مثلًا `text_page`، `audio_page`) |
| **Content Format** | (لو مقال) شكله إيه؟ | `guide` · `how_to` · `listicle` · `what_is` · `comparison` · `review` · `news` · `template` |
| **Content Angle** | الزاوية الغالبة إيه؟ | مثال: للمبتدئين / سنة حالية / رخيص / سريع / للأطفال / خطوة بخطوة |

ومعاهم **Search Intent** العام (informational / commercial / transactional / navigational).

### 5.3 الإشارات اللي بنقرا منها (من DataForSEO)

**أ. الـ SERP Features (رخيصة، جاية مع سحب السيرب):**

| الميزة | بتدل على |
| :---- | :---- |
| Local Pack / Map | سيرفيس بيدج / صفحة محلية |
| Shopping / Popular Products | منتج / كاتيجوري |
| Featured Snippet فقرة | `what_is` |
| Featured Snippet ليست مرقمة | `how_to` أو `listicle` |
| Featured Snippet جدول | `comparison` |
| Video Carousel قوي في الأعلى | محتاجين فيديو أو الفورمات ده فيديو أساسًا |
| PAA كتير \+ AI Overview | informational، غالبًا `guide` |
| Top Stories | `news` / محتوى حديث |

**ب. عناوين ولينكات التوب 10 (رخيصة):**

| النمط | الفورمات / النوع |
| :---- | :---- |
| رقم \+ "أفضل / أحسن / أشهر / best / top" | `listicle` |
| "كيف / طريقة / خطوات / how to" | `how_to` |
| "ما هو / ما هي / تعريف / معنى / what is" | `what_is` |
| "دليل / شامل / كل ما تريد معرفته / guide" | `guide` |
| "الفرق بين / مقارنة / أم / vs" | `comparison` |
| "مراجعة / تجربة / review" | `review` |
| URL فيه `/blog/` أو تاريخ أو `/article/` | `blog_post` |
| URL فيه `/services/` أو `/خدمات/` أو صفحة رئيسية لشركة | `service_page` |
| URL فيه `/product/` · `/category/` · `/shop/` | منتج / كاتيجوري |

**ج. محتوى الصفحات نفسها (أغلى، للحالات اللي مش واضحة بس):** OnPage parsing لأول 5 نتايج: Schema (`HowTo`, `FAQPage`, `Product`, `Service`, `LocalBusiness`, `Review`)، وهل العناوين H2 مرقمة وأسماء عناصر (ليست) ولا خطوات (هاو تو)، وهل فيه سعر / فورم تواصل / CTA (سيرفيس).

### 5.4 القرار

1. كل نتيجة من التوب 10 تاخد تصنيف (نوع \+ فورمات).  
2. **وزن حسب الترتيب:** المراكز 1-3 \= 3، المراكز 4-6 \= 2، المراكز 7-10 \= 1\. `[ مطلوب: تأكيد ]`  
3. النوع اللي واخد **≥ 60% من الوزن** هو النوع المعتمد، ودرجة الثقة \= نسبته.  
4. **SERP مختلط** (مفيش نوع واصل 60%):  
   - لو نوعين واخدين مع بعض أكتر من 80%: يتعرض على إنسان، والاختيار يا إما النوع اللي في التوب 3، يا إما صفحتين لو الموقع يقدر.  
   - غير كده: `mixed → ✋` وإنسان يقرر.  
5. **الملاءمة:** لو النوع المعتمد مش ضمن الأنواع المدعومة في `niche.md`، القرار يبقى `not a fit`، أو أولوية منخفضة.  
6. القواعد بتتطبق **بسكريبت الأول**، والإيجنت بيدخل بس في النتايج اللي السكريبت مش متأكد منها. وكل نتيجة بيتسجل جنبها سبب تصنيفها في `reports/classification.md` عشان تتراجع.

### 5.5 قالب لكل فورمات (`references/formats/`)

كل ملف فيه: الأقسام الإجبارية، والترتيب، وشكل المقدمة، وشكل الـ Featured Snippet المستهدف، وفحوصات الريفيو الخاصة بيه.

| الفورمات | الأقسام الإجبارية (مبدئي) |
| :---- | :---- |
| `guide` | مقدمة بتجاوب على السؤال الأساسي ← Sub-topics كاملة ← FAQ ← خلاصة |
| `how_to` | إجابة سريعة ← المتطلبات ← خطوات مرقمة (خطوة \= H2/H3) ← أخطاء شائعة ← FAQ |
| `listicle` | معايير الاختيار ← العناصر (نفس الهيكل لكل عنصر) ← جدول مقارنة سريع ← الترشيح حسب الحالة |
| `what_is` | تعريف في 40-60 كلمة أول المقال ← شرح ← أنواع / أمثلة ← الفرق عن المفاهيم القريبة ← FAQ |
| `comparison` | الإجابة المختصرة ← جدول مقارنة ← مقارنة نقطة بنقطة ← تختار إيه إمتى |
| `review` | الخلاصة والتقييم ← التجربة ← المميزات / العيوب ← البدائل |
| `service_page` | العرض والقيمة ← الخدمات ← طريقة الشغل ← إثبات الثقة (أعمال، آراء، أرقام) ← الأسعار أو طريقة التسعير ← FAQ ← CTA واضح |

الفورمات الخاصة بنيتش معين (زي `text_page` للقرآن) بتتحط في `formats/` جوه فولدر النيتش، مش في البلجن.

### 5.6 إعادة الفحص (Intent Shift)

نوع السيرب ممكن يتغير. عشان كده:

- التصنيف بيتسجل بتاريخه في الخريطة.  
- البريف بيعيد الفحص لو التصنيف قديم (المرحلة E).  
- `coverage-audit` بيعيد تصنيف الصفحات المنشورة دوريًا، وأي صفحة نوعها اتغير بيعلّم عليها إنها محتاجة إعادة كتابة.

### 5.7 المعايرة قبل الأتمتة

أول 50 كيوورد في أول نيتش: السكريبت يصنّف، وحد من التيم يصنّف يدوي، وبعدها نقارن. بنعدّل القواعد والأوزان لحد ما الاتفاق يوصل ≥ 90%، وبعد كده نعتمد الأتمتة.

---

## 6\. Schema الـ Topical Map (مبدئي)

```json
{
  "niche": "quran",
  "updated_at": "2026-12-03",
  "pillars": [
    {
      "id": "surah-al-mulk",
      "title": "سورة الملك",
      "hub_page": "surah-al-mulk-hub",
      "clusters": [
        {
          "id": "mulk-virtues",
          "pages": [
            {
              "id": "fadl-surah-al-mulk",
              "main_keyword": "فضل سورة الملك",
              "secondary_keywords": ["فضل قراءة سورة الملك قبل النوم"],
              "search_volume": 0,
              "classification": {
                "intent": "informational",
                "content_type": "blog_post",
                "content_format": "guide",
                "content_angle": null,
                "confidence": 0.72,
                "serp_features": ["people_also_ask", "featured_snippet_paragraph"],
                "classified_at": "2026-12-03"
              },
              "priority": 1,
              "links_to": ["surah-al-mulk-hub", "tafsir-surah-al-mulk"],
              "status": "planned",
              "url": null
            }
          ]
        }
      ]
    }
  ]
}
```

`status`: `proposed` → `planned` → `briefed` → `written` → `published` (و `needs_rewrite` لو حصل Intent Shift)

---

## 7\. Template البريف

```
# Brief: <العنوان المقترح>
- Page ID / Pillar / Cluster:
- Main keyword: | Secondary:
- Intent: | Content type: | Format: | Angle: | Confidence:
- قالب الفورمات المستخدم: formats/<format>.md
- Featured Snippet المستهدف: (فقرة / ليست / جدول / مفيش)
- الطول المستهدف:
- الجمهور:
- **Information Gain (إجباري):**
- CTA:

## الهيكل المقترح (H2/H3) حسب قالب الفورمات
## Must Cover
### Sub-topics (من عناوين المنافسين)
### Entities / مصطلحات
### أسئلة PAA المختارة
## لينكات داخلية مطلوبة
## مصادر معتمدة
## ممنوعات خاصة بالمقال ده
## مراجع السيرب (التوب 10 + تصنيف كل نتيجة)
```

---

## 8\. Template ملف النيتش (`niche.md`)

```
# Niche: <الاسم>
- Domain: | Language code: | Location code:
- الجمهور:
- التون والأسلوب:
- المصادر المعتمدة:
- قواعد صارمة (مثال للقرآن: كل آية بالسورة ورقم الآية، ممنوع نسب تفسير بدون مصدر):
- ممنوعات:
- المنافسين:
- أنواع المحتوى المدعومة: (مثال: blog_post, hub, text_page, audio_page — مفيش product_page)
- فورمات خاصة بالنيتش: (مثال: text_page ← formats/text_page.md)
- Min search volume: | Semantic coverage threshold:
- أمثلة لكتابة ممتازة:
```

---

## 9\. DataForSEO

- **التسطيب:** MCP server الرسمي (`dataforseo-mcp-server`) في `.mcp.json` جوه البلجن:

```json
{
  "mcpServers": {
    "dataforseo": {
      "command": "npx",
      "args": ["-y", "dataforseo-mcp-server"],
      "env": {
        "DATAFORSEO_USERNAME": "${DATAFORSEO_USERNAME}",
        "DATAFORSEO_PASSWORD": "${DATAFORSEO_PASSWORD}"
      }
    }
  }
}
```

- **الكريدنشيالز:** environment variables على جهاز كل عضو. **ممنوع تتحط في الـ repo.**  
- **الـ Endpoints المطلوبة** (لازم نتأكد من أسماء التولز الفعلية في الـ MCP قبل البناء): SERP Google Organic (live/advanced، عشان الـ SERP Features) · Labs: Keyword Overview, Search Intent, Related Keywords, Keyword Suggestions, Ranked Keywords, Domain Intersection, SERP Competitors · OnPage content parsing.  
- **ملحوظة على Search Intent بتاع DataForSEO Labs:** ممكن نستخدمه كإشارة إضافية للنية العامة، بس **نوع وفورمات الصفحة بيتحددوا من السيرب الفعلي** (القسم 5)، لأن النية العامة لوحدها مش كفاية.  
- **التحكم في التكلفة:**  
  - أي نتيجة بتتحفظ في `serp-cache/` ومش بتتطلب تاني قبل 30 يوم `[ مطلوب ]`.  
  - OnPage parsing بيتعمل لأول 5 نتايج بس، ولما التصنيف مش واضح، أو وقت البريف.  
  - `seo-researcher` هو الإيجنت الوحيد اللي معاه أدوات DataForSEO.  
  - قبل أي عملية كبيرة (أكتر من 50 request) يعرض التكلفة التقريبية ويستنى موافقة.  
- `[ مطلوب ]`: أكونت واحد مشترك ولا أكونت لكل واحد؟

---

## 10\. المشاركة مع التيم

```
/plugin marketplace add <org>/content-marketplace
/plugin install content-agent@content-marketplace
```

التحديثات: أي تعديل في سكيل بيتعمل له push على الـ repo، والتيم بيحدّث البلجن.

---

## 11\. مراحل البناء (ترتيب التنفيذ لـ Claude Code)

1. **الهيكل:** marketplace \+ plugin \+ `.mcp.json` \+ templates \+ `setup-niche`.  
2. **Validation \+ Classification:** `validate-keywords` \+ `classify_serp.py` \+ `cluster_by_serp.py` \+ الـ cache. بعدها **المعايرة** (القسم 5.7) على كيووردز نيتش القرآن الحقيقية.  
3. **Topical Map:** `build-topical-map` \+ الـ schema \+ validator للـ JSON.  
4. **قوالب الفورمات:** ملفات `formats/` (تتملي من الانستراكشنز الحالية لو فيها هياكل جاهزة).  
5. **البريف:** `content-brief` \+ `seo-researcher`.  
6. **الكتابة والمراجعة:** `content-writer` \+ `content-reviewer` \+ `semantic_score.py` \+ نقل قواعد الانستراكشنز لـ `references/`.  
7. **Gaps & Coverage:** `gap-analysis` \+ `coverage-audit` (+ Intent Shift).  
8. **تجربة على نيتش تاني** للتأكد إن مفيش حاجة خاصة بالقرآن جوه البلجن.

كل مرحلة بتخلص بتجربة على داتا حقيقية قبل اللي بعدها.

---

## 12\. قرارات مفتوحة `[ مطلوب ]`

- [ ] حد التجميع (عدد اللينكات المشتركة): 3 ولا 4؟  
- [ ] أوزان المراكز وحد النوع الغالب (60%) في التصنيف.  
- [ ] مين بيصنّف يدوي في المعايرة، وعلى أنهي 50 كيوورد.  
- [ ] مدة صلاحية التصنيف قبل إعادة الفحص (60 يوم؟).  
- [ ] حد الـ Semantic Coverage: 85%؟  
- [ ] أقل حجم بحث لكل نيتش.  
- [ ] مدة صلاحية الـ cache.  
- [ ] أكونت DataForSEO مشترك ولا لكل فرد.  
- [ ] المقال بيتنشر إزاي (يدوي / WordPress / غيره)؟ وده بيحدد إمتى الحالة تبقى `published`.  
- [ ] مين بيوافق على الخريطة والبريف.

---

## 13\. ملحق: الانستراكشنز الحالية `[ مطلوب ]`

> هنا تتحط (أو يتعمل لينك لـ) الانستراكشنز والبرومبتس المستخرجة من بروجيكتس Claude الحالية، والملف اللي فيه المين والسكندري كيووردز. **التقسيم المطلوب وقت النقل:**  
> 

> - قواعد كتابة عامة ← `skills/write-content/references/general-rules.md`  
> - هياكل جاهزة لأنواع مقالات ← `skills/write-content/references/formats/`  
> - قواعد خاصة بنيتش ← `niche.md` بتاع النيتش ده  
> - قواعد SEO/هيكل ← `content-brief` و `review-content`  
> - كيووردز ← `keywords-input.csv`