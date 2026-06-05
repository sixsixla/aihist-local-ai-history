---
name: ai-local-history
description: Use the local aihist checkpoint tool around non-trivial AI file edits, mutating formatters/codegen, deletes, or AI-assisted changes in P4/non-Git workspaces. Check aihist auto mode first, create checkpoints only when auto is on or the user explicitly asks for local AI history, and use begin/mark/save/end plus safe diff/restore commands.
---

# AI Local History

Use `aihist` as a local-only checkpoint layer for AI edits. It stores history under `%USERPROFILE%\.aihist`, does not create a project `.git`, does not use remotes, and never calls P4.

`aihist` is not a background watcher. The agent must explicitly run commands.

## Executables

Use the wrapper that matches the shell:

```bat
REM CMD
C:\Users\Administrator\.aihist\bin\aihist.cmd <command>
```

```powershell
# PowerShell
& C:\Users\Administrator\.aihist\bin\aihist.ps1 <command>
```

```powershell
# Fallback
py C:\Users\Administrator\.aihist\bin\aihist.py <command>
```

Do not run `.ps1` directly from CMD; use `aihist.cmd` there.

## Activation Rule

Before non-trivial edits, check the target switch:

```bat
C:\Users\Administrator\.aihist\bin\aihist.cmd auto status --path <target-root>
```

Only use the checkpoint workflow when:

- `auto status` prints `auto: on`, or
- the user explicitly asks to use `aihist`, AI local history, checkpoints, or recoverable AI edits for this turn.

Do not checkpoint for read-only investigation, planning-only turns, or targets where auto is off and the user did not ask for history.

Manual switch:

```bat
C:\Users\Administrator\.aihist\bin\aihist.cmd auto on --path <target-root>
C:\Users\Administrator\.aihist\bin\aihist.cmd auto off --path <target-root>
C:\Users\Administrator\.aihist\bin\aihist.cmd auto status --path <target-root>
```

Temporary process override: `AIHIST_AUTO=1` or `AIHIST_AUTO=0`.

## Core Workflow

Use one session per user task or coherent AI edit round.

Start:

```bat
C:\Users\Administrator\.aihist\bin\aihist.cmd begin "<task label>" --path <target-root> --agent codex
```

Before editing or deleting existing files, mark their baseline:

```bat
C:\Users\Administrator\.aihist\bin\aihist.cmd mark <file-or-directory> --path <target-root>
```

Before creating a planned new file:

```bat
C:\Users\Administrator\.aihist\bin\aihist.cmd mark --new <new-file> --path <target-root>
```

If the file is intentionally ignored by `.p4ignore`, `.gitignore`, or built-in ignores:

```bat
C:\Users\Administrator\.aihist\bin\aihist.cmd mark --include-ignored <file> --path <target-root>
```

Before running a formatter, codegen, or bulk command, mark the intended files or directory first.

Save meaningful stages:

```bat
C:\Users\Administrator\.aihist\bin\aihist.cmd save "<stage summary>" --path <target-root>
```

End after verification:

```bat
C:\Users\Administrator\.aihist\bin\aihist.cmd end "<final summary>" --path <target-root>
```

If no files changed after rollback/cleanup, `end` may create a final checkpoint with `files=0`; earlier checkpoints remain valid.

## Inspection Commands

Show captured files in the active session:

```bat
C:\Users\Administrator\.aihist\bin\aihist.cmd status --path <target-root>
```

List sessions and checkpoints:

```bat
C:\Users\Administrator\.aihist\bin\aihist.cmd list --path <target-root>
```

Show one checkpoint relative to the session baseline:

```bat
C:\Users\Administrator\.aihist\bin\aihist.cmd diff <checkpoint-id> --path <target-root>
```

Show the diff between two checkpoints:

```bat
C:\Users\Administrator\.aihist\bin\aihist.cmd diff <from-checkpoint-id> <to-checkpoint-id> --path <target-root>
```

Export a patch:

```bat
C:\Users\Administrator\.aihist\bin\aihist.cmd export-patch <checkpoint-id> --path <target-root> --output <file.patch>
```

## Restore And Rollback

Preview restoring a checkpoint without modifying files:

```bat
C:\Users\Administrator\.aihist\bin\aihist.cmd restore <checkpoint-id> --path <target-root>
```

Apply a checkpoint:

```bat
C:\Users\Administrator\.aihist\bin\aihist.cmd restore <checkpoint-id> --apply --path <target-root>
```

Preview rollback of the active session to its baseline:

```bat
C:\Users\Administrator\.aihist\bin\aihist.cmd rollback --path <target-root>
```

Apply rollback:

```bat
C:\Users\Administrator\.aihist\bin\aihist.cmd rollback --apply --path <target-root>
```

Restore or rollback selected files by appending file paths after the checkpoint/session arguments.

If `restore` or `rollback` reports `conflict`, do not use `--force` unless the user explicitly approves overwriting other changes.

## Safety Rules

- Always `mark` before mutation; this is what keeps history limited to AI-touched files.
- `mark` stores the baseline hash/content; later restore detects if another AI or user changed the same file.
- Do not use `--force` for conflicts without explicit user approval.
- Do not use `aihist` as a reason to run P4 commands. It never opens, edits, submits, shelves, or reverts P4 files.
- Do not run full-project bulk marks in very large Unity/P4 workspaces unless the user asks; prefer exact files or narrow directories.
- For linked/symlinked directories, use the actual target root if `aihist` says a path is outside the target.
- If an active session exists from a prior task, either continue it only if it is the same task, or ask/close it before starting a new unrelated edit round.

## Project_J Example

```bat
C:\Users\Administrator\.aihist\bin\aihist.cmd auto status --path D:\P4Workspace\client\mainline\game_client\Project_J
C:\Users\Administrator\.aihist\bin\aihist.cmd begin "change billboard logic" --path D:\P4Workspace\client\mainline\game_client\Project_J --agent codex
C:\Users\Administrator\.aihist\bin\aihist.cmd mark Assets\Script\Game\Client\SomeFile.cs --path D:\P4Workspace\client\mainline\game_client\Project_J
C:\Users\Administrator\.aihist\bin\aihist.cmd save "finish core logic" --path D:\P4Workspace\client\mainline\game_client\Project_J
C:\Users\Administrator\.aihist\bin\aihist.cmd end "finish and verify" --path D:\P4Workspace\client\mainline\game_client\Project_J
```
