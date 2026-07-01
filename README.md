# Claude Session Optimizer

**Recover disk space and prevent crashes from bloated Claude Code sessions.**

Claude Code sessions (`~/.claude/projects/*/*.jsonl`) grow unboundedly. Once a session exceeds **~75 MB**, Claude starts crashing on load. This tool finds oversized sessions and compresses them to **< 50 MB** while keeping your conversation history intact.

## Features

- 🚀 **40–50 % typical reduction** — reclaims disk space without losing conversation
- 🛡️ **Auto-backup** — creates `.bak` before modifying any file
- 🔍 **Dry-run mode** — preview savings before committing
- 📋 **Session list** — see all sessions sorted by size
- 📦 **Zero dependencies** — pure Python 3 standard library
- 🔧 **Configurable threshold** — set your own MB limit

## Quick Start

```bash
# List all sessions with sizes
python3 compress-claude-session.py --list

# Compress all sessions over 50 MB
python3 compress-claude-session.py

# Preview what would be compressed (no writes)
python3 compress-claude-session.py --dry-run

# Target a specific session
python3 compress-claude-session.py --file ~/.claude/projects/-my-project/uuid.jsonl

# Use a custom threshold (e.g., 30 MB)
python3 compress-claude-session.py --threshold 30
```

## What Gets Removed / Truncated

| Component | Why | Typical savings |
|-----------|-----|-----------------|
| **thinking** blocks | Claude's internal reasoning — not needed to continue conversation | ~11 MB |
| **file-history-snapshots** | File undo history — safe to drop, auto-rebuilt | ~17 MB |
| **pr-link, queue-operation** | Redundant metadata — not conversation content | ~1 MB |
| **tool_result** content (large) | Command output → replaced with `[truncated: N B]` | ~3 MB |
| **tool_use** input (large) | Tool arguments → replaced with tool name + size note | ~4 MB |

**Everything else stays:** user messages, assistant text responses, attachments, goal definitions, system prompts, mode/permission markers, and small tool results (< 50 B).

## Installation

### Option 1: Direct download

```bash
curl -O https://raw.githubusercontent.com/javimosch/claude-session-optimizer/main/compress-claude-session.py
chmod +x compress-claude-session.py
```

### Option 2: Clone the repo

```bash
git clone https://github.com/javimosch/claude-session-optimizer.git
cd claude-session-optimizer
```

### Option 3: One-liner (alias)

```bash
alias cs-optimize='python3 ~/claude-session-optimizer/compress-claude-session.py'
```

## Usage Scenarios

### 🔴 Session crashing on load

```bash
# 1. Find the culprit
python3 compress-claude-session.py --list
# Look for entries marked ⚠ LARGE

# 2. Preview savings
python3 compress-claude-session.py --dry-run --file ~/.claude/projects/-project/uuid.jsonl

# 3. Compress
python3 compress-claude-session.py --file ~/.claude/projects/-project/uuid.jsonl

# 4. Verify
ls -lh ~/.claude/projects/-project/uuid.jsonl
```

### 🟡 Proactive maintenance (cron)

```bash
# Weekly compression of everything over 70 MB
0 9 * * 1 python3 ~/tools/compress-claude-session.py --threshold 70
```

### 🟢 Quick health check

```bash
python3 compress-claude-session.py --list | grep -c LARGE
# Returns number of oversized sessions
```

## How It Works

Claude Code sessions are JSONL files where each line is a JSON object with a `type` field:

| `type` | Purpose | Action |
|--------|---------|--------|
| `user` | User message with optional `tool_result` blocks | Truncate large content |
| `assistant` | Assistant message with `thinking`, `tool_use`, `text` | Remove thinking, truncate tool_use |
| `file-history-snapshot` | File undo backup | **Dropped entirely** |
| `attachment` | Goal/request metadata | **Kept** |
| `last-prompt` | System prompt history | **Kept** |
| `pr-link` | PR reference tracking | **Dropped** |
| `queue-operation` | Internal queue state | **Dropped** |
| `mode` / `permission-mode` | Session mode markers | **Kept** |
| `ai-title` | Auto-generated title | **Kept** |
| `system` | System messages | **Kept** |

## Safety

- **Backups**: A `.bak` file is created before the first compression. If you run the tool again, existing `.bak` files are preserved (not overwritten).
- **Idempotent**: Running compression on an already-compressed session is a no-op (size won't change much).
- **Dry-run**: Use `--dry-run` to see exactly what would be removed or truncated.

## Requirements

- **Python 3.6+** (standard library only)
- Works on **Linux, macOS, WSL**
- Does **not** work on bare Windows (path handling assumes POSIX)

## License

MIT — see [LICENSE](LICENSE).

---

*Made because waiting for Claude to crash at 75 MB is no way to live.*
