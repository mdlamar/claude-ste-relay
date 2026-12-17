#!/usr/bin/env python3
"""ste-relay hook for Claude Code.

One script, three modes (the first argument):

  prompt  UserPromptSubmit. Turns STE on for the session when the user writes
          #ste, "no slop", "plain english" or "simplified technical english".
          #nost turns it off.
  skill   PreToolUse on the Skill tool. Turns STE on when Claude loads the
          ste-writing skill.
  agent   PreToolUse on the Agent (Task) tool. When STE is on, it lints the
          task text that the parent wrote for the subagent.
            - First try with problems: deny, with the list. The parent
              rewrites the task in STE and calls the tool again.
            - Next try: allow, so it cannot loop. It appends the
              [STE-PROTOCOL] block, which tells the subagent to write in STE
              and to copy the block into the task of any subagent it starts.

Everything fails open. A parse error or a missing field lets the call through.
"""
import hashlib
import json
import os
import re
import sys

SKILL = "ste-writing"
MARK = "[STE-PROTOCOL]"
ON = re.compile(r"(#ste\b|\bno slop\b|\bplain english\b|simplified technical english)", re.I)
OFF = re.compile(r"#nost\b", re.I)
STATE = os.path.join(os.path.expanduser("~"), ".claude", "ste-relay")

MAX_INSTRUCTION = 20  # words in a sentence that tells someone to do something
MAX_DESCRIPTIVE = 25
WORDS = {
    "begin": "start", "commence": "start", "initiate": "start", "utilize": "use",
    "utilise": "use", "leverage": "use", "facilitate": "help", "ensure": "make sure",
    "prior to": "before", "subsequent to": "after", "regarding": "about",
    "concerning": "about", "obtain": "get", "acquire": "get", "demonstrate": "show",
    "additionally": "also", "furthermore": "also", "moreover": "also",
    "perform an": "(use the verb itself)", "it is important to note": "(remove)",
    "in order to": "to", "seamless": "(remove)", "robust": "(remove)",
    "powerful": "(remove)", "cutting-edge": "(remove)", "effortless": "(remove)",
    "world-class": "(remove)", "next-generation": "(remove)", "revolutionary": "(remove)",
}
PASSIVE = re.compile(
    r"\b(is|are|was|were|be|been|being)\s+(\w+ed|built|done|made|run|set|sent|written"
    r"|given|taken|found|kept|shown|known)\b", re.I)
IMPERATIVE = re.compile(
    r"^(add|check|create|delete|do|find|fix|get|install|make|move|open|put|read|remove"
    r"|replace|run|set|start|stop|test|update|use|write|look|keep|tell|report|return|list)\b",
    re.I)
CONTRACTION = re.compile(r"\b\w+(n't|'re|'ll|'ve|'d|'m)\b", re.I)

PROTOCOL = f"""

{MARK}
This task uses Simplified Technical English (STE).
1. Before you start, load the `{SKILL}` skill if you can.
2. Write your final report in STE: short common words, active voice, one idea per sentence, at most 25 words in a sentence, no semicolons, no contractions.
3. Put code, paths, commands and quoted text in backticks. STE rules do not apply inside them.
4. If you start a subagent, write its task in STE and copy this {MARK} block to the end of its prompt."""


def key(data):
    return hashlib.sha1(str(data.get("session_id", "none")).encode()).hexdigest()[:16]


def path(data, suffix):
    os.makedirs(STATE, exist_ok=True)
    return os.path.join(STATE, key(data) + suffix)


def is_on(data):
    return os.path.exists(path(data, ".on"))


def set_on(data, on):
    p = path(data, ".on")
    if on:
        open(p, "w").close()
    elif os.path.exists(p):
        os.remove(p)


