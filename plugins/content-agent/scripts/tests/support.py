"""Shared test helpers: a niche folder on disk, raw DataForSEO-shaped SERPs, and a fake client
that answers from memory and counts its calls (tests never touch the network)."""
from __future__ import annotations

from pathlib import Path

import yaml

from contentlib.cli import common
from contentlib.cli.main import main
from contentlib.dfs import DfsError
from contentlib.fetcher import Fetcher
from contentlib.niche import Niche, load_niche
from contentlib.store import write_csv

BASE_CONFIG = {
    "name": "quran", "domain": "example.com", "language_code": "ar", "location_code": 2818,
    "supported_types": ["blog_post", "hub", "text_page"],
    "custom_types": [{"id": "text_page", "label": "صفحة نص", "intent": "informational",
                      "title_patterns": ["مكتوبة"]}],
    "competitors": ["rival-one.com", "rival-two.com"],
}
SERP_COST = 0.0035


def make_niche(root: Path, body: str = "# Niche\n", **overrides: object) -> Niche:
    config = {**BASE_CONFIG, **overrides}
    front = yaml.safe_dump(config, allow_unicode=True, sort_keys=False)
    root.mkdir(parents=True, exist_ok=True)
    (root / "niche.md").write_text(f"---\n{front}---\n{body}", encoding="utf-8")
    return load_niche(root)


def organic_item(rank: int, url: str, title: str, **extra: object) -> dict:
    return {"type": "organic", "rank_group": rank, "rank_absolute": rank, "url": url,
            "domain": url.split("/")[2], "title": title, "description": "وصف", **extra}


def make_serp(keyword: str, results: list[tuple[str, str]], extra_items: list[dict] | None = None) -> dict:
    """A raw `result[0]`: `results` is the organic top N as (url, title), in rank order."""
    items = [organic_item(rank, url, title) for rank, (url, title) in enumerate(results, start=1)]
    return {"keyword": keyword, "check_url": "https://www.google.com/search?q=x",
            "items": [*(extra_items or []), *items]}


def blog_results(prefix: str, count: int = 10, title: str = "فضل سورة الملك", start: int = 1) -> list[tuple[str, str]]:
    """`count` article-looking results on distinct sites: https://<prefix><n>.com/blog/post."""
    return [(f"https://{prefix}{n}.com/blog/post", title) for n in range(start, start + count)]


class FakeDfs:
    """Stands in for DfsClient. Unknown keywords get an empty SERP; `fail` lists the keywords (SERP) and
    competitors (gap) whose request raises."""

    def __init__(self, serps: dict[str, dict] | None = None, overview: dict[str, dict] | None = None,
                 ads: dict[str, int | None] | None = None, pages: dict[str, dict] | None = None,
                 gaps: dict[str, list[dict]] | None = None, ranked: dict[str, list[dict]] | None = None) -> None:
        self.serps = serps or {}
        self.overview = overview or {}
        self.ads = ads or {}
        self.pages = pages or {}
        self.gaps = gaps or {}
        self.ranked = ranked or {}
        self.fail: set[str] = set()
        self.ads_error = False
        self.ads_spelling: dict[str, str] = {}  # keyword -> the spelling Google Ads answers with
        self.related: dict[str, list[dict]] = {}  # seed -> Labs related keywords
        self.suggested: dict[str, list[dict]] = {}  # seed -> Labs keyword suggestions
        self.calls: list[tuple] = []

    def count(self, name: str) -> int:
        return sum(1 for call in self.calls if call[0] == name)

    def serp(self, keyword: str, location_code: int, language_code: str, device: str,
             depth: int = 20) -> tuple[dict | None, float]:
        self.calls.append(("serp", keyword, location_code, language_code, device))
        if keyword in self.fail:
            raise DfsError("40501: Invalid Field")
        return self.serps.get(keyword), SERP_COST

    def keyword_overview(self, keywords: list[str], location_code: int,
                         language_code: str) -> tuple[dict[str, dict], float]:
        self.calls.append(("overview", tuple(keywords)))
        return {k: self.overview[k] for k in keywords if k in self.overview}, 0.01 + 0.0001 * len(keywords)

    def ads_search_volume(self, keywords: list[str], location_code: int,
                          language_code: str) -> tuple[dict[str, int | None], float]:
        self.calls.append(("ads", tuple(keywords)))
        if self.ads_error:
            raise DfsError("40501: Invalid Field: 'keywords'")
        return {self.ads_spelling.get(k, k).lower(): self.ads.get(k) for k in keywords}, 0.09

    def related_keywords(self, keyword: str, location_code: int, language_code: str,
                         limit: int) -> tuple[list[dict], float]:
        self.calls.append(("related", keyword, limit))
        return list(self.related.get(keyword, []))[:limit], 0.0105

    def keyword_suggestions(self, keyword: str, location_code: int, language_code: str,
                            limit: int) -> tuple[list[dict], float]:
        self.calls.append(("suggestions", keyword, limit))
        return list(self.suggested.get(keyword, []))[:limit], 0.0102

    def content_parsing(self, url: str, accept_language: str = "") -> tuple[dict | None, float]:
        self.calls.append(("page", url))
        return self.pages.get(url), 0.0002

    def domain_gap(self, competitor: str, own_domain: str, location_code: int, language_code: str,
                   min_volume: int, max_rank: int, limit: int) -> tuple[list[dict], float]:
        self.calls.append(("gap", competitor, own_domain, min_volume, max_rank, limit))
        if competitor in self.fail:
            raise DfsError("40501: Invalid Field: 'target2'")
        return self.gaps.get(competitor, []), 0.02

    def ranked_keywords(self, target: str, location_code: int, language_code: str, min_volume: int,
                        max_rank: int, limit: int) -> tuple[list[dict], float]:
        self.calls.append(("ranked", target, min_volume, max_rank, limit))
        return self.ranked.get(target, []), 0.03


