"""The plugin's skills and agents: front matter, the tools each agent holds, and the commands and
files their text names."""
from pathlib import Path

import pytest
import yaml
from plugin_docs import (
    command_problems,
    front_matter,
    markdown_files,
    path_references,
    problems_in,
)

import guard
from contentlib import brief

PLUGIN = Path(guard.__file__).resolve().parents[1]
REPO = PLUGIN.parents[1]
SKILLS = (
    "setup-niche", "validate-keywords", "build-topical-map", "gap-analysis", "content-brief",
    "write-content", "review-content", "coverage-audit", "content-status", "autopilot", "import-mastersheet",
    "write-articles",
)
AGENTS = ("seo-researcher", "content-writer", "content-reviewer", "fact-checker", "brief-writer")
DFS_SERVER_TOOLS = "mcp__plugin_content-agent_dataforseo__"
DESCRIPTION_MAX_CHARS = 1024
SKILL_MAX_LINES = 500


# ------------------------------------------------------------------ skills and agents

@pytest.mark.parametrize("name", SKILLS)
def test_every_skill_has_its_front_matter(name):
    path = PLUGIN / "skills" / name / "SKILL.md"
    meta, body = front_matter(path)
    assert meta["name"] == name
    assert 0 < len(meta["description"]) <= DESCRIPTION_MAX_CHARS
    assert body.strip() and len(path.read_text(encoding="utf-8").splitlines()) <= SKILL_MAX_LINES
    assert "working-rules.md" in body, "every skill points to the shared working rules"


def test_there_is_no_skill_folder_without_a_skill():
    folders = {path.name for path in (PLUGIN / "skills").iterdir() if path.is_dir()}
    assert folders == set(SKILLS)


@pytest.mark.parametrize("name", AGENTS)
def test_every_agent_has_its_front_matter(name):
    meta, body = front_matter(PLUGIN / "agents" / f"{name}.md")
    assert meta["name"] == name and meta["description"].strip() and body.strip()
    assert tools_of(meta), "an agent with no tools line inherits every tool"


def tools_of(meta: dict) -> list[str]:
    raw = meta.get("tools") or []
    return [item.strip() for item in (raw.split(",") if isinstance(raw, str) else raw) if item.strip()]


def agent_tools(name: str) -> list[str]:
    return tools_of(front_matter(PLUGIN / "agents" / f"{name}.md")[0])


def test_only_the_researcher_holds_the_dataforseo_tools():
    holders = [name for name in AGENTS if any(tool.startswith(DFS_SERVER_TOOLS) for tool in agent_tools(name))]
    assert holders == ["seo-researcher"]


def test_no_agent_can_dispatch_other_agents():
    assert not [name for name in AGENTS if {"Agent", "Task"} & set(agent_tools(name))]


@pytest.mark.parametrize("name, forbidden", [
    ("seo-researcher", {"Write", "Edit", "MultiEdit", "NotebookEdit"}),
    ("content-writer", {"Bash"}),
    ("content-reviewer", {"Bash", "Edit", "MultiEdit"}),
    ("fact-checker", {"Bash", "Edit", "MultiEdit", "WebSearch", "WebFetch"}),
    ("brief-writer", {"Bash", "WebSearch", "WebFetch"}),
])
def test_each_agent_is_limited_to_its_job(name, forbidden):
    assert not forbidden & set(agent_tools(name))


def test_only_the_fact_checker_runs_on_a_smaller_model():
    """The writer, the brief writer and the reviewer keep the session's model: quality comes first."""
    models = {name: front_matter(PLUGIN / "agents" / f"{name}.md")[0].get("model") for name in AGENTS}
    assert models == {name: ("sonnet" if name == "fact-checker" else None) for name in AGENTS}


@pytest.mark.parametrize("name", ["content-writer", "content-reviewer", "fact-checker", "brief-writer"])
def test_the_agents_that_read_inputs_take_a_pack(name):
    text = (PLUGIN / "agents" / f"{name}.md").read_text(encoding="utf-8")
    assert "pack" in text and "first message reads every part of the pack" in text and "all at once" in text


def test_the_agents_match_the_roles_the_guard_knows():
    assert set(guard.ROLE_SCOPE) == set(AGENTS)


# ------------------------------------------------------------------ the checker of the text itself

