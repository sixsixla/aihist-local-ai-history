#!/usr/bin/env python3
import argparse
import difflib
import fnmatch
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


VERSION = "0.2.0"
APP_DIR_NAME = ".aihist"
BUILTIN_IGNORE = [
    ".git/",
    ".aihist/",
    ".vs/",
    ".idea/",
    ".vscode/",
    "Library/",
    "Temp/",
    "UserSettings/",
    "Obj/",
    "obj/",
    "bin/",
    "Build/",
    "Builds/",
    "Logs/",
    "Packages/PackageCache/",
    "*.csproj",
    "*.unityproj",
    "*.sln",
    "*.suo",
    "*.tmp",
    "*.user",
    "*.userprefs",
    "*.pidb",
    "*.booproj",
    "*.svd",
    "*.pdb",
    "*.mdb",
    "*.opendb",
    "*.VC.db",
    "*.pyc",
    "sysinfo.txt",
    "crashlytics-build.properties",
]


class AihistError(Exception):
    pass


def configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


@dataclass
class Target:
    path: Path
    store: Path
    target_id: str


def utc_now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def short_id(prefix: str) -> str:
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    tail = hashlib.sha1(f"{stamp}:{os.urandom(8).hex()}".encode("utf-8")).hexdigest()[:6]
    return f"{prefix}_{stamp}_{tail}"


def home_dir() -> Path:
    override = os.environ.get("AIHIST_HOME")
    if override:
        return Path(override).expanduser().resolve()
    return (Path.home() / APP_DIR_NAME).resolve()


def registry_path() -> Path:
    return home_dir() / "registry.json"


@contextmanager
def file_lock(path: Path, timeout_seconds: float = 10.0):
    path.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + timeout_seconds
    fd = None
    while True:
        try:
            fd = os.open(str(path), os.O_CREAT | os.O_EXCL | os.O_RDWR)
            os.write(fd, str(os.getpid()).encode("ascii", errors="ignore"))
            break
        except FileExistsError:
            if time.monotonic() >= deadline:
                raise AihistError(f"Timed out waiting for lock: {path}")
            time.sleep(0.05)
    try:
        yield
    finally:
        if fd is not None:
            os.close(fd)
        try:
            path.unlink()
        except FileNotFoundError:
            pass


