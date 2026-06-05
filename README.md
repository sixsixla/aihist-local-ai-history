# AIHist

AIHist (`aihist`) is a local-only checkpoint tool for AI-assisted file edits.

It is designed for large P4 or non-Git workspaces where an AI agent may make
many small edits, but you do not want to submit every change to P4 or initialize
a full project Git repository.

Recommended GitHub repository name:

```text
aihist-local-ai-history
```

## What It Does

- Stores AI edit history under `%USERPROFILE%\.aihist`.
- Does not create `.git` inside the target project.
- Does not create or require a remote repository.
- Never calls P4 commands.
- Records only files explicitly marked by the agent.
- Detects restore conflicts when files changed since the recorded baseline.
- Provides a manual `auto on/off/status` switch per target directory.

## Install For Local Development

From this repository:

```bat
py -m pip install -e .
```

Then run:

```bat
aihist --version
```

Without installing, use the repository wrapper:

```bat
scripts\aihist.cmd --version
```

## Basic Workflow

Check whether a target is enabled:

```bat
aihist auto status --path D:\P4Workspace\client\mainline\game_client\Project_J
```

Enable checkpointing for a target:

```bat
aihist auto on --path D:\P4Workspace\client\mainline\game_client\Project_J
```

Start an AI edit round:

```bat
aihist begin "change billboard logic" --path D:\P4Workspace\client\mainline\game_client\Project_J --agent codex
```

Mark existing files before editing:

```bat
aihist mark Assets\Script\Game\Client\SomeFile.cs --path D:\P4Workspace\client\mainline\game_client\Project_J
```

Mark planned new files before creating them:

```bat
aihist mark --new Assets\Script\Game\Client\NewFile.cs --path D:\P4Workspace\client\mainline\game_client\Project_J
```

Save a meaningful stage:

```bat
aihist save "finish core logic" --path D:\P4Workspace\client\mainline\game_client\Project_J
```

End the session:

```bat
aihist end "finish and verify" --path D:\P4Workspace\client\mainline\game_client\Project_J
```

## Inspect History

```bat
aihist list --path <target-root>
aihist status --path <target-root>
aihist diff <checkpoint-id> --path <target-root>
aihist diff <from-checkpoint-id> <to-checkpoint-id> --path <target-root>
```

## Restore Safely

Preview first:

```bat
aihist restore <checkpoint-id> --path <target-root>
aihist rollback --path <target-root>
```

Apply only after reviewing:

```bat
aihist restore <checkpoint-id> --apply --path <target-root>
aihist rollback --apply --path <target-root>
```

If AIHist reports a conflict, do not use `--force` unless you intentionally want
to overwrite current file changes.

## Agent Integrations

- Codex skill: `integrations/codex/skills/ai-local-history`
- Cursor rule: `integrations/cursor/rules/ai-local-history.mdc`

Copy these into the matching global or project-specific agent configuration
locations. See `docs/agent-integration.md`.

## License

MIT. See `LICENSE`.
