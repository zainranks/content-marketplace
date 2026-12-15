"""The files a command reaches without spelling their names: wildcards and brace lists, variables set
on the same line, the folders handed to `rm -r`, `mv` and `find`, the name a copied file lands under,
and programs told to work in another folder.

Every command line below is text handed to `guard.decide`; none of them is ever run."""
import os
import time

import pytest
from guardkit import WRITER, bash, make_site

import guard
import guard_globs

FILES = (
    "topical-map.json", "spend.jsonl", "keywords-input.csv", "decisions/approvals.json", "decisions/map.csv",
    "runs/validation/state.json", "serp-cache/serp/abc.json", "briefs/fadl.data.json",
    "briefs/fadl.current.md", "briefs/fadl.brief.json",
    "briefs/fadl.md", "drafts/fadl.md", "reviews/fadl.review.json", "reviews/fadl.review.md",
    "reviews/fadl.judgments.json", "reviews/fadl.factcheck.json", "exports/fadl.md",
    "reviews/fadl.reviewed.md", "packs/fadl.writer.md",
)
OTHER_FILES = ("docs/notes.json", "docs/runs/log.txt", "build/x.pyc", "build/deep/y.pyc", "notes.md")
QUICK_SECONDS = 5.0  # catches a runaway pattern; a shared CI runner can take 2-3 s for a normal run
BIG_TREE_FOLDERS, BIG_TREE_FILES = 40, 60
VERDICTS = ("allow", "deny", "ask")


def fill(root, names):
    for name in names:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("{}", encoding="utf-8")


@pytest.fixture()
def site(tmp_path):
    """A workspace whose `quran` folder is a niche in the middle of its work, next to ordinary folders."""
    root = make_site(tmp_path)
    fill(root / "quran", FILES)
    fill(root, OTHER_FILES)
    return root


def refused(command, site, agent=None):
    kind, reason = bash(command, site, agent=agent)
    return kind == "deny" and reason.startswith("content-agent guard:") and "could change" in reason


# ------------------------------------------------------------------ wildcards and brace lists

@pytest.mark.parametrize("command", [
    "rm quran/*.json",
    "rm quran/topical-map.*",
    "rm quran/topical-map.jso[n]",
    "rm quran/topical-map.jso?",
    "rm quran/topical-map.jso[^x]",
    "rm -f quran/reviews/*.json",
    "rm quran/reviews/fadl.*",
    "rm quran/decisions/*",
    "rm quran/briefs/*.data.*",
    "rm quran/briefs/*.current.*",
    "rm -rf quran/*",
    "rm q*/*.json",
    "rm ./**/*.review.json",
    "rm **/approvals.json",
    "rm quran/{topical-map,keywords}.json",
    "rm quran/{spend.jsonl,niche.md}",
    "rm quran/reviews/fadl.{review,judgments}.json",
    "rm quran/{drafts,reviews}/fadl.*",
    "cp /tmp/new.json quran/topical-map.jso[n]",
    "echo '{}' > quran/topical-map.jso?",
    'rm "quran/"*.json',
    'for f in quran/reviews/*.json; do rm "$f"; done',
    "python3 fix.py quran/reviews/*.review.json",
    "cd quran && rm *.json",
    "cd quran/reviews && rm *",
    "(cd quran && rm -f *.jsonl)",
    "git checkout HEAD~1 -- 'quran/reviews/*.json'",
    "sed -i '' 's/a/b/' quran/*.json",
])
def test_a_pattern_that_reaches_a_file_of_the_scripts_is_refused(site, command):
    assert refused(command, site)


@pytest.mark.parametrize("command", [
    "rm quran/drafts/*.md",
    "rm quran/briefs/*.brief.json",
    "rm quran/exports/*",
    "rm build/*.pyc",
    "rm docs/*.json",
    "rm -f ./*.tmp",
    "rm *.md",
    "ls quran/*.json",
    "cat quran/reviews/*.json | jq .verdict",
    "wc -l quran/**/*.json",
    "grep -l fadl quran/reviews/*.json",
    "cp quran/drafts/*.md /tmp/",
    "python3 tool.py quran/drafts/*.md",
    "rm quran/nothing-here/*.json",
    "rm /nonexistent-folder/*.json",
    "curl -s 'https://example.com/items?page=2&q=[x]' -o /tmp/out.json",
    'python3 -c "print([n * 2 for n in range(3)])"',
    "rm quran/{drafts,exports}/fadl.md",
    "rm quran/briefs/fadl.{md,brief.json}",
    "echo quran/{topical-map,spend}.json",
    "npx prettier --write 'docs/**/*.json'",
])
def test_a_pattern_that_reaches_none_of_them_is_fine(site, command):
    assert bash(command, site) == ("allow", "")


