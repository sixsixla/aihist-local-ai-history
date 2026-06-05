# Usage

AIHist is organized around target directories, sessions, marked files, and
checkpoints.

## Concepts

- Target: the directory whose edits are being tracked.
- Session: one AI task or coherent edit round.
- Mark: a file baseline captured before mutation.
- Checkpoint: a saved state of marked files at a point in the session.

AIHist only stores files that were marked. This avoids scanning or storing a
large Unity/P4 workspace.

## Target Switch

AI agents should check this before non-trivial edits:

```bat
aihist auto status --path <target-root>
```

Enable:

```bat
aihist auto on --path <target-root>
```

Disable:

```bat
aihist auto off --path <target-root>
```

## Session Lifecycle

```bat
aihist begin "<task label>" --path <target-root> --agent codex
aihist mark <file-or-directory> --path <target-root>
aihist save "<stage summary>" --path <target-root>
aihist end "<final summary>" --path <target-root>
```

For planned new files:

```bat
aihist mark --new <new-file> --path <target-root>
```

For intentionally ignored files:

```bat
aihist mark --include-ignored <file> --path <target-root>
```

## Inspecting History

```bat
aihist list --path <target-root>
aihist status --path <target-root>
aihist diff <checkpoint-id> --path <target-root>
aihist diff <from-checkpoint-id> <to-checkpoint-id> --path <target-root>
aihist export-patch <checkpoint-id> --path <target-root> --output change.patch
```

## Restoring

Always preview first:

```bat
aihist restore <checkpoint-id> --path <target-root>
aihist rollback --path <target-root>
```

Apply:

```bat
aihist restore <checkpoint-id> --apply --path <target-root>
aihist rollback --apply --path <target-root>
```

Selected files can be appended to `restore` or `rollback`.

## Conflict Policy

AIHist records the baseline hash when a file is marked. If the current file no
longer matches the baseline during restore or rollback, AIHist reports a
conflict.

Do not pass `--force` unless the user explicitly approves overwriting current
changes.

## P4 Policy

AIHist never calls P4. It does not open, edit, submit, shelve, or revert files.
Use P4 manually when needed.