def load_json(path: Path, default):
    if not path.exists():
        return default
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.{os.urandom(4).hex()}.tmp")
    with tmp.open("w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, indent=2, ensure_ascii=False, sort_keys=True)
        f.write("\n")
    tmp.replace(path)


def norm_target_path(path: Path) -> Path:
    return path.expanduser().resolve()


def norm_key(path: Path) -> str:
    return os.path.normcase(str(path.resolve()))


def target_id_for(path: Path) -> str:
    return hashlib.sha1(norm_key(path).encode("utf-8")).hexdigest()[:16]


def read_registry():
    return load_json(registry_path(), {"version": 1, "targets": {}})


def write_registry(reg):
    write_json(registry_path(), reg)


def update_registry_entry(target: Target) -> None:
    with file_lock(home_dir() / "registry.lock"):
        reg = read_registry()
        reg["targets"][target.target_id] = {
            "path": str(target.path),
            "store": str(target.store),
            "updated_at": utc_now(),
        }
        write_registry(reg)


def run(cmd, cwd=None, check=True, capture=True):
    kwargs = {
        "cwd": str(cwd) if cwd else None,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
    }
    if capture:
        kwargs["stdout"] = subprocess.PIPE
        kwargs["stderr"] = subprocess.PIPE
    proc = subprocess.run(cmd, **kwargs)
    if check and proc.returncode != 0:
        stderr = proc.stderr.strip() if proc.stderr else ""
        raise AihistError(f"Command failed: {' '.join(cmd)}\n{stderr}")
    return proc


def ensure_git() -> None:
    try:
        run(["git", "--version"], check=True)
    except FileNotFoundError:
        raise AihistError("git was not found on PATH")


def git_commit_if_changed(store: Path, message: str) -> None:
    ensure_git()
    run(["git", "-C", str(store), "add", "-A"], check=True)
    diff = run(["git", "-C", str(store), "diff", "--cached", "--quiet"], check=False)
    if diff.returncode == 0:
        return
    run(["git", "-C", str(store), "commit", "-m", message], check=True)


def resolve_target(path_arg: str | None, create: bool = False) -> Target:
    target_path = norm_target_path(Path(path_arg or "."))
    if not target_path.exists() and not create:
        raise AihistError(f"Target path does not exist: {target_path}")
    tid = target_id_for(target_path)
    store = home_dir() / "stores" / tid
    return Target(path=target_path, store=store, target_id=tid)


def ensure_store(target: Target) -> None:
    home_dir().mkdir(parents=True, exist_ok=True)
    target.store.mkdir(parents=True, exist_ok=True)
    if not (target.store / ".git").exists():
        ensure_git()
        run(["git", "init"], cwd=target.store, check=True)
        run(["git", "-C", str(target.store), "config", "user.name", "aihist"], check=True)
        run(["git", "-C", str(target.store), "config", "user.email", "aihist@local"], check=True)
        run(["git", "-C", str(target.store), "config", "core.autocrlf", "false"], check=True)
        run(["git", "-C", str(target.store), "config", "core.safecrlf", "false"], check=True)
    target_file = target.store / "target.json"
    if not target_file.exists():
        write_json(target_file, {
            "target_id": target.target_id,
            "target_path": str(target.path),
            "created_at": utc_now(),
            "current_session": None,
            "version": 1,
        })
        git_commit_if_changed(target.store, "aihist: init target")
    update_registry_entry(target)


def target_meta(target: Target):
    ensure_store(target)
    return load_json(target.store / "target.json", {})


def write_target_meta(target: Target, meta):
    write_json(target.store / "target.json", meta)


def session_path(target: Target, session_id: str) -> Path:
    return target.store / "sessions" / session_id


def session_meta_path(target: Target, session_id: str) -> Path:
    return session_path(target, session_id) / "session.json"


def marks_path(target: Target, session_id: str) -> Path:
    return session_path(target, session_id) / "marks.json"


def load_session(target: Target, session_id: str):
    data = load_json(session_meta_path(target, session_id), None)
    if data is None:
        raise AihistError(f"Unknown session: {session_id}")
    return data


def write_session(target: Target, session_id: str, data):
    write_json(session_meta_path(target, session_id), data)


def load_marks(target: Target, session_id: str):
    return load_json(marks_path(target, session_id), {"files": {}})


def write_marks(target: Target, session_id: str, marks):
    write_json(marks_path(target, session_id), marks)


def active_session_id(target: Target, session_id: str | None = None) -> str:
    if session_id:
        load_session(target, session_id)
        return session_id
    meta = target_meta(target)
    current = meta.get("current_session")
    if not current:
        raise AihistError("No active session. Run 'aihist begin \"task\"' first.")
    load_session(target, current)
    return current


def assert_inside(target: Target, path: Path) -> Path:
    resolved = path.expanduser().resolve()
    try:
        resolved.relative_to(target.path)
    except ValueError:
        raise AihistError(f"Path is outside target: {resolved}")
    return resolved


def rel_to_target(target: Target, path: Path) -> str:
    resolved = assert_inside(target, path)
    return resolved.relative_to(target.path).as_posix()


@dataclass
class IgnoreRule:
    pattern: str
    negated: bool
    directory: bool
    anchored: bool
    has_slash: bool


class IgnoreMatcher:
    def __init__(self, target: Path):
        self.rules: list[IgnoreRule] = []
        for pattern in BUILTIN_IGNORE:
            self.add(pattern)
        for name in [".gitignore", ".p4ignore"]:
            path = target / name
            if path.exists():
                self.load_file(path)

    def load_file(self, path: Path):
        try:
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            return
        for line in lines:
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            self.add(stripped)

    def add(self, pattern: str):
        negated = pattern.startswith("!")
        if negated:
            pattern = pattern[1:]
        pattern = pattern.replace("\\", "/").strip()
        while pattern.startswith("./"):
            pattern = pattern[2:]
        anchored = pattern.startswith("/")
        pattern = pattern.lstrip("/")
        directory = pattern.endswith("/")
        pattern = pattern.rstrip("/")
        if not pattern:
            return
        self.rules.append(IgnoreRule(
            pattern=pattern,
            negated=negated,
            directory=directory,
            anchored=anchored,
            has_slash="/" in pattern,
        ))

    def match_rule(self, rule: IgnoreRule, rel: str, is_dir: bool) -> bool:
        rel = rel.replace("\\", "/").strip("/")
        if rule.directory and not is_dir and not rel.startswith(rule.pattern.rstrip("/") + "/"):
            pass
        if rule.anchored:
            if rule.directory:
                return rel == rule.pattern or rel.startswith(rule.pattern + "/")
            return fnmatch.fnmatchcase(rel, rule.pattern)
        if rule.has_slash:
            if rule.directory:
                return rel == rule.pattern or rel.startswith(rule.pattern + "/")
            return fnmatch.fnmatchcase(rel, rule.pattern)
        parts = rel.split("/")
        if rule.directory:
            return any(part == rule.pattern or fnmatch.fnmatchcase(part, rule.pattern) for part in parts[:-1] + ([parts[-1]] if is_dir else []))
        return any(fnmatch.fnmatchcase(part, rule.pattern) for part in parts)

    def ignored(self, rel: str, is_dir: bool = False) -> bool:
        ignored = False
        for rule in self.rules:
            if self.match_rule(rule, rel, is_dir):
                ignored = not rule.negated
        return ignored


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def file_bytes(path: Path) -> bytes | None:
    if not path.exists():
        return None
    return path.read_bytes()


def is_binary(data: bytes | None) -> bool:
    if data is None:
        return False
    return b"\0" in data[:8192]


def artifact_path(root: Path, rel: str) -> Path:
    rel_path = Path(*rel.split("/"))
    return root / rel_path


def copy_to_artifact(src: Path, root: Path, rel: str) -> None:
    dst = artifact_path(root, rel)
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)


