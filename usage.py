"""Read locally recorded session usage without sending private data anywhere."""

import json
import os
import sqlite3
import time
from pathlib import Path

HOME = Path.home()
_cache = None
_cache_time = 0.0


def latest_file(pattern):
    files = HOME.glob(pattern)
    return max(files, key=lambda path: path.stat().st_mtime, default=None)


def codex_usage():
    path = latest_file('.codex/sessions/**/*.jsonl')
    if path is None:
        return None
    last = None
    event_id = None
    with path.open(encoding='utf-8') as stream:
        for line in stream:
            try:
                record = json.loads(line)
                payload = record.get('payload', {})
                if payload.get('type') == 'token_count' and payload.get('info'):
                    last = payload
                if payload.get('type') == 'message' and payload.get('role') == 'assistant':
                    event_id = str(record.get('timestamp') or record.get('ordinal') or '')
            except (ValueError, AttributeError):
                continue
    if not last:
        return None
    total = last['info'].get('total_token_usage', {}).get('total_tokens')
    if total is None:
        return None
    return {'usage': f'{total:,} tokens', 'windows': [], 'event_id': event_id,
            'detail': 'Latest recorded Codex session total'}


def claude_usage():
    path = latest_file('.claude/projects/**/*.jsonl')
    if path is None:
        return None
    messages = {}
    event_id = None
    with path.open(encoding='utf-8') as stream:
        for line in stream:
            try:
                record = json.loads(line)
                message = record.get('message', {})
                usage = message.get('usage')
                if record.get('type') == 'assistant' and usage:
                    messages[message.get('id') or record.get('uuid')] = usage
                    event_id = record.get('uuid') or message.get('id')
            except (ValueError, AttributeError):
                continue
    if not messages:
        return None
    fields = ('input_tokens', 'output_tokens', 'cache_creation_input_tokens', 'cache_read_input_tokens')
    total = sum(sum(usage.get(field, 0) or 0 for field in fields) for usage in messages.values())
    return {'usage': f'{total:,} tokens', 'windows': [], 'event_id': event_id,
            'detail': 'Latest recorded Claude session total, including cache tokens'}


def opencode_usage():
    path = HOME / '.local/share/opencode/opencode.db'
    if not path.exists():
        return None
    with sqlite3.connect(f'{path.as_uri()}?mode=ro', uri=True, timeout=1) as connection:
        row = connection.execute(
            'SELECT tokens_input, tokens_output, tokens_reasoning, tokens_cache_read, '
            'tokens_cache_write, cost FROM session ORDER BY time_updated DESC LIMIT 1'
        ).fetchone()
    if not row:
        return None
    total = sum(value or 0 for value in row[:5])
    return {'usage': f'{total:,} tokens', 'windows': [],
            'detail': f'Latest recorded OpenCode session, including cache tokens · ${row[5] or 0:.4f}'}


def antigravity_usage():
    runtime = Path(os.environ.get('XDG_RUNTIME_DIR', f'/tmp/ai-usage-overlay-{os.getuid()}'))
    files = (runtime / 'ai-usage-overlay').glob('antigravity-*.json')
    path = max(files, key=lambda item: item.stat().st_mtime, default=None)
    if path is None:
        return None
    return json.loads(path.read_text())


def collect():
    """Return the latest locally recorded totals, cached for 15 seconds."""
    global _cache, _cache_time
    if _cache is not None and time.monotonic() - _cache_time < 15:
        return _cache
    results = {}
    for name, reader in (('Codex', codex_usage), ('Claude Code', claude_usage),
                         ('OpenCode', opencode_usage), ('Antigravity', antigravity_usage)):
        try:
            result = reader()
            if result:
                results[name] = result
        except (OSError, sqlite3.Error, TypeError, ValueError):
            continue
    _cache = results
    _cache_time = time.monotonic()
    return results
