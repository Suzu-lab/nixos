def test_plugin_loads_through_hermes_discovery(hermes):
    assert hasattr(hermes, "decide")


def test_hooks_registered(hermes):
    from hermes_cli.lifecycle import has_hook
    for h in ("pre_llm_call", "pre_tool_call", "post_tool_call", "transform_tool_result", "post_compaction"):
        assert has_hook(h), h