def collect_paths(target: Target, inputs: list[str], include_missing: bool = False, include_ignored: bool = False) -> list[str]:
    matcher = IgnoreMatcher(target.path)
    out: list[str] = []
    seen = set()
    for raw in inputs:
        candidate = Path(raw)
        if not candidate.is_absolute():
            candidate = target.path / candidate
        resolved = assert_inside(target, candidate)
        if resolved.exists() and resolved.is_dir():
            for root, dirs, files in os.walk(resolved):
                root_path = Path(root)
                rel_root = rel_to_target(target, root_path)
                dirs[:] = [
                    d for d in dirs
                    if include_ignored or not matcher.ignored((Path(rel_root) / d).as_posix() if rel_root != "." else d, True)
                ]
                for name in files:
                    f = root_path / name
                    rel = rel_to_target(target, f)
                    if not include_ignored and matcher.ignored(rel, False):
                        continue
                    if rel not in seen:
                        seen.add(rel)
                        out.append(rel)
        else:
            rel = rel_to_target(target, resolved)
            if not include_missing and not resolved.exists():
                raise AihistError(f"Path does not exist: {resolved}")
            if not include_ignored and matcher.ignored(rel, resolved.is_dir()):
                continue
            if rel not in seen:
                seen.add(rel)
                out.append(rel)
    return out


def classify_mark(target: Target, mark) -> dict:
    rel = mark["path"]
    current = target.path / rel
    base_exists = bool(mark.get("base_exists"))
    base_sha = mark.get("base_sha")
    current_exists = current.exists()
    current_sha = sha256_file(current) if current_exists and current.is_file() else None
    if base_exists and not current_exists:
        action = "deleted"
    elif not base_exists and current_exists:
        action = "added"
    elif base_exists and current_exists and current_sha != base_sha:
        action = "modified"
    else:
        action = "unchanged"
    return {
        "path": rel,
        "action": action,
        "base_exists": base_exists,
        "base_sha": base_sha,
        "after_exists": current_exists,
        "after_sha": current_sha,
    }


