# SPDX-License-Identifier: Apache-2.0
"""Spec 050 Phase 3, task 3.7 (D-21): the timeout budget of the plane
router.  The gateway's HTTP timeout must exceed what Core can spend:

    gateway_timeout > core_timeout x (1 + retries) + 2

for the v2 semantic router (unchanged) and for v3, on the values in
``.env.example`` and on the code defaults of the gateway and Core.  The
same check keeps the KB tool's per-call timeout below the loop's per-tool
bound.  A deployment that edits one side of a pair without the other
fails here, not in production."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
ENV_EXAMPLE = ROOT / ".env.example"
GATEWAY_CONFIG = ROOT.parent / "retriva-gateway" / "src" / "retriva_gateway" / "config.py"
CORE_CONFIG = ROOT.parent / "retriva-core" / "src" / "retriva" / "config.py"
MARGIN = 2

#: (gateway timeout, Core timeout, Core retries), per router version.
V2 = ("AGENT_SEMANTIC_ROUTER_HTTP_TIMEOUT_SECONDS",
      "INTENT_CLASSIFIER_TIMEOUT_SECONDS", "INTENT_CLASSIFIER_MAX_RETRIES")
V3 = ("AGENT_PLANE_ROUTER_HTTP_TIMEOUT_SECONDS",
      "INTENT_CLASSIFIER_PLANE_V3_TIMEOUT_SECONDS",
      "INTENT_CLASSIFIER_PLANE_V3_MAX_RETRIES")


def env_example() -> dict:
    """``NAME=value`` lines of .env.example, commented ones included (the
    commented value is the documented default)."""
    values = {}
    for line in ENV_EXAMPLE.read_text(encoding="utf-8").splitlines():
        match = re.match(
            r"^#?\s*([A-Z][A-Z0-9_]+)=([0-9]+(?:\.[0-9]+)?)\s*$", line)
        if match and match.group(2):
            values.setdefault(match.group(1), float(match.group(2)))
    return values


def code_default(path: Path, field: str) -> float:
    text = path.read_text(encoding="utf-8")
    match = re.search(rf"^\s*{field}\s*:\s*(?:float|int)\s*=\s*([0-9.]+)",
                      text, flags=re.MULTILINE)
    assert match, f"{field} not found in {path.name}"
    return float(match.group(1))


def holds(gateway: float, core: float, retries: float) -> bool:
    return gateway > core * (1 + retries) + MARGIN


@pytest.mark.parametrize("version, names", [("v2", V2), ("v3", V3)])
def test_the_budget_holds_on_env_example(version, names):
    env = env_example()
    gateway, core, retries = (env[n] for n in names)
    assert holds(gateway, core, retries), (
        f"{version}: {gateway} must exceed {core} x (1 + {retries}) + "
        f"{MARGIN} in .env.example")


@pytest.mark.skipif(not (GATEWAY_CONFIG.exists() and CORE_CONFIG.exists()),
                    reason="the gateway and Core repositories are not "
                           "alongside this one")
@pytest.mark.parametrize("version, names", [("v2", V2), ("v3", V3)])
def test_the_budget_holds_on_the_code_defaults(version, names):
    gateway = code_default(GATEWAY_CONFIG, names[0])
    core = code_default(CORE_CONFIG, names[1].lower())
    retries = code_default(CORE_CONFIG, names[2].lower())
    assert holds(gateway, core, retries), (
        f"{version}: code defaults {gateway} <= {core} x (1 + {retries}) "
        f"+ {MARGIN}")


@pytest.mark.skipif(not GATEWAY_CONFIG.exists(),
                    reason="the gateway repository is not alongside this one")
def test_the_kb_tool_timeout_is_below_the_loop_bound():
    kb = code_default(GATEWAY_CONFIG, "AGENT_KB_TOOL_TIMEOUT_SECONDS")
    loop = code_default(GATEWAY_CONFIG, "AGENT_TOOL_TIMEOUT_SECONDS")
    assert 0 < kb < loop
    env = env_example()
    assert 0 < env["AGENT_KB_TOOL_TIMEOUT_SECONDS"] < loop


def test_env_example_lists_every_plane_setting_with_its_default():
    text = ENV_EXAMPLE.read_text(encoding="utf-8")
    expected = {
        "AGENT_PLANE_ROUTER_MODE": "off",
        "AGENT_KB_TOOL_ENABLED": "false",
        "AGENT_PLANE_HINT_ENABLED": "false",
        "AGENT_PLANE_ROUTER_MIN_CONFIDENCE": "0.60",
        "AGENT_PLANE_ROUTER_HTTP_TIMEOUT_SECONDS": "12",
        "AGENT_KB_TOOL_TIMEOUT_SECONDS": "10",
        "AGENT_SYSTEM_KB_ID": "",
        "INTENT_CLASSIFIER_PLANE_V3_ENABLED": "false",
        "INTENT_CLASSIFIER_PLANE_V3_TIMEOUT_SECONDS": "8",
        "INTENT_CLASSIFIER_PLANE_V3_MAX_RETRIES": "0",
        "INTENT_CLASSIFIER_PLANE_V3_MAX_CONCURRENT_REQUESTS": "4",
        "INTENT_CLASSIFIER_PLANE_V3_RATE_LIMIT_PER_MINUTE": "60",
        "INTENT_CLASSIFIER_PLANE_V3_MAX_REQUEST_BYTES": "65536",
    }
    for name, default in expected.items():
        assert re.search(rf"^#{name}={re.escape(default)}\s*$", text,
                         flags=re.MULTILINE), f"{name}={default} missing"


def test_the_plane_settings_ship_disabled():
    """Nothing in the example turns a plane flag on: every line is a
    comment, so a copy of the example behaves as today."""
    for line in ENV_EXAMPLE.read_text(encoding="utf-8").splitlines():
        if re.match(r"^(AGENT_PLANE_|AGENT_KB_TOOL|AGENT_SYSTEM_KB|"
                    r"INTENT_CLASSIFIER_PLANE_V3)", line):
            pytest.fail(f"active plane setting in .env.example: {line}")


def test_the_check_catches_a_broken_pair():
    assert holds(12, 8, 0)
    assert not holds(10, 8, 0)           # 10 is not above 8 + 2
    assert not holds(12, 8, 1)           # a retry doubles Core's spend