def test_a_pattern_matches_nothing_before_the_file_exists(tmp_path):
    root = make_site(tmp_path)
    assert bash("rm quran/topical-map.*", root) == ("allow", "")
    fill(root / "quran", ("topical-map.json",))
    assert refused("rm quran/topical-map.*", root)


def test_a_pattern_through_a_link_is_followed(site):
    (site / "r2").symlink_to(site / "quran" / "reviews", target_is_directory=True)
    (site / "cache").symlink_to(site / "quran" / "serp-cache" / "serp", target_is_directory=True)
    (site / "map-link.json").symlink_to(site / "quran" / "topical-map.json")
    assert refused("rm r2/*.json", site)
    assert refused("rm cache/*", site)
    assert refused("truncate -s 0 map-link.*", site)


# ------------------------------------------------------------------ variables: never filled in

@pytest.mark.parametrize("command", [
    'N=quran; rm "$N"/*.json',
    "N=quran; rm $N/reviews/*.review.*",
    'NICHE="$PWD/quran"; rm "$NICHE"/topical-map.*',
    "P=topical-map; rm quran/$P.json",
    'rm "$PWD"/quran/*.json',
    'N=quran; for f in $N/reviews/*.json; do rm "$f"; done',
    "D=quran/decisions; rm ${D}/appr*",
    "export N=quran && rm -rf $N/reviews",
])
def test_a_variable_in_a_word_written_next_to_a_niche_is_refused(site, command):
    assert refused(command, site)


@pytest.mark.parametrize("command", [
    'N=quran; rm "$N"/drafts/*.md',
    'N=docs; rm "$N"/*.json',
    'N=$N/x; rm "$N"/*.tmp',
])
def test_a_variable_in_a_word_written_away_from_a_niche_is_fine(site, command):
    elsewhere = site / "elsewhere"
    elsewhere.mkdir()
    assert bash(command, elsewhere) == ("allow", "")
    assert refused(command, site)


def test_reading_through_a_variable_next_to_a_niche_is_fine(site):
    assert bash('N=quran; cat "$N"/*.json', site) == ("allow", "")


def test_a_variable_word_is_refused_next_to_a_niche_wherever_its_fixed_start_leads(site):
    """The fixed start only adds refusals: what is filled in after it may climb out of it (`..`)."""
    assert refused('rm "$HOME"/no-folder-of-this-name-here/*.json', site)


# ------------------------------------------------------------------ whole folders

@pytest.mark.parametrize("command", [
    "rm -rf quran/reviews",
    "rm -r quran/briefs/",
    "rm -Rf quran",
    "rm -rf quran/",
    "rm --recursive quran/reviews",
    "rm -f -r quran/reviews",
    "cd quran && rm -rf reviews",
    "cd quran && rm -rf .",
    "sudo rm -rf quran/reviews",
    "git rm -r quran/reviews",
    "mv quran/reviews /tmp/old-reviews",
    "mv quran /tmp/quran-old",
    "git mv quran/briefs quran/briefs-old",
    "find quran -name '*.json' -delete",
    "find quran -type f -delete",
    "find quran -delete",
    "find quran/reviews -name 'fadl.*' -exec rm {} +",
    "find . -name topical-map.json -delete",
    "find quran -name '*.md' -delete",
    "find quran -name '*.txt' -o -name '*.jsonl' -delete",
    "find quran -not -name '*.md' -delete",
    "find -L quran -type f -delete",
    "find quran -maxdepth 1 -type f -exec sed -i '' 's/a/b/' {} +",
    "sudo find quran/reviews -type f -delete",
    "cd quran && find . -type f -delete",
])
def test_a_command_that_takes_a_whole_folder_reaches_the_files_in_it(site, command):
    assert refused(command, site)


@pytest.mark.parametrize("command", [
    "rm -rf quran/drafts",
    "rm -rf quran/exports quran/drafts",
    "rm -rf build",
    "rm -rf docs",
    "rm -r /nonexistent-folder",
    "rm -f quran/drafts/fadl.md",
    "mv quran/drafts/fadl.md quran/drafts/fadl-old.md",
    "mv notes.md quran",
    "mv /tmp/new-draft.md quran/drafts/",
    "mv build /tmp/old-build",
    "find quran/drafts -name '*.md' -delete",
    "find quran -name '*.json' -exec grep -l fadl {} +",
    "find quran -type f -exec wc -l {} +",
    "find . -name '*.pyc' -delete",
    "find quran -name '*.json'",
    "find build -type f -delete",
    "cp -r quran/briefs /tmp/briefs-copy",
])
def test_a_whole_folder_with_none_of_them_in_it_is_fine(site, command):
    assert bash(command, site) == ("allow", "")