def cmd_init(args):
    target = resolve_target(args.path, create=False)
    ensure_store(target)
    print(f"Initialized aihist target")
    print(f"target: {target.path}")
    print(f"store:  {target.store}")


def cmd_begin(args):
    target = resolve_target(args.path, create=False)
    ensure_store(target)
    sid = short_id("s")
    sp = session_path(target, sid)
    sp.mkdir(parents=True, exist_ok=True)
    session = {
        "id": sid,
        "target_id": target.target_id,
        "target_path": str(target.path),
        "label": args.label,
        "agent": args.agent,
        "status": "open",
        "created_at": utc_now(),
        "updated_at": utc_now(),
        "checkpoints": [],
    }
    write_session(target, sid, session)
    write_marks(target, sid, {"files": {}})
    meta = target_meta(target)
    meta["current_session"] = sid
    meta["updated_at"] = utc_now()
    write_target_meta(target, meta)
    git_commit_if_changed(target.store, f"aihist: begin {sid} {args.label}")
    print(f"Started session: {sid}")
    print("Before editing existing files, run: aihist mark <files>")


def cmd_mark(args):
    target = resolve_target(args.path, create=False)
    ensure_store(target)
    sid = active_session_id(target, args.session)
    session = load_session(target, sid)
    if session.get("status") != "open":
        raise AihistError(f"Session is not open: {sid}")
    rels = collect_paths(target, args.files, include_missing=args.new, include_ignored=args.include_ignored)
    if not rels:
        print("No files marked.")
        return
    marks = load_marks(target, sid)
    files = marks.setdefault("files", {})
    added = 0
    skipped = 0
    for rel in rels:
        if rel in files and not args.force:
            skipped += 1
            continue
        src = target.path / rel
        base_exists = src.exists() and not args.new
        item = {
            "path": rel,
            "marked_at": utc_now(),
            "base_exists": bool(base_exists),
            "base_sha": None,
            "base_size": None,
        }
        if base_exists:
            if not src.is_file():
                continue
            item["base_sha"] = sha256_file(src)
            item["base_size"] = src.stat().st_size
            copy_to_artifact(src, session_path(target, sid) / "baseline", rel)
        files[rel] = item
        added += 1
    session["updated_at"] = utc_now()
    write_marks(target, sid, marks)
    write_session(target, sid, session)
    git_commit_if_changed(target.store, f"aihist: mark {sid}")
    print(f"Marked {added} file(s) in session {sid}.")
    if skipped:
        print(f"Skipped {skipped} already-marked file(s). Use --force to replace baselines.")


def status_rows(target: Target, sid: str):
    marks = load_marks(target, sid)
    rows = []
    for rel in sorted(marks.get("files", {})):
        rows.append(classify_mark(target, marks["files"][rel]))
    return rows


def cmd_status(args):
    target = resolve_target(args.path, create=False)
    ensure_store(target)
    sid = active_session_id(target, args.session)
    rows = status_rows(target, sid)
    changed = [r for r in rows if r["action"] != "unchanged"]
    print(f"Session: {sid}")
    if not rows:
        print("No marked files.")
        return
    for row in rows:
        prefix = {
            "modified": "M",
            "added": "A",
            "deleted": "D",
            "unchanged": ".",
        }[row["action"]]
        print(f"{prefix} {row['path']}")
    print(f"{len(changed)} changed, {len(rows) - len(changed)} unchanged")


def checkpoint_dir(target: Target, sid: str, ckid: str) -> Path:
    return session_path(target, sid) / "checkpoints" / ckid


