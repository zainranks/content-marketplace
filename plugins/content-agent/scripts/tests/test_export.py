import hashlib

import pytest
from mapkit import cluster, map_of, page, pillar

from contentlib import export, mapio
from contentlib.errors import UserFixableError
from contentlib.niche import load_niche
from contentlib.store import write_json

DRAFT = """---
page_id: fadl
title: "فضل سورة الملك"
meta_title: "فضل"
---
# فضل سورة الملك

مقدمة.

<!-- section: subtopics -->
## تفسير
اقرأ [التفسير](page:tafsir) و[الحكم](page:hukm) و[الرئيسية](page:hub) أيضًا.
"""


@pytest.fixture
def niche(tmp_path):
    (tmp_path / "niche.md").write_text(
        "---\nname: q\ndomain: www.example.com\nlanguage_code: ar\nlocation_code: 2818\n---\n# n\n",
        encoding="utf-8")
    return load_niche(tmp_path)


def save(niche, **statuses):
    pages = [page("hub", "hub", role="hub", status="published", url="https://example.com/hub/")]
    for page_id, status in statuses.items():
        url = f"https://example.com/{page_id}/" if status == "published" else None
        pages.append(page(page_id, page_id, status=status, url=url))
    data = map_of(pillar("p", "hub", [cluster("c", pages)]))
    mapio.save_map(niche.paths.topical_map, data, known_types=niche.known_types)


def write_draft(niche, page_id="fadl", text=DRAFT):
    niche.paths.drafts.mkdir(parents=True, exist_ok=True)
    niche.paths.draft(page_id).write_text(text, encoding="utf-8")


def test_export_needs_a_page_whose_review_passed(niche):
    save(niche, fadl="briefed")
    write_draft(niche)
    with pytest.raises(UserFixableError, match="review"):
        export.export_page(niche, "fadl")
    with pytest.raises(UserFixableError, match="not in the topical map"):
        export.export_page(niche, "ghost")


def test_export_needs_a_draft_with_front_matter(niche):
    save(niche, fadl="written")
    with pytest.raises(UserFixableError, match="draft"):
        export.export_page(niche, "fadl")
    write_draft(niche, text="# no front matter\n")
    with pytest.raises(UserFixableError, match="front matter"):
        export.export_page(niche, "fadl")


def test_export_strips_markers_and_resolves_only_published_links(niche):
    save(niche, fadl="written", tafsir="published", hukm="written")
    write_draft(niche)
    path, unresolved = export.export_page(niche, "fadl")
    text = path.read_text(encoding="utf-8")
    assert path == niche.paths.exports / "fadl.md"
    assert "<!-- section" not in text
    assert "[التفسير](https://example.com/tafsir/)" in text
    assert "[الرئيسية](https://example.com/hub/)" in text
    assert "(page:" not in text and "[الحكم]" not in text and "والحكم" in text
    assert unresolved == ["hukm"]
    assert "title: \"فضل سورة الملك\"" in text and "url:" not in text.split("---")[1]


def test_export_of_a_published_page_adds_its_url_to_the_front_matter(niche):
    save(niche, fadl="published")
    write_draft(niche)
    path, _ = export.export_page(niche, "fadl")
    front = path.read_text(encoding="utf-8").split("---")[1]
    assert 'url: "https://example.com/fadl/"' in front
    export.export_page(niche, "fadl")  # exporting twice does not duplicate the key
    assert path.read_text(encoding="utf-8").count("url:") == 1


def test_publish_marks_the_page_and_reexports_it_and_its_dependants(niche):
    save(niche, fadl="written", tafsir="written")
    write_draft(niche)
    write_draft(niche, "tafsir", DRAFT.replace("page_id: fadl", "page_id: tafsir").replace("page:tafsir", "page:fadl"))
    export.export_page(niche, "tafsir")  # already exported, links to fadl
    result = export.publish(niche, "fadl", "https://www.example.com/fadl/", by="Sam")
    assert result["page_id"] == "fadl" and result["warning"] is None
    assert result["reexported"] == ["fadl", "tafsir"]
    data = mapio.load_map(niche.paths.topical_map)
    published = mapio.find_page(data, "fadl")
    assert published["status"] == "published" and published["url"] == "https://www.example.com/fadl/"
    assert published["history"][-1]["by"] == "Sam"
    assert "https://www.example.com/fadl/" in (niche.paths.exports / "tafsir.md").read_text(encoding="utf-8")


