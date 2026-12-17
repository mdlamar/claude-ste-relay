# ste-relay: Simplified Technical English that passes down the subagent chain

Other STE kits for coding agents stop at the first agent. You turn on STE, and the main agent writes plain, checked English. Then it starts a subagent, and the subagent gets a loose task in the old style. The report that comes back has the same slop.

**ste-relay carries the rule down the chain.** It is a Claude Code plugin. When STE is on, a hook reads the task that the parent agent writes for each subagent:

1. If the task breaks the STE rules, the hook refuses the call one time. It gives the parent the list of problems. The parent rewrites the task in STE and calls the tool again.
2. The hook then adds an `[STE-PROTOCOL]` block to the task. The block tells the subagent to write its report in STE. It also tells the subagent to copy the block into the task of any subagent that it starts.
3. When a subagent starts its own subagent, the hook sees the block and checks that task too. The rule reaches every level.

The refusal happens one time only, so the hook cannot loop. A second try goes through with a note about the problems that are left.

## What is in the plugin

| Path | What it does |
|---|---|
| `skills/ste-writing/SKILL.md` | The writing skill. It has the STE rules, two modes (strict and STE-flavored) and a lint step. It also has the rules for subagent tasks. |
| `hooks/ste_relay.py` | The relay. One Python script for three hook events. |
| `hooks/hooks.json` | Connects the script to `UserPromptSubmit`, and to `PreToolUse` on the `Skill` and `Agent` tools. |
| `scripts/ste-lint.py` | The linter. It counts rule violations per 100 words. A lower score is cleaner. |
| `tests/` | Tests for the hook, and a sloppy and a clean sample text for the linter. |

## Install

You need Claude Code and Python 3.

In Claude Code, type:

```
/plugin marketplace add mdlamar/claude-ste-relay
/plugin install ste-relay@ste-relay
```

Or, from a shell:

```sh
claude plugin marketplace add mdlamar/claude-ste-relay
claude plugin install ste-relay@ste-relay
```

Restart Claude Code after the install.

## Use

STE is off until you turn it on. Each of these turns it on for the session:

- Claude loads the `ste-writing` skill. Ask for it by name, or ask Claude to "make this not sound like AI".
- Your message contains `#ste`, "no slop", "plain english" or "simplified technical english".

Write `#nost` to turn it off.

Test it with this message: "no slop. Use a subagent to list the functions in one file of this repo."

The first subagent call can come back with a list of STE problems. Claude then rewrites the task, and the second call goes through with the `[STE-PROTOCOL]` block.

To lint a draft yourself:

```sh
python3 scripts/ste-lint.py your-draft.md
```

## What the hook checks

The hook checks the task text, not code. It ignores text in backticks and code blocks.

- Sentence length: at most 20 words in an instruction, 25 in a description.
- Passive voice, where the text can name who does the action.
- Semicolons and contractions.
- Words that the skill replaces, for example "utilize", "leverage", "ensure" and "prior to".
- Marketing adjectives, for example "seamless", "robust" and "powerful".

This is the mechanical part of STE. It is not a certified STE checker. A person must still choose the right technical noun and make sure that each sentence is true.

## Other STE skills

There are good STE writing skills already, and this plugin does not replace them. They make one agent write well:

- [woosal1337's "The cure for AI slop" kit](https://github.com/woosal1337/blog/tree/main/videos/ep01-the-cure-for-ai-slop), the origin of this work. Its hooks check the reply, commit messages and Markdown files.
- [ASD-STE100 anti-slop kit for OpenCode](https://github.com/mdlamar/ASD-STE100), the OpenCode version of the same skill.
- [AminBlg/SimpleEnglish](https://github.com/AminBlg/SimpleEnglish)
- [danyuchn/asd-ste100-skill](https://github.com/danyuchn/asd-ste100-skill)
- PostHog's `writing-simplified-technical-english` skill.

As far as we found, none of them checks the task that a parent agent gives to a subagent. None of them passes the rule to the next level. That is the gap that ste-relay fills. You can use it next to any of these skills.

## Tested

The hook has unit tests: `python3 tests/test_relay.py`. We also ran it end to end in Claude Code 2.1.351. We gave Claude a sloppy subagent task on purpose:

> It is important to note that you should leverage grep to find the functions; the file was written by me and it is not complicated.

The hook refused it. Claude sent the task again as:

> Use grep to find the functions in sample.py. I wrote the file. The file is not complicated.

That call went through with the `[STE-PROTOCOL]` block. The subagent then loaded the `ste-writing` skill and wrote its report in STE.

## Limits

- The hook needs Claude Code to send `Agent` tool calls through `PreToolUse`, which it does today. The matcher also accepts the older `Task` name.
- When the hook lets a subagent call through, it returns an "allow" decision with the changed task. Claude Code does not ask for your permission on that call.
- The hook keeps one small state file for each session in `~/.claude/ste-relay/`. You can delete that folder at any time.
- The hook checks the subagent's task, not its report. The `[STE-PROTOCOL]` block asks for an STE report, but the hook does not lint it.
- To see each hook event, set `STE_RELAY_LOG` to a file path before you start Claude Code.

## The ASD-STE100 standard

ASD-STE100 is a standard of ASD (the AeroSpace, Security and Defence Industries Association of Europe). ASD holds the copyright. This plugin does not include the standard or its dictionary. It uses only the general writing rules that the skill states in its own words. You can request the standard free of charge at [asd-ste100.org](https://asd-ste100.org).

## Credits and license

The skill and the linter come from the [kit by woosal1337](https://github.com/woosal1337/blog/tree/main/videos/ep01-the-cure-for-ai-slop) (MIT, Ege Çelebi). They came here through the [ASD-STE100 kit for OpenCode](https://github.com/mdlamar/ASD-STE100). The relay is new in this repo.

MIT license. See [LICENSE](LICENSE).
