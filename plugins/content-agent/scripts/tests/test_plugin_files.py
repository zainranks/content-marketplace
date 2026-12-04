"""The plugin's own files: manifests, the MCP server entry, the hook wiring and the launcher."""
import json
import os
import re
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import pytest

import guard

PLUGIN = Path(guard.__file__).resolve().parents[1]
REPO = PLUGIN.parents[1]
LAUNCHER = PLUGIN / "bin" / "content-agent"
RUN_GUARD = PLUGIN / "hooks" / "run-guard.sh"
SEMVER = re.compile(r"^\d+\.\d+\.\d+$")
ENV_REFERENCE = re.compile(r"^\$\{[A-Z][A-Z0-9_]*(?::-[^}]*)?\}$")
SHELL_TOOLS = ("cat", "dirname")


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


# ------------------------------------------------------------------ manifests

def test_the_marketplace_lists_the_plugin_from_its_folder():
    market = load(REPO / ".claude-plugin" / "marketplace.json")
    assert market["name"] == "content-marketplace" and market["owner"]["name"].strip()
    entry = next(p for p in market["plugins"] if p["name"] == "content-agent")
    assert (REPO / entry["source"] / ".claude-plugin" / "plugin.json").is_file()
    assert "version" not in entry, "the version lives in plugin.json only"


def test_the_plugin_manifest_names_and_versions_the_plugin():
    manifest = load(PLUGIN / ".claude-plugin" / "plugin.json")
    assert manifest["name"] == "content-agent"
    assert SEMVER.match(manifest["version"]) and manifest["description"].strip()


def test_the_dataforseo_server_is_pinned_and_holds_no_credentials():
    server = load(PLUGIN / ".mcp.json")["mcpServers"]["dataforseo"]
    assert server["command"] == "npx"
    assert any(re.fullmatch(r"dataforseo-mcp-server@\d+\.\d+\.\d+", arg) for arg in server["args"])
    assert {"DATAFORSEO_USERNAME", "DATAFORSEO_PASSWORD"} <= set(server["env"])
    for name, value in server["env"].items():
        assert ENV_REFERENCE.match(value), f"{name} must come from the machine's environment, not from the repo"


# ------------------------------------------------------------------ hooks

def hook_entries() -> list[dict]:
    return load(PLUGIN / "hooks" / "hooks.json")["hooks"]["PreToolUse"]


@pytest.mark.parametrize("tool", ["Bash", *guard.WRITE_TOOLS, guard.DFS_TOOLS + "api_request"])
def test_the_guard_is_wired_to_every_tool_it_judges(tool):
    assert any(re.fullmatch(entry["matcher"], tool) for entry in hook_entries())


def test_the_hook_commands_point_at_files_of_the_plugin():
    commands = [hook["command"] for entry in hook_entries() for hook in entry["hooks"]]
    assert commands
    for command in commands:
        relative = re.search(r"\$\{CLAUDE_PLUGIN_ROOT\}/([\w./-]+)", command)
        assert relative and (PLUGIN / relative.group(1)).is_file(), command
        assert f'"${{CLAUDE_PLUGIN_ROOT}}/{relative.group(1)}"' in command, "quote the path: folders have spaces"