def test_publish_skips_a_dependant_whose_draft_changed_after_its_pass(niche):
    save(niche, fadl="written", tafsir="written")
    write_draft(niche)
    dep = DRAFT.replace("page_id: fadl", "page_id: tafsir").replace("page:tafsir", "page:fadl")
    write_draft(niche, "tafsir", dep)
    _passing_review(niche, dep, "tafsir")
    export.export_page(niche, "tafsir")
    write_draft(niche, "tafsir", dep + "\nتعديل بعد النجاح.\n")
    result = export.publish(niche, "fadl", "https://example.com/fadl/", by="K")
    assert result["reexported"] == ["fadl"] and result["stale"] == ["tafsir"]
    assert mapio.find_page(mapio.load_map(niche.paths.topical_map), "fadl")["status"] == "published"


def test_publish_skips_pages_that_were_never_exported(niche):
    save(niche, fadl="written", tafsir="written")
    write_draft(niche)
    write_draft(niche, "tafsir", DRAFT.replace("page:tafsir", "page:fadl"))
    assert export.publish(niche, "fadl", "https://example.com/fadl/", by="K")["reexported"] == ["fadl"]


def test_publish_refuses_another_domain_before_touching_the_map(niche):
    save(niche, fadl="written")
    write_draft(niche)
    with pytest.raises(UserFixableError, match="other.org.*example.com.*--other-domain"):
        export.publish(niche, "fadl", "https://other.org/fadl/", by="K")
    assert mapio.find_page(mapio.load_map(niche.paths.topical_map), "fadl")["status"] == "written"


def test_publish_takes_another_domain_when_the_person_says_so(niche):
    save(niche, fadl="written")
    write_draft(niche)
    result = export.publish(niche, "fadl", "https://other.org/fadl/", by="K", other_domain=True)
    assert "other.org" in result["warning"] and "example.com" in result["warning"]
    assert mapio.find_page(mapio.load_map(niche.paths.topical_map), "fadl")["url"] == "https://other.org/fadl/"


