"""Decision 24.11.2026: close the public paths /gateway*, /sim* and /api/integration* at the WAF after the submission.

The custom rule must also catch the variants the Application Gateway normalises before routing (//sim, /./sim,
/%2e/sim, /api//integration), must leave the SPA and /api reachable and must be off by default.
"""
from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[2]
INFRA = ROOT / "infra"
APPGW = (INFRA / "modules" / "appgw.bicep").read_text(encoding="utf-8")


def _rule_regex() -> re.Pattern[str]:
    rule = re.search(r"var blockIntegrationRule = \[(.*?)\n\]", APPGW, re.S).group(1)
    assert "operator: 'Regex'" in rule and "transforms: [\n          'UrlDecode'\n          'Lowercase'" in rule
    value = re.search(r"matchValues: \[\s*'(.*?)'\s*\]", rule, re.S).group(1)
    return re.compile(value.replace("\\\\", "\\"))


def _blocked(uri: str) -> bool:
    return bool(_rule_regex().search(unquote(uri).lower()))


def test_blocks_integration_paths_and_normalised_variants():
    for uri in ["/gateway/health", "/gateway/submissions/1", "/sim/admin/status", "/sim", "/api/integration/eudamed/ack",
                "/GATEWAY/health", "/%73im/admin/status", "/sim%2Fadmin/status", "//sim/admin/status",
                "/./sim/admin/status", "/%2e/sim/admin/status", "/api//integration/eudamed/ack",
                "/api/./integration/eudamed/ack", "/api/%69ntegration/eudamed/poll", "/sim/admin/status?x=1"]:
        assert _blocked(uri), uri


def test_keeps_frontend_and_api_reachable():
    for uri in ["/", "/index.html", "/eudamed-sim", "/assets/gateway-3f2a.js", "/api/health", "/api/cases",
                "/api/submissions/42", "/api/cases?next=/sim/admin", "/api/reports?q=/gateway/x"]:
        assert not _blocked(uri), uri


def test_off_by_default_and_wired():
    assert re.search(r"(?m)^param blockPublicIntegrationPaths bool = false", APPGW)
    assert "blockPublicIntegrationPaths ? blockIntegrationRule : []" in APPGW
    assert "customRules: wafCustomRules" in APPGW
    priorities = re.findall(r"priority: (\d+)", APPGW.split("var wafFreeTextArgs")[0])
    assert len(priorities) == len(set(priorities))
    main = (INFRA / "main.bicep").read_text(encoding="utf-8")
    assert re.search(r"(?m)^param blockPublicIntegrationPaths bool = false", main)
    assert "blockPublicIntegrationPaths: blockPublicIntegrationPaths" in main
    params = (INFRA / "main.parameters.json").read_text(encoding="utf-8")
    assert '"blockPublicIntegrationPaths": { "value": "${BLOCK_PUBLIC_INTEGRATION_PATHS=false}" }' in params
