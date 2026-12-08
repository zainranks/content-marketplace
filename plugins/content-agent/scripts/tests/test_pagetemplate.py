import netfakes
import pytest
from review_fixtures import PAGE_ID, brief, make_niche, page, setup_page

from contentlib import briefdata, formats, gates, mapio, pagetemplate, review
from contentlib.cli.main import main
from contentlib.errors import GateNotApproved, UserFixableError
from contentlib.niche import NichePaths
from contentlib.store import split_front_matter

COURSE_PAGE = """<html><body>
<header><nav><ul><li>Home</li><li>Courses</li></ul></nav></header>
<section><h1>Learn Quran online</h1><h2>About the course</h2>
<p>one two three four five six seven eight nine ten</p></section>
<section><h2>What you get</h2>
<div><h3>Live teachers</h3><p>one two three four five</p></div>
<div><h3>Small groups</h3><p>one two three four five</p></div>
<div><h3>Certificates</h3><p>one two three four five</p></div></section>
<section><h2>Pricing</h2><ul><li>Monthly plan 50 dollars</li><li>Yearly plan 400 dollars</li></ul></section>
<section><h2>FAQ</h2>
<h3>Is it live?</h3><p>Yes it is live every day</p>
<h3>Can I pay monthly?</h3><p>Yes you can pay monthly</p></section>
<footer><ul><li>Terms</li><li>Privacy</li></ul></footer>
</body></html>"""

BLOCKS_PAGE = """<html><body>
<section><h1>Tajweed course</h1><h2>Overview</h2><p>one two three four</p></section>
<section><h3>Curriculum</h3><ul><li>Level one</li><li>Level two</li></ul></section>
<section><h3>Reviews</h3><div><h4>Aya</h4></div><div><h4>Omar</h4></div></section>
</body></html>"""


def meta_of(markdown):
    return split_front_matter(markdown, "t.md")[0]


def test_capture_a_course_page_yields_four_sections_with_counts_and_limits():
    meta = meta_of(pagetemplate.capture(COURSE_PAGE, "course-page"))
    assert (meta["id"], meta["label"], meta["snippet_target"], meta["strict"]) == (
        "course-page", "Learn Quran online", "none", True)
    sections = meta["sections"]
    assert [s["label"] for s in sections] == ["About the course", "What you get", "Pricing", "FAQ"]
    assert [s["id"] for s in sections] == ["about-the-course", "what-you-get", "pricing", "faq"]
    assert all(s["required"] is True and s["placement"] == "body" for s in sections)
    checks = {s["id"]: {c["type"]: c["value"] for c in s["checks"]} for s in sections}
    assert (checks["what-you-get"]["min_items"], checks["what-you-get"]["max_items"]) == (3, 3)
    assert (checks["pricing"]["min_items"], checks["pricing"]["max_items"]) == (2, 2)
    assert (checks["faq"]["min_items"], checks["faq"]["max_items"]) == (2, 2)
    assert "min_items" not in checks["about-the-course"]
    assert checks["about-the-course"]["max_words"] == 12  # 10 words + 20% margin


def test_the_margin_scales_the_word_limit():
    meta = meta_of(pagetemplate.capture(COURSE_PAGE, "course-page", margin=1.0))
    assert meta["sections"][0]["checks"][0] == {"type": "max_words", "value": 20}


def test_a_page_with_few_h2_starts_sections_at_the_h3_that_opens_a_visual_block():
    meta = meta_of(pagetemplate.capture(BLOCKS_PAGE, "tajweed"))
    assert [s["label"] for s in meta["sections"]] == ["Overview", "Curriculum", "Reviews"]
    checks = {s["label"]: {c["type"]: c["value"] for c in s["checks"]} for s in meta["sections"]}
    assert checks["Curriculum"]["min_items"] == 2 and checks["Reviews"]["min_items"] == 2


