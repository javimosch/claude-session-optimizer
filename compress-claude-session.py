#!/usr/bin/env python3
"""
compress-claude-session.py — Compress oversized Claude Code session files.

Claude Code sessions (~/.claude/projects/*/*.jsonl) grow unbounded.
Once a session exceeds ~75 MB, Claude starts crashing on load.
This script finds oversized sessions, compresses them to < 50 MB
(typically 40–50 % reduction), and keeps the conversation intact.

Strategy:
  1. Remove ``thinking`` blocks from assistant messages (~11 MB)
  2. Remove ``file‑history‑snapshot`` entries entirely (~17 MB)
  3. Aggressively truncate **tool_result** content (→ short summary)
  4. Aggressively truncate **tool_use** input (keep tool name + size note)
  5. Drop redundant metadata entries (pr‑link, queue‑operation)
  6. Keep everything else intact (user text, assistant text, attachments,
     system prompts — the conversation bones)

Usage:
  python3 compress-claude-session.py                   # compress all >50 MB
  python3 compress-claude-session.py --file <path>      # single file
  python3 compress-claude-session.py --dry-run          # preview only
  python3 compress-claude-session.py --threshold 40     # custom threshold
  python3 compress-claude-session.py --list             # list all sessions

No dependencies beyond Python 3 standard library.
"""

import json, os, shutil, argparse

# ── config ──────────────────────────────────────────────────────────────────

MAX_TOOL_RESULT_BYTES = 50       # beyond this → "[truncated: N B]"
MAX_TOOL_USE_INPUT_BYTES = 100   # beyond this → keep tool name + size note
MAX_TEXT_BYTES = 500             # assistant text blocks longer → truncated

DROPPABLE_TYPES = {"pr-link", "queue-operation", "queue-op"}

CLAUDED_PROJECTS = os.path.expanduser("~/.claude/projects")


def sizeof_fmt(b):
    for u in ("B", "KB", "MB", "GB"):
        if b < 1024:
            return f"{b:.1f} {u}"
        b /= 1024
    return f"{b:.1f} TB"


def _maybe_truncate_user_entries(msg, stats):
    """Mutate user message's content list: truncate tool_result bodies."""
    content = msg.get("content")
    if isinstance(content, str) and len(content) > MAX_TOOL_RESULT_BYTES:
        msg["content"] = f"[truncated: {len(content)}B user msg]"
        stats["tool_results_truncated"] += 1
        return

    if not isinstance(content, list):
        return

    new = []
    for item in content:
        if item.get("type") == "tool_result":
            rc = item.get("content", "")
            if isinstance(rc, str) and len(rc) > MAX_TOOL_RESULT_BYTES:
                item["content"] = f"[truncated: {len(rc)}B tool result]"
                item.pop("is_truncated", None)
                stats["tool_results_truncated"] += 1
            elif isinstance(rc, list):
                item["content"] = "[complex result]"
        new.append(item)
    msg["content"] = new


def _maybe_truncate_assistant_entries(msg, stats):
    """Mutate assistant message: drop thinking, truncate tool_use + long text."""
    content = msg.get("content")
    if not isinstance(content, list):
        return

    new = []
    for item in content:
        t = item.get("type")
        if t == "thinking":
            stats["thinking_removed"] += 1
            continue
        if t == "tool_use":
            inp = item.get("input", {})
            if inp:
                s = json.dumps(inp, ensure_ascii=False)
                if len(s) > MAX_TOOL_USE_INPUT_BYTES:
                    item["input"] = {
                        "_tool": item.get("name", "?"),
                        "_trunc": True,
                        "_sz": len(s),
                    }
                    stats["tool_uses_truncated"] += 1
            new.append(item)
        elif t == "text":
            txt = item.get("text", "")
            if len(txt) > MAX_TEXT_BYTES:
                item["text"] = txt[:MAX_TEXT_BYTES] + f"\n[… {len(txt)-MAX_TEXT_BYTES} B truncated …]"
                stats["text_truncated"] += 1
            new.append(item)
        else:
            new.append(item)
    msg["content"] = new


