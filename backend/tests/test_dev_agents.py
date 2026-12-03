"""Los agentes de proyecto de `.claude/agents/` (líder + Haiku lee + Sonnet escribe) existen y se pueden commitear.

Son de desarrollo: no van en la imagen Docker ni en los paquetes del producto.
"""

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
AGENTS = ROOT / ".claude" / "agents"
_MCP = "mcp__plugin_codebase-memory_codebase-memory-mcp__"
GRAPH_TOOLS = {
    _MCP + name
    for name in (
        "search_graph",
        "trace_path",
        "get_code_snippet",
        "get_file_outline",
        "get_architecture",
        "query_graph",
        "search_code",
        "index_status",
    )
}


def _agent(name: str):
    text = (AGENTS / f"{name}.md").read_text(encoding="utf-8")
    head, body = re.match(r"---\n(.*?)\n---\n(.*)", text, re.S).groups()
    meta = dict(line.split(":", 1) for line in head.splitlines() if ":" in line)
    return {k: v.strip() for k, v in meta.items()}, body


def test_explore_is_haiku_and_read_only():
    meta, body = _agent("Explore")
    assert meta["name"] == "Explore"
    assert meta["model"] == "haiku"
    assert {t.strip() for t in meta["tools"].split(",")} == {"Read", "Grep", "Glob", *GRAPH_TOOLS}
    assert "No edites nada" in body
    assert 'project="checkpoint"' in body


def test_explore_has_no_writing_tools():
    meta, _ = _agent("Explore")
    tools = {t.strip() for t in meta["tools"].split(",")}
    for banned in ("index_repository", "delete_project", "manage_adr", "ingest_traces"):
        assert not any(t.endswith(f"__{banned}") for t in tools), banned
    assert not tools & {"Edit", "Write", "Bash", "MultiEdit"}


def test_implementer_is_sonnet_and_does_not_delegate():
    meta, body = _agent("implementer")
    assert meta["name"] == "implementer"
    assert meta["model"] == "sonnet"
    disallowed = {t.strip() for t in meta["disallowedTools"].split(",")}
    assert "Agent" in disallowed
    if "tools" in meta:
        assert "Agent" not in {t.strip() for t in meta["tools"].split(",")}
    for rule in ("TDD", "en español", "push", "tag", "versión", "atribución", "líder"):
        assert rule in body, rule


def test_ci_investigator_is_sonnet_and_does_not_delegate():
    meta, body = _agent("ci-investigator")
    assert meta["name"] == "ci-investigator"
    assert meta["model"] == "sonnet"
    assert "Agent" in {t.strip() for t in meta["disallowedTools"].split(",")}
    for rule in ("push", "tag", "merge", "rama", "en español", "atribución", "ci.yml", "UV_PYTHON_INSTALL_DIR"):
        assert rule in body, rule


def test_agents_are_not_git_ignored():
    for name in ("Explore", "implementer", "ci-investigator"):
        r = subprocess.run(["git", "check-ignore", "-q", f".claude/agents/{name}.md"], cwd=ROOT, capture_output=True)
        assert r.returncode == 1, f"{name}.md está ignorado por git"


def test_agents_stay_out_of_docker_context():
    lines = (ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()
    assert ".claude" in lines