@pytest.mark.parametrize("command", [
    "cp /tmp/topical-map.json quran/",
    "cp /tmp/backup/approvals.json quran/decisions",
    "mv /tmp/fadl.review.json quran/reviews/",
    "cp -r /tmp/backup/runs quran/",
    "rsync -a /tmp/backup/spend.jsonl quran/",
    "install -m 644 /tmp/fadl.data.json quran/briefs",
])
def test_a_file_copied_into_a_folder_keeps_its_name(site, command):
    assert refused(command, site)


@pytest.mark.parametrize("command", [
    "cp /tmp/fadl.md quran/drafts/",
    "cp /tmp/topical-map.json docs/",
    "cp quran/decisions/map.csv /tmp/",
    "cp /tmp/fadl.brief.json quran/briefs/",
])
def test_a_copy_under_another_name_or_into_another_folder_is_fine(site, command):
    assert bash(command, site) == ("allow", "")


# ------------------------------------------------------------------ programs told to work in another folder

@pytest.mark.parametrize("command", [
    "git -C quran checkout -- topical-map.json",
    "git -C quran checkout HEAD~1 -- reviews/fadl.review.json",
    "git -C quran/decisions checkout -- approvals.json",
    "git -C quran -C reviews checkout -- fadl.review.json",
    "git -C quran rm -f 'reviews/*.review.json'",
    "tar -C quran -xf /tmp/b.tar runs",
    "tar -xzf /tmp/b.tgz -C quran topical-map.json",
    "tar -Cquran -xf /tmp/b.tar spend.jsonl",
    "tar --directory=quran -xf /tmp/b.tar spend.jsonl",
    "tar --directory quran -xf /tmp/b.tar decisions/approvals.json",
    'git -C "$NICHE" checkout -- topical-map.json',
    'git -C "$NICHE" clean -fd runs',
    "make -C quran -f /tmp/Makefile topical-map.json",
    "uv run --directory quran python3 fix.py topical-map.json",
    "git -C quran rm -r reviews",
])
def test_a_folder_option_is_followed(site, command):
    assert refused(command, site)


@pytest.mark.parametrize("command", [
    "git -C docs clean -fd runs",
    "git -C quran status",
    "git -C quran diff -- topical-map.json",
    "git -C quran add decisions && git -C quran commit -m 'data: decisions'",
    "git -C quran checkout -- drafts/fadl.md",
    "tar -C docs -xf /tmp/b.tar runs",
    "make -C build clean",
    "grep -C 3 runs docs/notes.json",
    "curl -C - -o /tmp/out.bin https://example.com/actions/runs",
])
def test_a_folder_option_that_leads_elsewhere_is_fine(site, command):
    assert bash(command, site) == ("allow", "")


# ------------------------------------------------------------------ every command line is read

@pytest.mark.parametrize("command", [
    "cd quran && rm -rf reviews",
    "cd quran && rm -rf *",
    "cd quran/reviews && rm -f fadl.*",
    "cd quran && mv reviews old",
])
def test_a_line_that_names_nothing_of_the_plugin_is_still_read(site, command):
    assert refused(command, site)


def test_the_files_of_one_agent_are_reached_the_same_way(site):
    assert refused("rm quran/reviews/*.judgments.json", site, agent=WRITER)
    assert refused("rm quran/reviews/fadl.factcheck.*", site)


# ------------------------------------------------------------------ brace lists and patterns, on their own

def test_a_brace_list_is_written_out():
    assert guard_globs.forms("a/{b,c}.md") == ["a/b.md", "a/c.md"]
    assert guard_globs.forms("{a,b}{1,2}") == ["a1", "a2", "b1", "b2"]
    assert guard_globs.forms("x{a,{b,c}}") == ["xa", "xb", "xc"]
    assert guard_globs.forms("x{,.bak}") == ["x", "x.bak"]
    assert guard_globs.forms("plain/path.json") == ["plain/path.json"]


@pytest.mark.parametrize("word", [
    "${HOME}/{}/{one}", "{a,b", "a,b}", "{}", "${NAME}", "{1..3}", "{a,b}" * 7, "{" * 40 + "a,b" + "}" * 40, "",
])
def test_what_is_not_a_brace_list_or_too_big_a_one_stays_as_it_stands(word):
    assert guard_globs.forms(word) == [word]


def reached(pattern, root):
    found = guard_globs.matches(pattern, str(root), guard_globs.Folders())
    return sorted(os.path.relpath(path, root) for path in found)