def test_the_body_lists_a_purpose_placeholder_per_section():
    body = split_front_matter(pagetemplate.capture(COURSE_PAGE, "course-page"), "t.md")[1]
    assert body.count("purpose") >= 4 and "pricing" in body


def test_captured_template_loads_once_approved(tmp_path):
    niche = make_niche(tmp_path)
    niche.paths.formats.mkdir(parents=True)
    niche.paths.formats.joinpath("course-page.md").write_text(
        pagetemplate.capture(COURSE_PAGE, "course-page"), encoding="utf-8")
    with pytest.raises(GateNotApproved, match="approve template:course-page"):
        formats.load_format(niche, "course-page")
    gates.approve(niche.paths, "template:course-page", by="K")
    spec = formats.load_format(niche, "course-page")
    assert spec.strict and [s.id for s in spec.sections][:2] == ["about-the-course", "what-you-get"]


def test_capture_refuses_a_page_without_sections_and_a_bad_name():
    with pytest.raises(UserFixableError, match="no sections"):
        pagetemplate.capture("<html><body><p>hi</p></body></html>", "x")
    with pytest.raises(UserFixableError, match="name"):
        pagetemplate.capture(COURSE_PAGE, "../evil")


def test_url_prefix_mapping_picks_the_longest_prefix(tmp_path):
    niche = make_niche(tmp_path, NICHE_MD_TEMPLATES)
    assert formats.template_for_url(niche, "https://example.com/courses/tajweed/") == "course-page"
    assert formats.template_for_url(niche, "https://example.com/courses/") == "courses-hub"
    assert formats.template_for_url(niche, "/courses/x") == "courses-hub"
    assert formats.template_for_url(niche, "https://example.com/blog/x") is None
    assert formats.template_for_url(niche, "") is None


def test_only_a_money_page_takes_its_format_from_the_url_prefix(tmp_path):
    niche = make_niche(tmp_path, NICHE_MD_TEMPLATES)
    base = page("p", "planned")
    money = {**base, "page_role": "money", "planned_url": "https://example.com/courses/tajweed/"}
    assert formats.format_id_for_page(niche, money) == "course-page"
    assert formats.format_id_for_page(niche, {**money, "page_role": "informational"}) == "guide"
    assert formats.format_id_for_page(niche, {**money, "planned_url": "https://example.com/other/"}) == "guide"
    assert formats.has_no_template(niche, {**money, "planned_url": "https://example.com/other/"}) is True
    assert formats.has_no_template(niche, money) is False
    assert formats.has_no_template(niche, {**money, "page_role": "informational"}) is False


NICHE_MD_TEMPLATES = """---
name: quran
domain: example.com
language_code: ar
location_code: 2818
page_templates: {"/courses/": courses-hub, "/courses/tajweed/": course-page}
---
# Niche
"""


def _install(niche, name="course-page"):
    niche.paths.formats.mkdir(parents=True, exist_ok=True)
    niche.paths.formats.joinpath(f"{name}.md").write_text(pagetemplate.capture(COURSE_PAGE, name), encoding="utf-8")


def _course_draft(*ids):
    parts = ["---\nmeta_title: t\nmeta_description: d\n---\n# Learn Quran online\n"]
    for section_id in ids:
        parts.append(f"<!-- section: {section_id} -->\n## {section_id}\n\nshort text here\n")
    return "\n".join(parts)


def test_a_strict_review_has_no_answer_first_aio_or_length_checks(tmp_path):
    niche = make_niche(tmp_path)
    _install(niche, "guide")  # the page's format resolves to the approved strict template
    gates.approve(niche.paths, "template:guide", by="K")
    setup_page(niche, draft=_course_draft("about-the-course", "what-you-get", "pricing", "faq"))
    ids = [c["id"] for c in review.run_review(niche, PAGE_ID)["checks"]]
    assert "exact_sections" in ids
    assert not {"answer_first", "lead_density", "sentence_length", "fact_density", "structure", "length"} & set(ids)