def event(command: str) -> str:
    return json.dumps({"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(REPO)})


def run_guard(text: str, env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(["sh", str(RUN_GUARD)], input=text, capture_output=True, text=True, env=env, check=False)


def test_the_wrapper_refuses_asks_and_allows_like_the_guard():
    refused = run_guard(event("content-agent approve map --by Khaled"))
    assert refused.returncode == 2 and refused.stderr.startswith("content-agent guard:") and refused.stdout == ""
    asked = run_guard(event("content-agent validate run --approve-cost"))
    assert asked.returncode == 0
    assert json.loads(asked.stdout)["hookSpecificOutput"]["permissionDecision"] == "ask"
    allowed = run_guard(event("content-agent status"))
    assert (allowed.returncode, allowed.stdout, allowed.stderr) == (0, "", "")


def test_the_wrapper_passes_the_event_through_unchanged():
    tricky = event("printf '%s\\n' \"content-agent approve map --by 'خالد'\" && echo \\\\done")
    assert run_guard(tricky).returncode == guard.main(stdin=_Reader(tricky), stdout=_Sink(), stderr=_Sink())


class _Reader:
    def __init__(self, text: str) -> None:
        self.text = text

    def read(self) -> str:
        return self.text


class _Sink:
    def write(self, text: str) -> None:
        pass


def tools_folder(tmp_path: Path, **programs: str) -> dict:
    """An environment whose PATH holds the shell tools the wrappers need plus the given programs
    (name -> the text of a shell script)."""
    folder = tmp_path / "bin"
    folder.mkdir()
    for name in SHELL_TOOLS:
        (folder / name).symlink_to(shutil.which(name))
    for name, body in programs.items():
        script = folder / name
        script.write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
        script.chmod(script.stat().st_mode | stat.S_IXUSR)
    return {"PATH": str(folder), "HOME": str(tmp_path)}


def test_the_wrapper_lets_the_call_through_when_no_python_exists(tmp_path):
    done = subprocess.run(["/bin/sh", str(RUN_GUARD)], input=event("content-agent approve map --by K"),
                          capture_output=True, text=True, env=tools_folder(tmp_path), check=False)
    assert done.returncode == 1 and "skipped" in done.stderr and done.stdout == ""


def test_the_wrapper_moves_on_from_a_python_that_does_not_run(tmp_path):
    env = tools_folder(tmp_path, python3='echo "Python was not found" >&2\nexit 49',
                       python=f'exec "{sys.executable}" "$@"')
    done = subprocess.run(["/bin/sh", str(RUN_GUARD)], input=event("content-agent approve map --by K"),
                          capture_output=True, text=True, env=env, check=False)
    assert done.returncode == 2 and "content-agent guard:" in done.stderr


# ------------------------------------------------------------------ the launcher

def test_the_launcher_is_an_executable_shell_script():
    assert LAUNCHER.read_text(encoding="utf-8").startswith("#!/bin/sh\n")
    assert os.access(LAUNCHER, os.X_OK)
    assert os.access(RUN_GUARD, os.X_OK)


def test_the_launcher_runs_the_command_line_through_uv(tmp_path):
    env = tools_folder(tmp_path, uv='printf "%s\\n" "$@"')
    done = subprocess.run([str(LAUNCHER), "status", "--json", "two words"], capture_output=True, text=True,
                          env=env, check=False)
    lines = done.stdout.splitlines()
    assert done.returncode == 0, done.stderr
    assert lines[:1] == ["run"] and "--script" in lines
    script = Path(lines[lines.index("--script") + 1])
    assert script.resolve() == (PLUGIN / "scripts" / "content.py").resolve()
    assert lines[-3:] == ["status", "--json", "two words"]


def test_the_launcher_falls_back_to_a_python_that_has_the_libraries(tmp_path):
    env = tools_folder(tmp_path, python3=f'exec "{sys.executable}" "$@"')
    done = subprocess.run([str(LAUNCHER), "--help"], capture_output=True, text=True, env=env, check=False)
    assert done.returncode == 0, done.stderr
    assert "content-agent" in done.stdout and "validate" in done.stdout


def test_the_launcher_says_what_to_install_when_nothing_can_run_it(tmp_path):
    env = tools_folder(tmp_path, python3='exit 1')
    done = subprocess.run([str(LAUNCHER), "status"], capture_output=True, text=True, env=env, check=False)
    assert done.returncode == 127 and "uv" in done.stderr and "astral.sh" in done.stderr


def test_the_launcher_works_through_a_symlink(tmp_path):
    env = tools_folder(tmp_path, uv='printf "%s\\n" "$@"')
    link = tmp_path / "content-agent"
    link.symlink_to(LAUNCHER)
    env["PATH"] += os.pathsep + os.path.dirname(shutil.which("readlink"))
    done = subprocess.run([str(link), "status"], capture_output=True, text=True, env=env, check=False)
    assert done.returncode == 0 and str((PLUGIN / "scripts" / "content.py").resolve()) in done.stdout