def test_publish_again_corrects_the_url_of_a_published_page(niche):
    save(niche, fadl="written", tafsir="written")
    write_draft(niche)
    write_draft(niche, "tafsir", DRAFT.replace("page_id: fadl", "page_id: tafsir").replace("page:tafsir", "page:fadl"))
    export.export_page(niche, "tafsir")
    export.publish(niche, "fadl", "https://example.com/fadl-typo/", by="K")
    result = export.publish(niche, "fadl", "https://example.com/fadl/", by="Mona")
    page_now = mapio.find_page(mapio.load_map(niche.paths.topical_map), "fadl")
    assert page_now["status"] == "published" and page_now["url"] == "https://example.com/fadl/"
    last = page_now["history"][-1]
    assert (last["from"], last["to"], last["by"]) == ("published", "published", "Mona")
    assert "fadl-typo" in last["note"]
    assert result["reexported"] == ["fadl", "tafsir"] and result["corrected_from"] == "https://example.com/fadl-typo/"
    assert "https://example.com/fadl/" in (niche.paths.exports / "tafsir.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("url", ["ftp://example.com/a", "example.com/a", "https:///a", "javascript:alert(1)", ""])
def test_publish_rejects_bad_urls_without_touching_the_map(niche, url):
    save(niche, fadl="written")
    write_draft(niche)
    with pytest.raises(UserFixableError, match="URL"):
        export.publish(niche, "fadl", url, by="K")
    assert mapio.find_page(mapio.load_map(niche.paths.topical_map), "fadl")["status"] == "written"


def test_publish_follows_the_status_rules(niche):
    save(niche, fadl="briefed")
    write_draft(niche)
    with pytest.raises(UserFixableError, match="cannot go"):
        export.publish(niche, "fadl", "https://example.com/a/", by="K")


def test_export_of_a_rewrite_says_which_live_page_it_updates(niche):
    save(niche, fadl="written")
    data = mapio.load_map(niche.paths.topical_map)
    live = {"existing_url": "https://example.com/old-fadl/", "url": "https://example.com/old-fadl/",
            "history": [{"at": "2026-12-01", "from": "planned", "to": "needs_rewrite", "by": "x"}]}
    mapio.save_map(niche.paths.topical_map, mapio.update_page(data, "fadl", live), known_types=niche.known_types)
    write_draft(niche)
    text = export.export_page(niche, "fadl")[0].read_text(encoding="utf-8")
    front, body = text.split("---\n", 2)[1:]
    assert body.startswith("تحديث للصفحة: https://example.com/old-fadl/\n\n# فضل سورة الملك")
    assert "تحديث" not in front
    again = export.export_page(niche, "fadl")[0].read_text(encoding="utf-8")
    assert again == text and again.count("تحديث للصفحة") == 1


def test_export_of_a_new_page_has_no_update_line(niche):
    save(niche, fadl="written")
    write_draft(niche)
    assert "تحديث للصفحة" not in export.export_page(niche, "fadl")[0].read_text(encoding="utf-8")


def test_export_of_an_imported_live_page_keeps_the_update_line_after_its_brief(niche):
    url = "https://example-academy.com/blog/islamic-homeschool-curriculum/"
    save(niche, fadl="written")
    data = mapio.load_map(niche.paths.topical_map)
    live = {"existing_url": url, "history": [
        {"at": "2026-12-08", "from": "needs_rewrite", "to": "briefed", "by": "auto", "note": "brief approved"},
        {"at": "2026-12-08", "from": "briefed", "to": "written", "by": "Sam", "note": "review passed"}]}
    mapio.save_map(niche.paths.topical_map, mapio.update_page(data, "fadl", live), known_types=niche.known_types)
    write_draft(niche)
    text = export.export_page(niche, "fadl")[0].read_text(encoding="utf-8")
    assert text.split("---\n", 2)[2].startswith(f"تحديث للصفحة: {url}\n")


def _passing_review(niche, text=DRAFT, page_id="fadl"):
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    write_json(niche.paths.review_json(page_id), {"page_id": page_id, "verdict": "pass", "draft_sha256": digest})


def test_export_follows_the_draft_that_passed_its_review(niche):
    save(niche, fadl="written")
    write_draft(niche)
    _passing_review(niche)
    path, _ = export.export_page(niche, "fadl")
    assert path.exists()


def test_export_refuses_a_draft_edited_after_its_review_passed(niche):
    save(niche, fadl="written")
    write_draft(niche)
    _passing_review(niche)
    write_draft(niche, text=DRAFT + "\nسطر جديد بعد المراجعة.\n")
    with pytest.raises(UserFixableError, match="changed after.*review.*again"):
        export.export_page(niche, "fadl")
    assert not (niche.paths.exports / "fadl.md").exists()


def test_publish_refuses_a_draft_edited_after_its_review_passed(niche):
    save(niche, fadl="written")
    write_draft(niche)
    _passing_review(niche)
    write_draft(niche, text=DRAFT + "\nتعديل.\n")
    with pytest.raises(UserFixableError, match="review"):
        export.publish(niche, "fadl", "https://example.com/fadl/", by="K")
    assert mapio.find_page(mapio.load_map(niche.paths.topical_map), "fadl")["status"] == "written"


def test_export_refuses_when_a_new_pending_review_follows_an_edit_after_a_pass(niche):
    save(niche, fadl="written")
    write_draft(niche)
    passed = hashlib.sha256(DRAFT.encode("utf-8")).hexdigest()
    edited = DRAFT + "\nتعديل بعد النجاح.\n"
    write_draft(niche, text=edited)
    write_json(niche.paths.review_json("fadl"), {
        "page_id": "fadl", "verdict": "pending", "passed_draft_sha256": passed,
        "draft_sha256": hashlib.sha256(edited.encode("utf-8")).hexdigest()})
    with pytest.raises(UserFixableError, match="changed after.*review.*again"):
        export.export_page(niche, "fadl")


def test_a_pending_review_of_a_page_that_never_passed_does_not_block_export(niche):
    save(niche, fadl="written")
    write_draft(niche)
    write_json(niche.paths.review_json("fadl"), {"page_id": "fadl", "verdict": "pending", "draft_sha256": "x"})
    assert export.export_page(niche, "fadl")[0].exists()