def test_a_strict_review_fails_exact_sections_for_a_reordered_draft(tmp_path):
    niche = make_niche(tmp_path)
    _install(niche, "guide")
    gates.approve(niche.paths, "template:guide", by="K")
    setup_page(niche, draft=_course_draft("about-the-course", "pricing", "what-you-get", "faq"))
    result = next(c for c in review.run_review(niche, PAGE_ID)["checks"] if c["id"] == "exact_sections")
    assert result["status"] == "fail"


def test_template_gate_is_invalidated_when_the_file_changes(tmp_path):
    niche = make_niche(tmp_path)
    _install(niche)
    gates.approve(niche.paths, "template:course-page", by="K")
    assert gates.approval(niche.paths, "template:course-page")
    niche.paths.formats.joinpath("course-page.md").write_text("changed", encoding="utf-8")
    assert gates.approval(niche.paths, "template:course-page") is None


def test_template_gate_names_and_states(tmp_path):
    paths = NichePaths(tmp_path)
    assert gates.gate_file(paths, "template:course-page") == tmp_path / "formats" / "course-page.md"
    with pytest.raises(UserFixableError, match="template:<name>"):
        gates.gate_file(paths, "nope")
    with pytest.raises(UserFixableError, match="template name"):
        gates.gate_file(paths, "template:../x")
    assert "template:course-page" not in gates.all_approvals(paths)
    (tmp_path / "formats").mkdir()
    (tmp_path / "formats" / "course-page.md").write_text("x", encoding="utf-8")
    gates.approve(paths, "template:course-page", by="K")
    assert gates.all_approvals(paths)["template:course-page"]["by"] == "K"


def test_a_money_page_without_a_mapped_template_warns_no_template(tmp_path):
    niche = make_niche(tmp_path, NICHE_MD_TEMPLATES)
    money = {**page("p", "planned"), "page_role": "money", "planned_url": "https://example.com/other/"}
    found = briefdata.template_warnings(niche, money)
    assert len(found) == 1 and found[0].startswith("no_template")
    assert briefdata.template_warnings(niche, {**money, "planned_url": "https://example.com/courses/x/"}) == []
    assert briefdata.template_warnings(niche, {**money, "page_role": "informational"}) == []


def _html_response(html: str) -> bytes:
    body = html.encode("utf-8")
    return (b"HTTP/1.1 200 OK\r\nContent-Type: text/html; charset=utf-8\r\nContent-Length: "
            + str(len(body)).encode() + b"\r\nConnection: close\r\n\r\n" + body)


def test_template_capture_reads_the_page_for_free_and_writes_the_file(tmp_path, monkeypatch, capsys):
    niche = make_niche(tmp_path)
    net = netfakes.Network(monkeypatch, [netfakes.PUBLIC], [_html_response(COURSE_PAGE)])
    code = main(["--niche", str(niche.root), "template", "capture", "http://example.com/courses/x/",
                 "--name", "course-page"])
    assert code == 0 and len(net.attempts) == 1
    assert (niche.paths.formats / "course-page.md").exists()
    assert not niche.paths.spend.exists()  # no paid request
    assert "approve template:course-page" in capsys.readouterr().out


def test_template_capture_refuses_to_overwrite_and_an_unreadable_page(tmp_path, monkeypatch, capsys):
    niche = make_niche(tmp_path)
    _install(niche)
    argv = ["--niche", str(niche.root), "template", "capture", "http://example.com/c/", "--name", "course-page"]
    assert main(argv) == 2 and "already exists" in capsys.readouterr().err
    netfakes.Network(monkeypatch, [netfakes.PUBLIC], [netfakes.moved("ftp://example.com/x")])
    assert main([*argv[:-1], "other"]) == 2 and "could not read" in capsys.readouterr().err