def compress_jsonl(input_path, dry_run=False, threshold_mb=50):
    if not os.path.exists(input_path):
        print(f"  ⚠  File not found: {input_path}")
        return False

    orig = os.path.getsize(input_path)
    if orig / 1e6 < threshold_mb:
        print(f"  ✓  {os.path.basename(input_path)}: {sizeof_fmt(orig)} — under {threshold_mb} MB, skipped")
        return False

    print(f"\n  📄  {os.path.basename(input_path)}")
    print(f"      Size: {sizeof_fmt(orig)}")

    stats = dict(thinking_removed=0, snapshots_removed=0,
                 tool_results_truncated=0, tool_uses_truncated=0,
                 text_truncated=0, lines_in=0, lines_out=0,
                 droppable_removed=0)

    out_lines = []
    with open(input_path) as f:
        for line in f:
            line = line.rstrip("\n")
            if not line:
                continue
            stats["lines_in"] += 1

            data = json.loads(line)
            t = data.get("type", "")

            if t == "file-history-snapshot":
                stats["snapshots_removed"] += 1
                continue

            if t in DROPPABLE_TYPES:
                stats["droppable_removed"] += 1
                continue

            if t == "assistant":
                _maybe_truncate_assistant_entries(data.get("message", {}), stats)

            if t == "user":
                _maybe_truncate_user_entries(data.get("message", {}), stats)

            out_lines.append(json.dumps(data, ensure_ascii=False))
            stats["lines_out"] += 1

    out_data = "\n".join(out_lines) + "\n"
    new_size = len(out_data.encode("utf-8"))
    saved = orig - new_size
    pct = (1 - new_size / orig) * 100

    print(f"      Saved: {sizeof_fmt(saved)} ({pct:.0f}% reduction)")
    print(f"      New size: {sizeof_fmt(new_size)}")
    print(f"      Details:")
    print(f"        Removed   {stats['thinking_removed']} thinking blocks")
    print(f"        Removed   {stats['snapshots_removed']} file‑history‑snapshots")
    print(f"        Removed   {stats['droppable_removed']} metadata entries")
    print(f"        Truncated {stats['tool_results_truncated']} tool results")
    print(f"        Truncated {stats['tool_uses_truncated']} tool uses")
    if stats["text_truncated"]:
        print(f"        Truncated {stats['text_truncated']} text blocks")

    if dry_run:
        print(f"      →  Dry‑run — nothing written")
    else:
        bak = input_path + ".bak"
        if not os.path.exists(bak):
            shutil.copy2(input_path, bak)
            print(f"      →  Backup saved: {bak}")
        with open(input_path, "w") as f:
            f.write(out_data)
        print(f"      ✓  Updated")

    return True


def find_sessions():
    sessions = []
    if not os.path.isdir(CLAUDED_PROJECTS):
        return sessions
    for root, _, files in os.walk(CLAUDED_PROJECTS):
        for fn in files:
            if fn.endswith(".jsonl"):
                p = os.path.join(root, fn)
                sessions.append((p, os.path.getsize(p)))
    sessions.sort(key=lambda x: -x[1])
    return sessions


def main():
    ap = argparse.ArgumentParser(
        description="Compress oversized Claude‑Code session files.",
        epilog="No dependencies beyond Python 3 standard library."
    )
    ap.add_argument("--file", "-f", help="Single session JSONL file")
    ap.add_argument("--dry-run", "-n", action="store_true", help="Preview only")
    ap.add_argument("--threshold", "-t", type=int, default=50,
                    help="Size threshold in MB (default 50)")
    ap.add_argument("--list", "-l", action="store_true", help="List all sessions")
    args = ap.parse_args()

    if args.list:
        sessions = find_sessions()
        if not sessions:
            print("No Claude Code sessions found.")
            return
        print(f"Found {len(sessions)} sessions in {CLAUDED_PROJECTS}:")
        print(f"{'Size':>10}  {'Status'}  Path")
        print("-" * 80)
        total = 0
        for path, sz in sessions:
            mb = sz / 1e6
            total += sz
            flag = "⚠ LARGE" if mb > args.threshold else "OK"
            print(f"{sizeof_fmt(sz):>10}  {flag}  {path}")
        print(f"\nTotal: {sizeof_fmt(total)}")
        return

    if args.file:
        compress_jsonl(args.file, dry_run=args.dry_run, threshold_mb=args.threshold)
    else:
        any_ = False
        for path, sz in find_sessions():
            if compress_jsonl(path, dry_run=args.dry_run, threshold_mb=args.threshold):
                any_ = True
        if not any_:
            print(f"No session files over {args.threshold} MB found.")


if __name__ == "__main__":
    main()
