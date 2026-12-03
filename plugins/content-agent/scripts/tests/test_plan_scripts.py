"""The entry points people and skills run as files: scripts/content.py and the three scripts PLAN.md
names in its layout (section 3). Each plan script is a thin door to one CLI command."""
import json
import os
import subprocess
import sys
from pathlib import Path

from review_fixtures import PAGE_ID, setup_page
from review_fixtures import make_niche as make_review_niche
from support import FADL, SLEEP, plan_setup, run_cli

from contentlib import validate
from contentlib.cli.main import main_for

PLUGIN = Path(__file__).resolve().parents[2]
CONTENT = PLUGIN / "scripts" / "content.py"
CLASSIFY = PLUGIN / "skills" / "validate-keywords" / "scripts" / "classify_serp.py"
CLUSTER = PLUGIN / "skills" / "validate-keywords" / "scripts" / "cluster_by_serp.py"
SEMANTIC = PLUGIN / "skills" / "review-content" / "scripts" / "semantic_score.py"
CREDENTIALS = ("DATAFORSEO_USERNAME", "DATAFORSEO_PASSWORD")
TIMEOUT_SECONDS = 60


def run_script(script: Path, *args: str, **env: str) -> subprocess.CompletedProcess:
    """Run a script file the way a person would, without DataForSEO credentials (nothing may be bought)."""
    clean = {name: value for name, value in os.environ.items() if name not in CREDENTIALS}
    return subprocess.run([sys.executable, str(script), *args], capture_output=True, encoding="utf-8",
                          timeout=TIMEOUT_SECONDS, check=False, env={**clean, **env})


def validated(tmp_path):
    niche, _, fetcher = plan_setup(tmp_path)
    validate.run(niche, fetcher)
    return niche


def test_cluster_by_serp_prints_the_pages_and_the_keywords_that_share_them(tmp_path):
    niche = validated(tmp_path)

    done = run_script(CLUSTER, "--niche", str(niche.root), "--json")

    assert done.returncode == 0, done.stderr
    groups = {entry["head"]: entry for entry in json.loads(done.stdout)}
    assert groups[FADL]["members"] == [{"keyword": SLEEP, "shared_urls": 7}]


def test_classify_serp_labels_one_keyword_from_its_serp(tmp_path):
    niche = validated(tmp_path)  # the SERP is cached, so the script needs no network

    done = run_script(CLASSIFY, FADL, "--json", "--niche", str(niche.root))

    assert done.returncode == 0, done.stderr
    record = json.loads(done.stdout)
    assert record["keyword"] == FADL and record["classification"]["content_type"] == "blog_post"
    assert len(record["results"]) == 10


def test_semantic_score_reports_how_much_of_the_brief_a_draft_covers(tmp_path):
    niche = make_review_niche(tmp_path)
    setup_page(niche)

    done = run_script(SEMANTIC, PAGE_ID, f"--niche={niche.root}", "--json")

    assert done.returncode == 0, done.stderr
    report = json.loads(done.stdout)
    assert 0 <= report["score"] <= 1 and report["threshold"] == 0.85 and report["total"] > 0


def test_a_plan_script_explains_a_wrong_call_like_the_cli_does(tmp_path):
    done = run_script(CLUSTER, "--niche", str(tmp_path))
    assert done.returncode == 2 and "niche.md" in done.stderr and "Traceback" not in done.stderr


def test_arabic_output_does_not_depend_on_the_terminal_encoding(tmp_path):
    niche = validated(tmp_path)

    done = run_script(CONTENT, "--niche", str(niche.root), "validate", "groups", PYTHONIOENCODING="ascii")

    assert done.returncode == 0, done.stderr
    assert FADL in done.stdout and SLEEP in done.stdout


def test_main_for_accepts_the_niche_option_anywhere(tmp_path, capsys):
    niche = validated(tmp_path)
    expected = run_cli(capsys, niche, "validate", "groups", "--json")[1]

    for argv in (["--json", "--niche", str(niche.root)], [f"--niche={niche.root}", "--json"]):
        code = main_for(("validate", "groups"), argv)
        assert code == 0 and capsys.readouterr().out == expected