def test_template_list_shows_strict_templates_and_their_approval(tmp_path, capsys):
    niche = make_niche(tmp_path)
    _install(niche)
    assert main(["--niche", str(niche.root), "template", "list"]) == 0
    out = capsys.readouterr().out
    assert "course-page" in out and "NOT approved" in out and "4 sections" in out
    gates.approve(niche.paths, "template:course-page", by="K")
    main(["--niche", str(niche.root), "template", "list"])
    assert "approved by K" in capsys.readouterr().out


# ---- a page_templates template is always strict and always needs its approval (final review I1)

def _loosen(niche, name="course-page"):
    path = niche.paths.formats / f"{name}.md"
    path.write_text(path.read_text(encoding="utf-8").replace("strict: true", "strict: false"), encoding="utf-8")


def test_an_approved_page_template_edited_to_strict_false_is_refused(tmp_path):
    niche = make_niche(tmp_path, NICHE_MD_TEMPLATES)
    _install(niche)
    gates.approve(niche.paths, "template:course-page", by="K")
    _loosen(niche)
    with pytest.raises(GateNotApproved, match="approve template:course-page"):
        formats.load_format(niche, "course-page")


def test_a_page_template_loads_as_strict_even_when_its_file_says_strict_false(tmp_path):
    niche = make_niche(tmp_path, NICHE_MD_TEMPLATES)
    _install(niche)
    _loosen(niche)
    with pytest.raises(GateNotApproved, match="approve template:course-page"):
        formats.load_format(niche, "course-page")
    gates.approve(niche.paths, "template:course-page", by="K")
    assert formats.load_format(niche, "course-page").strict is True


def test_a_page_template_without_a_file_in_the_niche_is_refused_with_the_capture_command(tmp_path):
    niche = make_niche(tmp_path, NICHE_MD_TEMPLATES.replace("course-page", "guide"))
    with pytest.raises(UserFixableError, match="template capture") as caught:
        formats.load_format(niche, "guide")
    assert "page_templates" in str(caught.value)
    assert formats.load_format(niche, "how-to").strict is False  # a format no prefix names is unchanged


def test_review_run_refuses_a_page_template_edited_to_strict_false(tmp_path):
    niche = make_niche(tmp_path, NICHE_MD_TEMPLATES)
    _install(niche)
    gates.approve(niche.paths, "template:course-page", by="K")
    setup_page(niche, draft=_course_draft("about-the-course", "what-you-get", "pricing", "faq"),
               brief_data=brief(format_id="course-page"))
    _make_money(niche)
    _loosen(niche)
    with pytest.raises(GateNotApproved, match="template:course-page"):
        review.run_review(niche, PAGE_ID)


def _make_money(niche, url="https://example.com/courses/tajweed/"):
    data = mapio.load_map(niche.paths.topical_map)
    changed = mapio.update_page(data, PAGE_ID, {"page_role": "money", "planned_url": url})
    mapio.save_map(niche.paths.topical_map, changed, known_types=niche.known_types)


def test_review_reads_the_same_format_brief_check_wants_not_the_raw_format_id(tmp_path):
    niche = make_niche(tmp_path, NICHE_MD_TEMPLATES)
    _install(niche)
    gates.approve(niche.paths, "template:course-page", by="K")
    setup_page(niche, draft=_course_draft("about-the-course", "what-you-get", "pricing", "faq"),
               brief_data=brief(format_id="Course-Page"))
    _make_money(niche)
    with pytest.raises(UserFixableError, match="Course-Page") as caught:
        review.run_review(niche, PAGE_ID)
    assert "'course-page'" in str(caught.value) and "brief check" in str(caught.value)


def test_template_list_keeps_a_page_template_edited_to_strict_false(tmp_path):
    niche = make_niche(tmp_path, NICHE_MD_TEMPLATES)
    _install(niche)
    _loosen(niche)
    assert pagetemplate.template_names(niche) == ["course-page"]
