"""Every tool Hermes registers at the pinned revision has an explicit risk level."""

from importlib import import_module


def test_no_registered_tool_missing_from_risk_table(hermes):
    from tools.registry import registry
    policy = import_module(hermes.__name__ + ".policy")
    names = {n for n in registry.get_all_tool_names() if not n.startswith("mcp__")}
    names.discard("browser_put_draft")  # registered by test_desktopd's grant test, listed anyway
    assert "screen_capture" in names, "reika-guard's own tool should be registered"
    missing = sorted(n for n in names if n not in policy.RISK)
    assert missing == [], f"add these to policy.RISK: {missing}"
    assert len(names) > 60  # sanity: we really enumerated the registry


def test_levels_are_valid(hermes):
    policy = import_module(hermes.__name__ + ".policy")
    assert set(policy.RISK.values()) <= {"low", "medium", "high"}
    assert policy.SHELL_TOOLS <= {k for k, v in policy.RISK.items() if v == "high"}


def test_spec_starting_points(hermes):
    p = import_module(hermes.__name__ + ".policy")
    for t in ("web_search", "web_extract", "browser_get_page", "browser_get_draft"):
        assert p.RISK[t] == "low", t
    assert p.RISK["browser_put_draft"] == "medium"
    for t in ("terminal", "screen_capture"):
        assert p.RISK[t] == "high", t