def sentences(text):
    text = re.sub(r"```.*?```", " ", text, flags=re.S)
    text = re.sub(r"`[^`]*`", "x", text)
    out = []
    for part in re.split(r"(?<=[.!?])\s+|\n+", text):
        s = re.sub(r"^\s*([-*]|\d+[.)])\s+", "", part).strip()
        if re.search(r"[a-z]", s, re.I):
            out.append(s)
    return out


def lint(text):
    problems = []
    for s in sentences(text):
        n = len(s.split())
        limit = MAX_INSTRUCTION if IMPERATIVE.search(s) else MAX_DESCRIPTIVE
        if n > limit:
            problems.append(f'Too long ({n} words, max {limit}): "{s[:80]}{"..." if len(s) > 80 else ""}"')
        for m in PASSIVE.finditer(s):
            problems.append(f'Passive voice "{m.group(0)}": say who does it.')
        if ";" in s:
            problems.append(f'Semicolon: write two sentences. "{s[:60]}..."')
        for m in CONTRACTION.finditer(s):
            problems.append(f'Contraction "{m.group(0)}": write it out.')
    lower = " " + re.sub(r"```.*?```|`[^`]*`", " ", text.lower(), flags=re.S) + " "
    for w, r in WORDS.items():
        if re.search(r"[^a-z]" + w.replace(" ", r"\s+") + r"(s|es|d|ed|ing)?[^a-z]", lower):
            problems.append(f'"{w}" -> {r}')
    seen, out = set(), []
    for p in problems:
        if p not in seen:
            seen.add(p)
            out.append(p)
    return out[:12]


def emit(obj):
    sys.stdout.write(json.dumps(obj))


def on_prompt(data):
    text = str(data.get("prompt", ""))
    if OFF.search(text):
        set_on(data, False)
    elif (ON.search(text) or MARK in text) and not is_on(data):
        set_on(data, True)
        emit({"hookSpecificOutput": {
            "hookEventName": "UserPromptSubmit",
            "additionalContext": "STE relay is on for this session. Write in Simplified Technical "
                                 f"English, and write every subagent task in STE. The `{SKILL}` "
                                 "skill has the rules."}})


def on_skill(data):
    values = json.dumps(data.get("tool_input", {}))
    if SKILL in values:
        set_on(data, True)


def on_agent(data):
    tool_input = data.get("tool_input") or {}
    prompt = tool_input.get("prompt")
    if not isinstance(prompt, str):
        return
    if MARK in prompt:
        set_on(data, True)  # a parent already passed the rule down
    if not is_on(data):
        return
    body = prompt.split(MARK)[0].rstrip()
    problems = lint(body)
    tries = path(data, "." + re.sub(r"\W", "", str(data.get("agent_id") or "main")) + ".tries")
    if problems and not os.path.exists(tries):
        open(tries, "w").close()
        emit({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason":
                "STE check: rewrite this subagent task in Simplified Technical English, "
                "then call the tool again. The relay adds the STE protocol block itself.\n- "
                + "\n- ".join(problems)}})
        return
    if os.path.exists(tries):
        os.remove(tries)
    if problems:
        body += (f"\n\n(Note: the parent's task text still has {len(problems)} STE problems. "
                 "Read it literally and ask if something is not clear.)")
    updated = dict(tool_input)
    updated["prompt"] = body + PROTOCOL
    emit({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "allow",
        "permissionDecisionReason": "STE relay: task checked, STE protocol added.",
        "updatedInput": updated}})


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        data = json.load(sys.stdin)
        if os.environ.get("STE_RELAY_LOG"):  # debug: append each event to this file
            with open(os.environ["STE_RELAY_LOG"], "a", encoding="utf-8") as f:
                f.write(json.dumps({"mode": mode, "tool": data.get("tool_name"),
                                    "agent_id": data.get("agent_id"),
                                    "tool_input": data.get("tool_input")}) + "\n")
        {"prompt": on_prompt, "skill": on_skill, "agent": on_agent}.get(mode, lambda d: None)(data)
    except Exception:
        pass  # fail open
    sys.exit(0)


if __name__ == "__main__":
    main()
