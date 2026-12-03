"""Shared helpers for the fact-check tests: build a niche folder with a tiny corpus."""
from __future__ import annotations

from pathlib import Path

import yaml

from contentlib.niche import Niche, load_niche

QURAN_CORPUS = """# key|unit|text (plain letters, no diacritics)
1|1|بسم الله الرحمن الرحيم
1|2|الحمد لله رب العالمين
1|3|الرحمن الرحيم

112|1|قل هو الله احد
112|2|الله الصمد
112|3|لم يلد ولم يولد
112|4|ولم يكن له كفوا احد
27|30|انه من سليمان وانه بسم الله الرحمن الرحيم
55|13|فباي الاء ربكما تكذبان
55|14|خلق الانسان من صلصال كالفخار
55|16|فباي الاء ربكما تكذبان
"""

QURAN_NAMES = "name,key\nالفاتحة,1\nفاتحة الكتاب,1\nالإخلاص,112\nالنمل,27\nالرحمن,55\n"

QURAN_FACT_CHECK = {
    "corpora": [{
        "id": "quran",
        "file": "sources/quran.txt",
        "quote_pattern": "﴿(?P<text>[^﴾]+)﴾",
        "citation_pattern": "\\[(?P<name>[^:\\]]+):\\s*(?P<ref>[0-9٠-٩\\-–، ,]+)\\]",
        "names_file": "sources/names.csv",
        "require_citation": True,
    }],
}

ENGLISH_CORPUS = "ode|1|Shall I compare thee to a summer day\node|2|Thou art more lovely and more temperate\n"
ENGLISH_NAMES = "name,key\nOde,ode\n"
ENGLISH_FACT_CHECK = {
    "corpora": [{
        "id": "poems",
        "file": "sources/poems.txt",
        "quote_pattern": "\"(?P<text>[^\"]+)\"",
        "citation_pattern": "\\((?P<name>[A-Za-z ]+)\\s+(?P<ref>[0-9\\-]+)\\)",
        "names_file": "sources/names.csv",
        "require_citation": True,
    }],
}


def write_niche(
    root: Path,
    fact_check: object,
    files: dict[str, str] | None = None,
) -> Niche:
    """Create niche.md (with the given fact_check value) and the given files under the niche folder."""
    meta = {"name": "test", "domain": "example.com", "language_code": "ar", "location_code": 2818,
            "fact_check": fact_check}
    text = "---\n" + yaml.safe_dump(meta, allow_unicode=True) + "---\n# Niche\n"
    root.mkdir(parents=True, exist_ok=True)
    (root / "niche.md").write_text(text, encoding="utf-8")
    for name, content in (files or {}).items():
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    return load_niche(root)


def quran_niche(root: Path, fact_check: object = None) -> Niche:
    return write_niche(
        root,
        QURAN_FACT_CHECK if fact_check is None else fact_check,
        {"sources/quran.txt": QURAN_CORPUS, "sources/names.csv": QURAN_NAMES},
    )
