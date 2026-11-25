"""/foundry is the source of truth for agent prompts and definitions; the backend image carries a synced copy."""
from pathlib import Path

import yaml

from app.agents.base import AGENT_NAMES, AGENT_VERSIONS

ROOT = Path(__file__).resolve().parents[2]


def test_backend_prompts_in_sync_with_foundry():
    src = ROOT / "foundry" / "prompts"
    dst = ROOT / "backend" / "app" / "agents" / "prompts"
    for name in AGENT_NAMES:
        assert (dst / f"{name}.md").read_text(encoding="utf-8") == (src / f"{name}.md").read_text(encoding="utf-8"), \
            f"{name}: run python foundry/scripts/create_or_update_agents.py --sync-prompts"


def test_agent_definitions_match_backend():
    for name in AGENT_NAMES:
        d = yaml.safe_load((ROOT / "foundry" / "agents" / f"{name}.yaml").read_text(encoding="utf-8"))
        assert d["name"] == f"pms-{name.replace('_', '-')}" and d["version"] == AGENT_VERSIONS[name]
    assert "rationale_sections" in (ROOT / "foundry" / "prompts" / "medical_assessment.md").read_text(encoding="utf-8")