def save_checkpoint(target: Target, sid: str, summary: str, close: bool = False):
    session = load_session(target, sid)
    if session.get("status") != "open":
        raise AihistError(f"Session is not open: {sid}")
    rows = [r for r in status_rows(target, sid) if r["action"] != "unchanged"]
    ckid = short_id("ck")
    ckdir = checkpoint_dir(target, sid, ckid)
    files_root = ckdir / "files"
    entries = []
    for row in rows:
        rel = row["path"]
        if row["after_exists"]:
            copy_to_artifact(target.path / rel, files_root, rel)
        entries.append({
            "path": rel,
            "action": row["action"],
            "base_exists": row["base_exists"],
            "base_sha": row["base_sha"],
            "after_exists": row["after_exists"],
            "after_sha": row["after_sha"],
        })
    checkpoint = {
        "id": ckid,
        "session_id": sid,
        "target_path": str(target.path),
        "label": session.get("label"),
        "agent": session.get("agent"),
        "summary": summary,
        "timestamp": utc_now(),
        "file_count": len(entries),
        "files": entries,
    }
    write_json(ckdir / "checkpoint.json", checkpoint)
    session.setdefault("checkpoints", []).append({
        "id": ckid,
        "summary": summary,
        "timestamp": checkpoint["timestamp"],
        "file_count": len(entries),
    })
    session["updated_at"] = utc_now()
    if close:
        session["status"] = "closed"
        session["closed_at"] = utc_now()
        meta = target_meta(target)
        if meta.get("current_session") == sid:
            meta["current_session"] = None
            meta["updated_at"] = utc_now()
            write_target_meta(target, meta)
    write_session(target, sid, session)
    git_commit_if_changed(target.store, f"aihist: {'end' if close else 'save'} {sid} {ckid}")
    return ckid, len(entries)


def cmd_save(args):
    target = resolve_target(args.path, create=False)
    ensure_store(target)
    sid = active_session_id(target, args.session)
    ckid, count = save_checkpoint(target, sid, args.summary, close=False)
    print(f"Saved checkpoint: {ckid}")
    print(f"files: {count}")


def cmd_end(args):
    target = resolve_target(args.path, create=False)
    ensure_store(target)
    sid = active_session_id(target, args.session)
    ckid, count = save_checkpoint(target, sid, args.summary, close=True)
    print(f"Ended session: {sid}")
    print(f"final checkpoint: {ckid}")
    print(f"files: {count}")


def iter_sessions(target: Target):
    root = target.store / "sessions"
    if not root.exists():
        return []
    sessions = []
    for path in root.iterdir():
        if path.is_dir() and (path / "session.json").exists():
            sessions.append(load_json(path / "session.json", {}))
    return sorted(sessions, key=lambda s: s.get("created_at", ""))


def cmd_list(args):
    target = resolve_target(args.path, create=False)
    ensure_store(target)
    sessions = iter_sessions(target)
    if args.session:
        sessions = [s for s in sessions if s.get("id") == args.session]
    if not sessions:
        print("No sessions.")
        return
    for session in sessions:
        print(f"{session['id']} [{session.get('status')}] {session.get('created_at')} {session.get('label')}")
        for ck in session.get("checkpoints", []):
            print(f"  {ck['id']} {ck.get('timestamp')} files={ck.get('file_count')} {ck.get('summary')}")


def find_checkpoint(target: Target, ref: str):
    matches = []
    for session in iter_sessions(target):
        sid = session.get("id")
        for ck in session.get("checkpoints", []):
            ckid = ck.get("id")
            if ckid == ref or ckid.startswith(ref):
                data = load_json(checkpoint_dir(target, sid, ckid) / "checkpoint.json", None)
                if data:
                    matches.append((session, data))
    if not matches:
        raise AihistError(f"Unknown checkpoint: {ref}")
    if len(matches) > 1:
        raise AihistError(f"Ambiguous checkpoint prefix: {ref}")
    return matches[0]


def baseline_bytes(target: Target, session_id: str, rel: str, base_exists: bool):
    if not base_exists:
        return None
    path = artifact_path(session_path(target, session_id) / "baseline", rel)
    return file_bytes(path)


def checkpoint_after_bytes(target: Target, checkpoint, rel: str):
    entry = next((f for f in checkpoint.get("files", []) if f["path"] == rel), None)
    if not entry or not entry.get("after_exists"):
        return None
    return file_bytes(artifact_path(checkpoint_dir(target, checkpoint["session_id"], checkpoint["id"]) / "files", rel))