@pytest.mark.parametrize("text", [
    "Run `content-agent status --json`.",
    "`content-agent validate run [--approve-cost] [--limit N]`",
    '`! content-agent approve brief:<page-id> --by "<name>"`',
    "`content-agent --niche quran map show --status planned`",
    "`content-agent <command>` and `content-agent validate ...`",
    "`content-agent brief reclassify|keep PAGE --by NAME`",
    "`content-agent map show --json | jq .`",
    "The content-agent plugin is not a command, and neither is `content-agent`.",
    "`/content-agent:setup-niche`, `content-agent:seo-researcher`, `plugins/content-agent/bin`",
    '```\ncontent-agent gap place "كلمة" --pillar p --cluster c --by agent --reason "why"\n```',
    '```json\n{ "permissions": { "allow": ["Bash(content-agent *)"] } }\n```',
])
def test_real_commands_pass_the_text_check(text):
    assert problems_in(text) == []


@pytest.mark.parametrize("text, wrong", [
    ("`content-agent nope`", "content-agent nope"),
    ("`content-agent map publish x`", "content-agent map publish"),
    ("`content-agent status --jsno`", "--jsno"),
    ("```\ncontent-agent review finalise page\n```", "content-agent review finalise"),
    ("`content-agent brief reclassify|kept PAGE`", "content-agent brief kept"),
    ("`content-agent publish page --url u --by n --force`", "--force"),
])
def test_a_command_that_does_not_exist_is_caught(text, wrong):
    found = problems_in(text, "file.md")
    assert len(found) == 1 and wrong in found[0] and found[0].startswith("file.md:")


# ------------------------------------------------------------------ what the text points to

def test_the_commands_named_in_the_text_exist():
    problems = [problem for path in markdown_files(REPO) for problem in command_problems(path)]
    assert not problems, "\n".join(problems)


def test_the_files_named_in_the_text_exist():
    missing = [f"{path.relative_to(REPO)}: {reference}" for path in markdown_files(PLUGIN)
               for reference, target in path_references(path, PLUGIN) if not target.exists()]
    assert not missing, "\n".join(missing)


def test_the_brief_fields_file_exists_where_the_command_line_says():
    assert "references/brief-json.md" in brief.BRIEF_FIELDS_DOC
    assert (PLUGIN / "skills" / "content-brief" / "references" / "brief-json.md").is_file()


def test_the_niche_template_points_to_a_fact_check_guide_that_exists():
    template = (PLUGIN / "templates" / "niche.md").read_text(encoding="utf-8")
    assert "docs/fact-check.md" in template and (REPO / "docs" / "fact-check.md").is_file()


def test_front_matter_is_plain_yaml():
    for path in [*(PLUGIN / "skills").glob("*/SKILL.md"), *(PLUGIN / "agents").glob("*.md")]:
        text = path.read_text(encoding="utf-8")
        assert text.startswith("---\n"), path
        yaml.safe_load(text.split("---\n", 2)[1])


def test_no_skill_or_agent_suggests_skipping_permissions():
    texts = [path.read_text(encoding="utf-8") for path in [*(PLUGIN / "skills").glob("*/SKILL.md"),
                                                           *(PLUGIN / "agents").glob("*.md")]]
    assert not [text for text in texts if "dangerously" in text]


def test_the_autopilot_stop_list_names_the_approval_lines_and_brief_data_is_per_page():
    body = (PLUGIN / "skills" / "autopilot" / "SKILL.md").read_text(encoding="utf-8")
    stops = body.split("## Allowed stops", 1)[1].split("## 1.", 1)[0]
    assert "approve interview:all-pending" in stops and "approve template:<name>" in stops
    researcher = (PLUGIN / "agents" / "seo-researcher.md").read_text(encoding="utf-8")
    assert "brief data <ids>" not in body and "pass the ids together" not in researcher


def test_the_autopilot_asks_a_person_for_every_approval_it_needs():
    body = (PLUGIN / "skills" / "autopilot" / "SKILL.md").read_text(encoding="utf-8")
    assert '`! content-agent approve interview:all-pending --by "<name>"`' in body
    assert not [line for line in body.splitlines() if line.lstrip().startswith("content-agent approve")]


def test_the_autopilot_labels_a_person_only_suggestion_as_a_draft_to_replace():
    body = (PLUGIN / "skills" / "autopilot" / "SKILL.md").read_text(encoding="utf-8")
    interview = body.split("## 3.", 1)[1].split("## 4.", 1)[0]
    assert "`suggestion_source` = `person`" in interview and "`suggestion_label`" in interview
    assert "labelled as a draft" in interview and "only the client knows" in interview
    assert "with its suggested answer" in interview  # the person's ruling: every question keeps a suggestion


def test_the_autopilot_blocks_a_money_page_whose_person_chose_to_wait_for_a_template():
    body = (PLUGIN / "skills" / "autopilot" / "SKILL.md").read_text(encoding="utf-8")
    research = body.split("## 2.", 1)[1].split("## 3.", 1)[0]
    assert "`wait`" in research and "blocked" in research and "template capture" in research