# ---- The plan's worked example (PLAN.md §2): five keywords around one surah.
FADL, SLEEP, TEXT, TAFSIR, MP3 = (
    "فضل سورة الملك", "فضل قراءة سورة الملك قبل النوم", "سورة الملك مكتوبة", "تفسير سورة الملك", "سورة الملك mp3",
)
PLAN_INPUT_ROWS = [
    {"keyword": FADL, "type": "main", "notes": ""},
    {"keyword": SLEEP, "type": "secondary", "notes": ""},
    {"keyword": TEXT, "type": "main", "notes": ""},
    {"keyword": TAFSIR, "type": "secondary", "notes": ""},
    {"keyword": MP3, "type": "main", "notes": ""},
]
PLAN_PAA = {"type": "people_also_ask", "rank_absolute": 3,
            "items": [{"title": "ما فضل سورة الملك؟"}, {"title": TAFSIR}]}
PLAN_RELATED = {"type": "related_searches", "rank_absolute": 30, "items": ["سورة الملك للأطفال", FADL]}
WEAK_KEYWORD = "كلمة"


def plan_serps() -> dict[str, dict]:
    videos = [(f"https://www.youtube.com/watch?v={n}", "سورة الملك mp3") for n in range(8)]
    return {
        FADL: make_serp(FADL, blog_results("site"), [PLAN_PAA, PLAN_RELATED]),
        SLEEP: make_serp(SLEEP, blog_results("site", 7) + blog_results("other", 3)),
        TEXT: make_serp(TEXT, [(f"https://text{n}.com/page", "سورة الملك مكتوبة كاملة") for n in range(10)]),
        TAFSIR: make_serp(TAFSIR, blog_results("tafsir", title="تفسير سورة الملك")),
        MP3: make_serp(MP3, videos + blog_results("audio", 2)),
    }


def plan_overview() -> dict[str, dict]:
    volumes = {FADL: 5400, SLEEP: 880, TEXT: 9900, TAFSIR: 2400, MP3: 12000}
    return {k: {"search_volume": v, "keyword_difficulty": 12, "intent": "informational"} for k, v in volumes.items()}


def weak_example() -> tuple[list[dict], dict[str, dict], dict[str, dict]]:
    """One keyword whose top 10 gives the script nothing to go on: (input rows, serps, overview)."""
    rows = [{"keyword": WEAK_KEYWORD, "type": "main", "notes": ""}]
    weak = [(f"https://plain{n}.net/some-page", "عنوان") for n in range(10)]
    overview = {WEAK_KEYWORD: {"search_volume": 500, "keyword_difficulty": 5, "intent": None}}
    return rows, {WEAK_KEYWORD: make_serp(WEAK_KEYWORD, weak)}, overview


def plan_setup(root: Path, rows: list[dict] | None = None, serps: dict[str, dict] | None = None,
               overview: dict[str, dict] | None = None, **niche_overrides: object) -> tuple[Niche, FakeDfs, Fetcher]:
    """A niche with keywords-input.csv and a fake DataForSEO behind its fetcher."""
    niche = make_niche(root, **niche_overrides)
    write_csv(niche.paths.keywords_input, PLAN_INPUT_ROWS if rows is None else rows, ["keyword", "type", "notes"])
    fake = FakeDfs(serps=plan_serps() if serps is None else serps,
                   overview=plan_overview() if overview is None else overview)
    return niche, fake, Fetcher(niche, client_factory=lambda: fake)


def use_fake_dfs(monkeypatch: object, fake: FakeDfs) -> None:
    """Make every CLI command talk to `fake` instead of DataForSEO."""
    monkeypatch.setattr(common, "make_fetcher", lambda niche: Fetcher(niche, client_factory=lambda: fake))


def run_cli(capsys: object, niche: Niche, *argv: str) -> tuple[int, str, str]:
    code = main(["--niche", str(niche.root), *argv])
    captured = capsys.readouterr()
    return code, captured.out, captured.err