def test_a_pattern_reaches_the_files_the_shell_would_hand_over(tmp_path):
    fill(tmp_path, ("a/x.json", "a/y.md", "a/.hidden.json", "a/b/z.json", ".git/c.json", "top.json"))
    assert reached("a/*.json", tmp_path) == ["a/x.json"]
    assert reached("a/.*.json", tmp_path) == ["a/.hidden.json"]
    assert reached("*/x.jso[n]", tmp_path) == ["a/x.json"]
    assert reached("a/x.jso[^m]", tmp_path) == ["a/x.json"]
    assert reached("a/x.jso[!n]", tmp_path) == []
    assert reached("a/?.md", tmp_path) == ["a/y.md"]
    assert reached("*.json", tmp_path) == ["top.json"]
    assert reached("**/*.json", tmp_path) == ["a/b/z.json", "a/x.json", "top.json"]
    assert reached("a/**", tmp_path) == ["a", "a/b", "a/b/z.json", "a/x.json", "a/y.md"]
    assert reached("*/b/z.json", tmp_path) == ["a/b/z.json"]
    assert reached("*/nothing.json", tmp_path) == []
    assert reached("missing/*.json", tmp_path) == []
    assert reached(str(tmp_path / "a") + "/*.md", tmp_path) == ["a/y.md"]
    assert reached("~\x00x/*.json", tmp_path) == []


def test_a_pattern_does_not_go_round_in_circles(tmp_path):
    fill(tmp_path, ("a/x.json",))
    (tmp_path / "a" / "back").symlink_to(tmp_path, target_is_directory=True)
    assert reached("**/*.json", tmp_path) == ["a/x.json"]


def test_a_pattern_stops_at_its_bounds(tmp_path, monkeypatch):
    fill(tmp_path, [f"f{number}.json" for number in range(30)])
    monkeypatch.setattr(guard_globs, "MAX_ENTRIES", 10)
    assert len(guard_globs.matches("*.json", str(tmp_path), guard_globs.Folders())) == 10
    monkeypatch.setattr(guard_globs, "MAX_ENTRIES", 100)
    folders = guard_globs.Folders()
    folders.patterns = 1
    assert guard_globs.matches("f1.*", str(tmp_path), folders)
    assert guard_globs.matches("f1.*", str(tmp_path), folders) == []


def test_a_pattern_cut_short_is_judged_by_its_name(site, monkeypatch):
    monkeypatch.setattr(guard_globs, "MAX_ENTRIES", 0)
    assert refused("rm quran/reviews/*.review.json", site)
    assert bash("rm quran/reviews/*.json", site)[0] in VERDICTS


def test_a_big_tree_is_walked_quickly(site):
    fill(site, [f"big/d{folder}/f{number}.txt"
                for folder in range(BIG_TREE_FOLDERS) for number in range(BIG_TREE_FILES)])
    started = time.monotonic()
    assert bash("rm -rf big", site) == ("allow", "")
    assert bash("find big -name '*.txt' -delete", site) == ("allow", "")
    assert bash("rm " + " ".join(f"big/d{folder}/*.txt" for folder in range(BIG_TREE_FOLDERS)), site) == ("allow", "")
    assert refused("rm -rf big quran/reviews", site)
    assert time.monotonic() - started < QUICK_SECONDS


@pytest.mark.parametrize("command", [
    "rm " + "{a,b}" * 2000,
    "rm " + "*/" * 2000 + "x",
    "rm " + "[" * 5000,
    "rm " + " ".join("*" for _ in range(500)),
    "X=" + "$X" * 500 + "; rm $X/*",
    "find " + "a " * 3000 + "-delete",
    "rm -rf " + "../" * 300,
    "git " + "-C x " * 2000 + "checkout",
    "rm ~\x00x/*.json",
    "rm '~nobody\x00/*' quran/topical-map.jso?",
])
def test_no_pattern_makes_the_guard_slow_or_fail(site, command):
    started = time.monotonic()
    assert bash(command, site)[0] in VERDICTS
    assert time.monotonic() - started < QUICK_SECONDS


def test_a_failure_while_matching_does_not_open_the_gates(site, monkeypatch):
    def broken(pattern, cwd, folders):
        raise RuntimeError("a bug in the matcher")

    monkeypatch.setattr(guard_globs, "matches", broken)
    assert refused("rm quran/*.json", site)
    assert refused("rm -rf quran/reviews", site)
    assert bash("rm build/*.pyc", site) == ("allow", "")
    assert bash("content-agent status", site) == ("allow", "")


def test_the_names_a_pattern_is_checked_against_are_the_guards_own(site):
    """Every file the guard protects is reached by a pattern over its folder: the two lists cannot drift."""
    for pattern, _ in (*guard.OWNED, *guard.RESERVED):
        folder = pattern.split("/")[0] if "/" in pattern else ""
        assert refused(f"rm quran/{folder}/*".replace("//", "/"), site), pattern
