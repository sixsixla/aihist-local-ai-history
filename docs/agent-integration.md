# Agent Integration

AIHist works best when agents are instructed to use it only when enabled.

## Codex

Copy this directory:

```text
integrations/codex/skills/ai-local-history
```

to the Codex skills directory, for example:

```text
C:\Users\Administrator\.codex\skills\ai-local-history
```

The skill instructs Codex to:

- check `aihist auto status` before non-trivial edits;
- run `begin` when auto is on or the user explicitly asks for history;
- run `mark` before file mutation;
- run `save` for meaningful stages;
- run `end` after verification;
- avoid `--force` on conflicts without explicit approval.

## Cursor

Copy this file:

```text
integrations/cursor/rules/ai-local-history.mdc
```

to a Cursor rules directory, for example:

```text
<project>\.cursor\rules\ai-local-history.mdc
```

Keep the rule `alwaysApply: true` so Cursor sees the switch check, but the rule
itself only checkpoints when `auto: on` or when the user explicitly asks.

## Recommended Agent Behavior

For implementation tasks:

1. Check `auto status`.
2. If off and the user did not ask for history, do nothing.
3. If on, `begin` a session before edits.
4. `mark` each existing file before editing or deleting it.
5. `mark --new` planned new files before creating them.
6. `save` after meaningful stages.
7. `end` after verification.

For read-only work:

- Do not create checkpoints.

For conflicts:

- Show the conflict.
- Do not force overwrite unless the user explicitly approves.
