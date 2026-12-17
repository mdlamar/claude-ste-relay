#!/usr/bin/env python3
"""Tests for hooks/ste_relay.py. Run: python3 tests/test_relay.py

Each test feeds the hook the JSON that Claude Code sends and checks the reply.
State goes to a temporary home folder, so your real ~/.claude is not touched.
"""
import json
import os
import subprocess
import sys
import tempfile

HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hooks", "ste_relay.py")
HOME = tempfile.mkdtemp()
ENV = dict(os.environ, HOME=HOME, USERPROFILE=HOME)

SLOPPY = ("It is important to note that you should leverage the existing parser; "
          "the config file was loaded by the old loader and it's not clear why.")
CLEAN = "Read `src/parser.py`. List each function that the file exports. Report the names only."


def run(mode, data):
    p = subprocess.run([sys.executable, HOOK, mode], input=json.dumps(data),
                       capture_output=True, text=True, env=ENV)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout) if p.stdout.strip() else None


def agent(session, prompt, agent_id=None):
    data = {"session_id": session, "hook_event_name": "PreToolUse", "tool_name": "Agent",
            "tool_input": {"description": "test", "prompt": prompt, "subagent_type": "general-purpose"}}
    if agent_id:
        data["agent_id"] = agent_id
    return run("agent", data)


def test_off_by_default():
    assert agent("s-off", SLOPPY) is None


def test_prompt_keyword_turns_on_and_bounces_once():
    out = run("prompt", {"session_id": "s1", "prompt": "no slop please, use a subagent"})
    assert "STE relay is on" in out["hookSpecificOutput"]["additionalContext"]
    first = agent("s1", SLOPPY)["hookSpecificOutput"]
    assert first["permissionDecision"] == "deny"
    assert "Semicolon" in first["permissionDecisionReason"]
    assert "leverage" in first["permissionDecisionReason"]
    second = agent("s1", SLOPPY)["hookSpecificOutput"]
    assert second["permissionDecision"] == "allow"
    assert "[STE-PROTOCOL]" in second["updatedInput"]["prompt"]
    assert "still has" in second["updatedInput"]["prompt"]
    assert second["updatedInput"]["subagent_type"] == "general-purpose"  # other fields kept


def test_clean_task_passes_with_block():
    run("prompt", {"session_id": "s2", "prompt": "#ste"})
    out = agent("s2", CLEAN)["hookSpecificOutput"]
    assert out["permissionDecision"] == "allow"
    prompt = out["updatedInput"]["prompt"]
    assert prompt.startswith(CLEAN) and prompt.count("[STE-PROTOCOL]") == 2  # header + rule 4


def test_skill_load_turns_on():
    run("skill", {"session_id": "s3", "tool_name": "Skill", "tool_input": {"skill": "ste-writing"}})
    assert agent("s3", SLOPPY)["hookSpecificOutput"]["permissionDecision"] == "deny"


def test_block_passes_down_the_chain():
    # A subagent in a session where nothing turned STE on still gets checked
    # once its parent's block arrives in the prompt it forwards.
    forwarded = CLEAN + "\n\n[STE-PROTOCOL]\nold block"
    out = agent("s4", forwarded, agent_id="sub-1")["hookSpecificOutput"]
    assert out["permissionDecision"] == "allow"
    assert "old block" not in out["updatedInput"]["prompt"]  # block replaced, not stacked
    assert agent("s4", SLOPPY, agent_id="sub-1")["hookSpecificOutput"]["permissionDecision"] == "deny"


def test_subagent_retry_counter_is_separate():
    run("prompt", {"session_id": "s5", "prompt": "#ste"})
    assert agent("s5", SLOPPY)["hookSpecificOutput"]["permissionDecision"] == "deny"
    assert agent("s5", SLOPPY, agent_id="sub-a")["hookSpecificOutput"]["permissionDecision"] == "deny"


def test_nost_turns_off():
    run("prompt", {"session_id": "s6", "prompt": "#ste"})
    run("prompt", {"session_id": "s6", "prompt": "#nost"})
    assert agent("s6", SLOPPY) is None


def test_bad_input_fails_open():
    p = subprocess.run([sys.executable, HOOK, "agent"], input="not json",
                       capture_output=True, text=True, env=ENV)
    assert p.returncode == 0 and p.stdout == ""


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print("ok  ", t.__name__)
    print(f"{len(tests)} passed")
