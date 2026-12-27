"""A private Table World server for the playtest scripts: no game window, nothing shared with one that is open."""
import json
import os
import subprocess

# The Table World MCP server (it speaks MCP over stdin and stdout): the .dll of the repo, or the .exe a build ships.
DLL = os.environ.get('TABLE_WORLD_MCP', r'F:\Users\Migue\Desktop\Proyectos Personales\table-world\mcp-server\bin\Release\net9.0\TableWorld.Mcp.dll')


class TW:
    def __init__(self):
        self.p = subprocess.Popen([DLL, '--no-bridge'] if DLL.endswith('.exe') else ['dotnet', DLL, '--no-bridge'], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, encoding='utf-8', bufsize=1)
        self.n = 0
        self.rpc('initialize', {'protocolVersion': '2024-11-05', 'capabilities': {},
                                'clientInfo': {'name': 'tornaris-playtest', 'version': '1'}})
        self.send({'jsonrpc': '2.0', 'method': 'notifications/initialized'})

    def send(self, msg):
        self.p.stdin.write(json.dumps(msg) + '\n')
        self.p.stdin.flush()

    def rpc(self, method, params=None):
        self.n += 1
        me = self.n
        self.send({'jsonrpc': '2.0', 'id': me, 'method': method, 'params': params or {}})
        while True:
            line = self.p.stdout.readline()
            if not line:
                raise RuntimeError('server closed')
            line = line.strip()
            if not line.startswith('{'):
                continue
            msg = json.loads(line)
            if msg.get('id') == me:
                if 'error' in msg:
                    raise RuntimeError(json.dumps(msg['error']))
                return msg['result']

    def call(self, tool, **args):
        res = self.rpc('tools/call', {'name': tool, 'arguments': args})
        text = ''.join(c.get('text', '') for c in res.get('content', []))
        try:
            return json.loads(text)
        except ValueError:
            return {'raw': text}

    def close(self):
        try:
            self.p.stdin.close()
            self.p.terminate()
        except Exception:
            pass
