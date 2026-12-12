#!/usr/bin/env python3
"""ACP stdio proxy for sessions launched by an ACP editor."""

import json
import os
import socket
import subprocess
import sys
import threading
import uuid

import broker


def main():
    command = os.environ.get('AGY_EXECUTABLE', 'agy')
    agent = subprocess.Popen([command, 'acp', *sys.argv[1:]], stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, bufsize=0)
    write_lock = threading.Lock()
    pending = {}
    pending_lock = threading.Lock()
    prompt_ids = set()
    prompt_lock = threading.Lock()
    snapshot = {'usage': 'Usage unavailable', 'windows': [], 'detail': 'Connected via ACP',
                'event_id': uuid.uuid4().hex}
    snapshot_path = broker.DIRECTORY / f'antigravity-{os.getpid()}.json'

    def save_snapshot():
        try:
            broker.DIRECTORY.mkdir(mode=0o700, parents=True, exist_ok=True)
            temporary = snapshot_path.with_suffix('.tmp')
            temporary.write_text(json.dumps(snapshot))
            os.chmod(temporary, 0o600)
            temporary.replace(snapshot_path)
        except OSError:
            pass
    output_lock = threading.Lock()

    def send_client(line):
        with output_lock:
            sys.stdout.buffer.write(line)
            sys.stdout.buffer.flush()

    def send_agent(message):
        with write_lock:
            agent.stdin.write((json.dumps(message) + '\n').encode())
            agent.stdin.flush()

    def request_permission(message, state):
        params = message.get('params', {})
        tool = params.get('toolCall', {})
        data = {'provider': 'Antigravity', 'session_id': params.get('sessionId'),
                'tool_name': tool.get('title') or tool.get('kind') or 'Tool request',
                'tool_input': tool.get('rawInput') or tool}
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as stream:
                stream.settimeout(115)
                with pending_lock:
                    if state['cancelled']:
                        return
                    state['socket'] = stream
                stream.connect(str(broker.SOCKET))
                broker.send(stream, {'action': 'request', 'data': data})
                result = broker.receive(stream)
            decision = result.get('decision')
            option_kind = 'allow_once' if decision == 'allow' else 'reject_once'
            option = next((item for item in params.get('options', [])
                           if item.get('kind') == option_kind), None)
            with pending_lock:
                cancelled = state['cancelled']
                pending.pop(message['id'], None)
            if cancelled:
                return
            elif decision in ('allow', 'deny') and option:
                outcome = {'outcome': 'selected', 'optionId': option['optionId']}
            else:
                send_client((json.dumps(message) + '\n').encode())
                return
            send_agent({'jsonrpc': '2.0', 'id': message['id'], 'result': {'outcome': outcome}})
        except (OSError, ValueError, KeyError):
            with pending_lock:
                cancelled = state['cancelled']
                pending.pop(message['id'], None)
            if cancelled:
                return
            else:
                send_client((json.dumps(message) + '\n').encode())

    def agent_output():
        for line in agent.stdout:
            try:
                message = json.loads(line)
                update = message.get('params', {}).get('update', {})
                if message.get('method') == 'session/update' and update.get('sessionUpdate') == 'usage_update':
                    used, size = update.get('used'), update.get('size')
                    if isinstance(used, int) and isinstance(size, int) and size > 0:
                        snapshot.update(usage=f'{used:,} / {size:,} context tokens',
                                        detail='Current ACP session context window')
                        save_snapshot()
                with prompt_lock:
                    completed = message.get('id') in prompt_ids and 'result' in message
                    if completed:
                        prompt_ids.remove(message['id'])
                if completed:
                    snapshot['event_id'] = uuid.uuid4().hex
                    save_snapshot()
                if message.get('method') == 'session/request_permission' and 'id' in message:
                    state = {'session': message.get('params', {}).get('sessionId'), 'cancelled': False}
                    with pending_lock:
                        pending[message['id']] = state
                    threading.Thread(target=request_permission, args=(message, state), daemon=True).start()
                    continue
            except (ValueError, AttributeError):
                pass
            send_client(line)

    save_snapshot()
    threading.Thread(target=agent_output, daemon=True).start()
    try:
        for line in sys.stdin.buffer:
            try:
                message = json.loads(line)
                if message.get('method') == 'session/prompt' and 'id' in message:
                    with prompt_lock:
                        prompt_ids.add(message['id'])
                if message.get('method') == 'session/cancel':
                    session = message.get('params', {}).get('sessionId')
                    with pending_lock:
                        cancelled = []
                        for request_id, state in pending.items():
                            if state['session'] == session:
                                state['cancelled'] = True
                                cancelled.append(request_id)
                                if state.get('socket'):
                                    try:
                                        state['socket'].shutdown(socket.SHUT_RDWR)
                                    except OSError:
                                        pass
                    for request_id in cancelled:
                        send_agent({'jsonrpc': '2.0', 'id': request_id,
                                    'result': {'outcome': {'outcome': 'cancelled'}}})
            except (ValueError, AttributeError):
                pass
            with write_lock:
                agent.stdin.write(line)
                agent.stdin.flush()
    except (BrokenPipeError, OSError):
        pass
    finally:
        agent.stdin.close()
        agent.wait()
        snapshot_path.unlink(missing_ok=True)


if __name__ == '__main__':
    main()
