"""Arabic articles are written in Modern Standard Arabic: the scripts catch colloquial (Egyptian) words."""
from contentlib import arabic_register, mdparse
from contentlib.checkresult import FAIL, PASS


def draft(body: str, meta_title: str = "عنوان المقال", heading: str = "مقدمة") -> mdparse.Draft:
    return mdparse.parse_draft(f'---\nmeta_title: "{meta_title}"\n---\n# عنوان\n\n## {heading}\n{body}\n')


BRIEF = {"main_keyword": "تشتري ساعة ديزل منين", "secondary_keywords": ["ساعات ديزل اصلي"]}


def test_standard_arabic_passes():
    result = arabic_register.check(draft("تختار الساعة المناسبة حسب الاستخدام والميزانية، لذلك نبدأ بالمقاس."),
                                   BRIEF, "ar")
    assert result["status"] == PASS and result["id"] == "arabic_register"


def test_colloquial_words_fail_and_are_named():
    result = arabic_register.check(draft("عشان كده لازم تعرف إزاي تظبط الساعة، والموديل اللى عايزه مش غالي."),
                                   BRIEF, "ar")
    assert result["status"] == FAIL
    named = " ".join(result["missing"])
    for word in ("عشان", "كده", "إزاي", "اللى", "عايزه", "مش"):
        assert f"«{word}»" in named


def test_a_heading_and_the_meta_title_count_too():
    assert arabic_register.check(draft("نص فصيح.", heading="إزاي تختار ساعتك"), BRIEF, "ar")["status"] == FAIL
    assert arabic_register.check(draft("نص فصيح.", meta_title="ساعات ديزل بكام"), BRIEF, "ar")["status"] == FAIL


def test_the_keywords_themselves_are_left_alone():
    body = "يسأل كثيرون: تشتري ساعة ديزل منين؟ والإجابة في المتاجر المعتمدة."
    assert arabic_register.check(draft(body), BRIEF, "ar")["status"] == PASS
    assert arabic_register.check(draft(body + " ومنين تعرف الأصلي؟"), BRIEF, "ar")["status"] == FAIL


def test_a_video_label_from_the_library_is_left_alone():
    body = ("نص فصيح عن الساعات.\n\n**إزاي تفرق الأصلي من التقليد**\n\nفيديو قصير من مكتبة العميل.\n\n"
            "https://youtu.be/abcdefghijk\n\nنص فصيح بعد الفيديو.")
    assert arabic_register.check(draft(body), BRIEF, "ar")["status"] == PASS


def test_a_page_in_another_language_is_not_checked():
    assert arabic_register.check(draft("this is fine"), BRIEF, "en")["status"] == PASS


def test_words_that_are_also_standard_arabic_are_not_on_the_list():
    body = "يعني ذلك أن الحاجة إلى ساعة قوية تزداد، وهذا زي رسمي من ذهب خالص في دول كثيرة."
    assert arabic_register.check(draft(body), BRIEF, "ar")["status"] == PASS
