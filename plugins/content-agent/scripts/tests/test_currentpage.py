from contentlib import currentpage

URL = "https://example-academy.com/blog/islamic-homeschool-curriculum/"
IMPORTED_HISTORY = [
    {"at": "2026-12-08", "from": "needs_rewrite", "to": "briefed", "by": "auto (interview approved by Khaled)",
     "note": "brief approved"},
    {"at": "2026-12-08", "from": "briefed", "to": "written", "by": "Khaled", "note": "review passed"},
]
NEW_HISTORY = [
    {"at": "2026-12-08", "from": "planned", "to": "briefed", "by": "x"},
    {"at": "2026-12-08", "from": "briefed", "to": "written", "by": "x"},
]


def test_an_imported_live_page_stays_a_rewrite_after_its_brief_moves_it_on():
    page = {"status": "written", "existing_url": URL, "history": IMPORTED_HISTORY}
    assert currentpage.is_rewrite(page) is True
    assert currentpage.live_url(page) == URL


def test_a_new_page_is_not_a_rewrite():
    page = {"status": "written", "history": NEW_HISTORY}
    assert currentpage.is_rewrite(page) is False
    assert currentpage.live_url(page) is None