def decode_lines(data: bytes | None):
    if data is None:
        return []
    return data.decode("utf-8", errors="replace").splitlines()


def diff_bytes(left: bytes | None, right: bytes | None, left_name: str, right_name: str) -> str:
    if is_binary(left) or is_binary(right):
        return f"Binary files differ: {left_name} {right_name}\n"
    lines = list(difflib.unified_diff(
        decode_lines(left),
        decode_lines(right),
        fromfile=left_name,
        tofile=right_name,
        lineterm="",
    ))
    return "\n".join(lines) + ("\n" if lines else "")


def checkpoint_file_map(checkpoint):
    return {f["path"]: f for f in checkpoint.get("files", [])}


def build_diff(target: Target, left_ref: str | None, right_ref: str) -> str:
    if left_ref:
        _, left = find_checkpoint(target, left_ref)
        _, right = find_checkpoint(target, right_ref)
        paths = sorted(set(checkpoint_file_map(left)) | set(checkpoint_file_map(right)))
        chunks = []
        for rel in paths:
            lb = checkpoint_after_bytes(target, left, rel)
            rb = checkpoint_after_bytes(target, right, rel)
            if lb == rb:
                continue
            chunks.append(diff_bytes(lb, rb, f"{left['id']}/{rel}", f"{right['id']}/{rel}"))
        return "\n".join(c for c in chunks if c)
    _, checkpoint = find_checkpoint(target, right_ref)
    chunks = []
    for entry in checkpoint.get("files", []):
        rel = entry["path"]
        lb = baseline_bytes(target, checkpoint["session_id"], rel, entry.get("base_exists", False))
        rb = checkpoint_after_bytes(target, checkpoint, rel)
        if lb == rb:
            continue
        chunks.append(diff_bytes(lb, rb, f"baseline/{rel}", f"{checkpoint['id']}/{rel}"))
    return "\n".join(c for c in chunks if c)


def cmd_diff(args):
    target = resolve_target(args.path, create=False)
    ensure_store(target)
    if len(args.refs) not in (1, 2):
        raise AihistError("diff expects one checkpoint, or two checkpoints as: diff <from> <to>")
    left_ref = args.refs[0] if len(args.refs) == 2 else None
    right_ref = args.refs[1] if len(args.refs) == 2 else args.refs[0]
    text = build_diff(target, left_ref, right_ref)
    if text:
        print(text)
    else:
        print("No diff.")


def current_sha(path: Path):
    return sha256_file(path) if path.exists() and path.is_file() else None


def restore_plan_for_checkpoint(target: Target, checkpoint, file_filter: set[str] | None, force: bool):
    plans = []
    conflicts = []
    for entry in checkpoint.get("files", []):
        rel = entry["path"]
        if file_filter and rel not in file_filter:
            continue
        dst = target.path / rel
        cur_exists = dst.exists()
        cur_sha = current_sha(dst)
        base_exists = entry.get("base_exists", False)
        base_sha = entry.get("base_sha")
        after_exists = entry.get("after_exists", False)
        after_sha = entry.get("after_sha")
        if cur_sha == after_sha and cur_exists == after_exists:
            state = "noop"
        elif (not base_exists and not cur_exists) or (base_exists and cur_sha == base_sha):
            state = "apply"
        elif force:
            state = "force"
        else:
            state = "conflict"
            conflicts.append(rel)
        plans.append({
            "path": rel,
            "state": state,
            "after_exists": after_exists,
            "after_sha": after_sha,
            "checkpoint": checkpoint,
        })
    return plans, conflicts


def apply_restore_plan(target: Target, plans):
    failures = []
    for plan in plans:
        if plan["state"] in ("conflict", "noop"):
            continue
        rel = plan["path"]
        dst = target.path / rel
        try:
            if plan["after_exists"]:
                src = artifact_path(checkpoint_dir(target, plan["checkpoint"]["session_id"], plan["checkpoint"]["id"]) / "files", rel)
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
            else:
                if dst.exists():
                    dst.unlink()
        except OSError as exc:
            failures.append((rel, str(exc)))
    return failures


