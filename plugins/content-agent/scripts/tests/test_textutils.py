from contentlib import textutils as tu


def test_normalize_text_unifies_arabic_letter_forms_and_drops_diacritics():
    assert tu.normalize_text("أفضل") == tu.normalize_text("افضل")
    assert tu.normalize_text("سورةُ المُلْك") == "سوره الملك"


def test_normalize_text_strips_arabic_punctuation_and_converts_digits():
    assert tu.normalize_text("ما هي؟ ١٠ فوائد، مهمة") == "ما هي 10 فوايد مهمه"


def test_stem_conflates_article_and_preposition_forms():
    forms = ["الصلاة", "صلاة", "بالصلاة", "والصلاة", "للصلاة"]
    assert len({tu.stem(tu.normalize_text(f)) for f in forms}) == 1


def test_stem_conflates_singular_and_sound_plural():
    assert tu.stem("كلمات") == tu.stem(tu.normalize_text("كلمة"))
    assert tu.stem("مسلمين") == tu.stem("مسلم")


def test_stem_keeps_short_words_intact():
    assert tu.stem("وقت") == "وقت"
    assert tu.stem("قران") == "قران"


def test_stem_handles_english_plurals():
    assert tu.stem("guides") == "guide"
    assert tu.stem("stories") == "story"


def test_token_matches_allows_attached_proclitics():
    assert tu.token_matches("سوره", "وسوره")
    assert tu.token_matches("قراءه", "بقراءه")
    assert tu.token_matches("كتاب", "ولكتاب")


def test_token_matches_rejects_different_words():
    assert not tu.token_matches("سوره", "صوره")
    assert not tu.token_matches("قت", "وقت")


def test_phrase_match_distinguishes_exact_partial_and_none():
    text = "تعرف على فضل قراءة سورة الملك قبل النوم كل ليلة"
    assert tu.phrase_match("سورة الملك", text) == "exact"
    assert tu.phrase_match("فضل سورة الملك", text) == "partial"
    assert tu.phrase_match("تفسير سورة الملك", text) == "none"


def test_phrase_match_tolerates_article_and_proclitics():
    assert tu.phrase_match("سورة الملك", "وسورة الملك من السور المكية") == "exact"


def test_normalize_url_ignores_scheme_www_tracking_and_trailing_slash():
    a = tu.normalize_url("https://www.example.com/blog/post/?utm_source=x")
    b = tu.normalize_url("http://example.com/blog/post")
    assert a == b


def test_normalize_url_keeps_identity_params():
    assert tu.normalize_url("https://youtube.com/watch?v=1") != tu.normalize_url("https://youtube.com/watch?v=2")


def test_normalize_url_decodes_percent_encoded_arabic():
    assert tu.normalize_url("https://x.com/%D8%B3%D9%88%D8%B1%D8%A9") == "x.com/سورة"


def test_registered_domain_handles_subdomains_and_country_tlds():
    assert tu.registered_domain("www.amazon.sa") == "amazon.sa"
    assert tu.registered_domain("blog.example.co.uk") == "example.co.uk"


def test_slugify_ascii_transliterates_arabic():
    assert tu.slugify_ascii("فضل سورة الملك") == "fdl-swra-almlk"


def test_slugify_ascii_keeps_latin_and_digits():
    assert tu.slugify_ascii("Best SEO Tools 2026!") == "best-seo-tools-2026"


def test_similarity_is_high_for_inflected_variants_and_zero_for_unrelated():
    assert tu.similarity("فضل سورة الملك", "فضائل سورة الملك") >= 0.5
    assert tu.similarity("فضل سورة الملك", "طريقة عمل القهوة") == 0


def test_word_count_counts_words_in_any_script():
    assert tu.word_count("هذه جملة من خمس كلمات") == 5
    assert tu.word_count("") == 0


def test_content_tokens_drop_stopwords():
    assert tu.content_tokens("فضل سورة الملك في القرآن") == [tu.stem(t) for t in ["فضل", "سوره", "الملك", "القران"]]
