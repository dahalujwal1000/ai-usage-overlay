"""Read locally recorded session usage without sending private data anywhere."""

from contextlib import closing
import json
import os
import sqlite3
import subprocess
from datetime import datetime
from pathlib import Path
import broker

HOME = Path.home()
ROOT = Path(__file__).resolve().parent
READER = ROOT / ("runtime/bin/overlay-reader.exe" if os.name == "nt" else "overlay-reader")


def quota_window(item, weekly=False):
    labels = {"weekly", "7d", "7 days", "secondary"} if weekly else {"5h", "5 hours", "5h window", "primary"}
    for window in item.get("windows") or []:
        if isinstance(window, dict) and str(window.get("label", "")).lower() in labels:
            return window
    return {}


def completion_time(path, end, provider):
    """Check the latest complete records, including with older native readers."""
    with path.open("rb") as stream:
        start = max(0, end - 512 * 1024)
        stream.seek(start)
        lines = stream.read(end - start).split(b"\n")
    marker = b"task_complete" if provider == "Codex" else b"end_turn"
    for line in reversed(lines):
        if marker not in line:
            continue
        try:
            record = json.loads(line)
            if provider == "Codex":
                payload = record.get("payload") or {}
                if record.get("type") != "event_msg" or payload.get("type") != "task_complete":
                    continue
                if payload.get("root_turn_id") and payload["root_turn_id"] != payload.get("turn_id"):
                    continue
            else:
                if record.get("type") != "assistant" or record.get("isSidechain") or record.get("isApiErrorMessage"):
                    continue
                if (record.get("message") or {}).get("stop_reason") != "end_turn":
                    continue
            return datetime.fromisoformat(record["timestamp"].replace("Z", "+00:00")).timestamp()
        except (KeyError, ValueError, AttributeError, OverflowError, OSError):
            continue


class SessionLog:
    """Keep counters only, resuming after the last complete JSONL record."""
    def __init__(self):
        self.identity = None
        self.offset = 0
        self.modified = None
        self.total = None
        self.messages = {}
        self.event = None
        self.limits = None
        self.checked_offset = 0
        self.completed_at = None

    def completion(self, path, provider):
        if self.checked_offset != self.offset:
            self.completed_at = completion_time(path, self.offset, provider)
            self.checked_offset = self.offset
        return self.completed_at

    def read(self, path, accept):
        with path.open("rb") as stream:
            stat = os.fstat(stream.fileno())
            identity = (str(path), stat.st_dev, stat.st_ino)
            rewritten = stat.st_size == self.offset and stat.st_mtime_ns != self.modified
            if self.identity != identity or stat.st_size < self.offset or rewritten:
                self.__init__()
                self.identity = identity
            self.modified = stat.st_mtime_ns
            if self.offset == stat.st_size:
                return
            stream.seek(self.offset)
            if READER.is_file():
                try:
                    self.read_native(stream, accept)
                    return
                except (OSError, ValueError, subprocess.SubprocessError):
                    stream.seek(self.offset)
            for line in stream:
                if not line.endswith(b"\n"):
                    break
                self.offset += len(line)
                try:
                    accept(json.loads(line))
                except (ValueError, TypeError, AttributeError, OverflowError):
                    continue

    def read_native(self, stream, accept):
        # The helper inherits the open file at the last committed byte. Only
        # counters and event identifiers cross back into the resident process.
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        with subprocess.Popen([str(READER)], stdin=stream, stdout=subprocess.PIPE,
                              creationflags=flags) as reader:
            consumed = None
            for line in reader.stdout:
                record = json.loads(line)
                if "consumed" in record:
                    consumed = record["consumed"]
                else:
                    try:
                        accept(record)
                    except (ValueError, TypeError, AttributeError, OverflowError):
                        continue
            if reader.wait() or consumed is None:
                raise ValueError("Incomplete session read")
            self.offset += consumed

    def codex(self, record):
        payload = record.get("payload", {})
        if payload.get("type") == "message" and payload.get("role") == "assistant":
            self.event = record.get("timestamp") or record.get("ordinal")
        if payload.get("type") != "token_count":
            return
        total = (payload.get("info") or {}).get("total_token_usage", {}).get("total_tokens")
        if isinstance(total, int):
            self.total = total
        limits = payload.get("rate_limits") or {}
        if limits.get("limit_id") == "codex" and (limits.get("primary") or limits.get("secondary")):
            stamp = datetime.fromisoformat(record.get("timestamp", "").replace("Z", "+00:00"))
            self.limits = (stamp.timestamp(), limits)

    def claude(self, record):
        if record.get("type") != "assistant":
            return
        message = record.get("message") or {}
        counts = message.get("usage")
        key = message.get("id") or record.get("uuid")
        if counts and key:
            fields = ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
            value = sum(int(counts.get(field) or 0) for field in fields)
            self.total = (self.total or 0) + value - self.messages.get(key, 0)
            self.messages[key] = value
            self.event = record.get("uuid") or key


codex_log = SessionLog()
claude_log = SessionLog()


def latest_file(pattern):
    return max(HOME.glob(pattern), key=lambda path: path.stat().st_mtime_ns, default=None)


def codex_usage():
    path = latest_file(".codex/sessions/**/*.jsonl")
    if path is None:
        return None
    codex_log.read(path, codex_log.codex)
    result = {"event_id": codex_log.event, "limits": codex_log.limits,
              "completed_at": codex_log.completion(path, "Codex")}
    if codex_log.total is not None:
        result["usage"] = f"{codex_log.total:,} tokens"
    return result


def claude_usage():
    path = latest_file(".claude/projects/**/*.jsonl")
    if path is None:
        return None
    claude_log.read(path, claude_log.claude)
    result = {"event_id": claude_log.event, "completed_at": claude_log.completion(path, "Claude Code")}
    if claude_log.total is not None:
        result["usage"] = f"{claude_log.total:,} tokens"
    return result


def opencode_usage():
    candidates = [Path(os.environ.get('XDG_DATA_HOME', HOME / '.local/share')) / 'opencode/opencode.db',
                  HOME / '.local/share/opencode/opencode.db']
    if os.name == 'nt' and os.environ.get('LOCALAPPDATA'):
        candidates.append(Path(os.environ['LOCALAPPDATA']) / 'opencode/opencode.db')
    path = next((candidate for candidate in candidates if candidate.exists()), None)
    if path is None:
        return None
    with closing(sqlite3.connect(f'{path.as_uri()}?mode=ro', uri=True, timeout=1)) as connection:
        row = connection.execute(
            'SELECT tokens_input, tokens_output, tokens_reasoning, tokens_cache_read, '
            'tokens_cache_write, cost FROM session ORDER BY time_updated DESC LIMIT 1'
        ).fetchone()
    if not row:
        return None
    total = sum(value or 0 for value in row[:5])
    return {'usage': f'{total:,} tokens', 'windows': [], 'event_id': str(total),
            'detail': f'Latest recorded OpenCode session, including cache tokens · ${row[5] or 0:.4f}'}


def antigravity_usage():
    files = broker.DIRECTORY.glob('antigravity-*.json')
    path = max(files, key=lambda item: item.stat().st_mtime, default=None)
    if path is None:
        return None
    return json.loads(path.read_text())


def collect():
    results = {}
    for name, reader in (('Codex', codex_usage), ('Claude Code', claude_usage),
                         ('OpenCode', opencode_usage), ('Antigravity', antigravity_usage)):
        try:
            result = reader()
            if isinstance(result, dict) and result:
                results[name] = result
        except (OSError, sqlite3.Error, TypeError, ValueError):
            continue
    return results