def cmd_restore(args):
    target = resolve_target(args.path, create=False)
    ensure_store(target)
    _, checkpoint = find_checkpoint(target, args.checkpoint)
    file_filter = set(collect_paths(target, args.files, include_missing=True)) if args.files else None
    plans, conflicts = restore_plan_for_checkpoint(target, checkpoint, file_filter, args.force)
    for plan in plans:
        action = "delete" if not plan["after_exists"] else "write"
        print(f"{plan['state']:8} {action:6} {plan['path']}")
    if conflicts and not args.force:
        print("Conflicts detected. Re-run with --force to overwrite.")
        raise SystemExit(2)
    if not args.apply:
        print("Dry run only. Add --apply to modify files.")
        return
    failures = apply_restore_plan(target, plans)
    if failures:
        for rel, msg in failures:
            print(f"failed {rel}: {msg}")
        raise SystemExit(3)
    print("Restore complete.")


def latest_checkpoint_for_path(target: Target, session, rel: str):
    for ck in reversed(session.get("checkpoints", [])):
        checkpoint = load_json(checkpoint_dir(target, session["id"], ck["id"]) / "checkpoint.json", {})
        for entry in checkpoint.get("files", []):
            if entry["path"] == rel:
                return entry
    return None


def cmd_rollback(args):
    target = resolve_target(args.path, create=False)
    ensure_store(target)
    sid = args.session or active_session_id(target, None)
    session = load_session(target, sid)
    marks = load_marks(target, sid)
    plans = []
    conflicts = []
    for rel, mark in sorted(marks.get("files", {}).items()):
        if args.files and rel not in set(collect_paths(target, args.files, include_missing=True)):
            continue
        dst = target.path / rel
        cur_sha = current_sha(dst)
        latest = latest_checkpoint_for_path(target, session, rel)
        expected_sha = latest.get("after_sha") if latest else mark.get("base_sha")
        base_exists = mark.get("base_exists", False)
        base_sha = mark.get("base_sha")
        if base_exists and cur_sha == base_sha:
            state = "noop"
        elif not base_exists and not dst.exists():
            state = "noop"
        elif cur_sha == expected_sha:
            state = "apply"
        elif args.force:
            state = "force"
        else:
            state = "conflict"
            conflicts.append(rel)
        plans.append({"path": rel, "state": state, "base_exists": base_exists})
    for plan in plans:
        action = "write" if plan["base_exists"] else "delete"
        print(f"{plan['state']:8} {action:6} {plan['path']}")
    if conflicts and not args.force:
        print("Conflicts detected. Re-run with --force to overwrite.")
        raise SystemExit(2)
    if not args.apply:
        print("Dry run only. Add --apply to modify files.")
        return
    failures = []
    for plan in plans:
        if plan["state"] in ("noop", "conflict"):
            continue
        rel = plan["path"]
        dst = target.path / rel
        try:
            if plan["base_exists"]:
                src = artifact_path(session_path(target, sid) / "baseline", rel)
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
            elif dst.exists():
                dst.unlink()
        except OSError as exc:
            failures.append((rel, str(exc)))
    if failures:
        for rel, msg in failures:
            print(f"failed {rel}: {msg}")
        raise SystemExit(3)
    print("Rollback complete.")


def cmd_export_patch(args):
    target = resolve_target(args.path, create=False)
    ensure_store(target)
    if len(args.refs) not in (1, 2):
        raise AihistError("export-patch expects one checkpoint, or two checkpoints as: export-patch <from> <to>")
    left_ref = args.refs[0] if len(args.refs) == 2 else None
    right_ref = args.refs[1] if len(args.refs) == 2 else args.refs[0]
    text = build_diff(target, left_ref, right_ref)
    if args.output:
        out = Path(args.output)
        out.parent.mkdir(parents=True, exist_ok=True) if out.parent != Path(".") else None
        out.write_text(text, encoding="utf-8", newline="\n")
        print(f"Wrote patch: {out}")
    else:
        print(text if text else "No diff.")


def parse_env_auto(value: str | None):
    if value is None:
        return None
    lowered = value.strip().lower()
    if lowered in ("1", "true", "yes", "on", "enabled"):
        return True
    if lowered in ("0", "false", "no", "off", "disabled"):
        return False
    return None


def auto_state(target: Target):
    env_state = parse_env_auto(os.environ.get("AIHIST_AUTO"))
    if env_state is not None:
        return env_state, "AIHIST_AUTO"
    meta = target_meta(target)
    return bool(meta.get("auto_checkpoint", False)), "target"


def cmd_auto(args):
    target = resolve_target(args.path, create=False)
    ensure_store(target)
    if args.mode in ("on", "off"):
        meta = target_meta(target)
        meta["auto_checkpoint"] = args.mode == "on"
        meta["updated_at"] = utc_now()
        write_target_meta(target, meta)
        git_commit_if_changed(target.store, f"aihist: auto {args.mode}")
    enabled, source = auto_state(target)
    print(f"auto: {'on' if enabled else 'off'}")
    print(f"source: {source}")
    print(f"target: {target.path}")


def build_parser():
    parser = argparse.ArgumentParser(prog="aihist", description="Local AI checkpoint history for non-Git workspaces.")
    parser.add_argument("--version", action="version", version=f"aihist {VERSION}")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("init")
    p.add_argument("path", nargs="?", default=".")
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("begin")
    p.add_argument("label")
    p.add_argument("--path", default=".")
    p.add_argument("--agent", default="manual")
    p.set_defaults(func=cmd_begin)

    p = sub.add_parser("mark")
    p.add_argument("files", nargs="+")
    p.add_argument("--path", default=".")
    p.add_argument("--session")
    p.add_argument("--new", action="store_true", help="Mark paths expected to be created by this session.")
    p.add_argument("--include-ignored", action="store_true", help="Allow explicitly marked ignored files.")
    p.add_argument("--force", action="store_true", help="Replace existing baseline marks.")
    p.set_defaults(func=cmd_mark)

    p = sub.add_parser("auto")
    p.add_argument("mode", choices=["status", "on", "off"])
    p.add_argument("--path", default=".")
    p.set_defaults(func=cmd_auto)

    p = sub.add_parser("status")
    p.add_argument("--path", default=".")
    p.add_argument("--session")
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("save")
    p.add_argument("summary")
    p.add_argument("--path", default=".")
    p.add_argument("--session")
    p.set_defaults(func=cmd_save)

    p = sub.add_parser("end")
    p.add_argument("summary")
    p.add_argument("--path", default=".")
    p.add_argument("--session")
    p.set_defaults(func=cmd_end)

    p = sub.add_parser("list")
    p.add_argument("--path", default=".")
    p.add_argument("--session")
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("diff")
    p.add_argument("refs", nargs="+", help="One checkpoint for baseline->checkpoint, or two checkpoints as from to.")
    p.add_argument("--path", default=".")
    p.set_defaults(func=cmd_diff)

    p = sub.add_parser("restore")
    p.add_argument("checkpoint")
    p.add_argument("files", nargs="*")
    p.add_argument("--path", default=".")
    p.add_argument("--apply", action="store_true")
    p.add_argument("--force", action="store_true")
    p.set_defaults(func=cmd_restore)

    p = sub.add_parser("rollback")
    p.add_argument("session", nargs="?")
    p.add_argument("files", nargs="*")
    p.add_argument("--path", default=".")
    p.add_argument("--apply", action="store_true")
    p.add_argument("--force", action="store_true")
    p.set_defaults(func=cmd_rollback)

    p = sub.add_parser("export-patch")
    p.add_argument("refs", nargs="+", help="One checkpoint for baseline->checkpoint, or two checkpoints as from to.")
    p.add_argument("--path", default=".")
    p.add_argument("--output")
    p.set_defaults(func=cmd_export_patch)

    return parser


def main(argv=None):
    configure_stdio()
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        args.func(args)
    except AihistError as exc:
        print(f"aihist: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
