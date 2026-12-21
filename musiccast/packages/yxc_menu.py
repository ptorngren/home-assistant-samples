"""Walks a MusicCast player's list menu (YXC netusb getListInfo/setListControl).

Shared by play_server.py, get_playing_server.py, walk_server.py, play_netradio.py and
get_recent_netradio.py. The menu belongs
to the player's input (`server`, `net_radio`); its position is shared with the MusicCast app.
The device lists 8 rows per request, from an index that is a multiple of 8.
"""
import base64
import json
import sys
import urllib.request


def emit(obj):
    """Prints one compact JSON line and exits."""
    print(json.dumps(obj, ensure_ascii=False, separators=(',', ':')))
    sys.exit(0)


def b64_arg(argv, i):
    """Argument i, base64-decoded; '' when absent or not base64."""
    try:
        return base64.b64decode(argv[i]).decode('utf-8') if len(argv) > i else ''
    except Exception:
        return ''


def segments(path):
    """Path split on '/', a trailing empty segment dropped."""
    parts = path.split('/')
    if parts and parts[-1] == '':
        parts.pop()
    return parts


class Menu:
    def __init__(self, ip, input_name, fail, label='Server'):
        """fail(reason) must not return; label names the menu in failure texts."""
        self.base = f'http://{ip}/YamahaExtendedControl/v1/'
        self.input = input_name
        self.ip = ip
        self.fail = fail
        self.label = label

    def get(self, call, body=None):
        """The parsed answer, or None when the player did not answer. With body
        (a dict) the call is a JSON POST."""
        headers = {'X-AppName': 'MusicCast/1.0'}
        data = None
        if body is not None:
            data = json.dumps(body).encode('utf-8')
            headers['Content-Type'] = 'application/json'
        req = urllib.request.Request(self.base + call, data=data, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=3) as r:
                return json.loads(r.read().decode('utf-8', 'replace').replace('\0', ''))
        except Exception:
            return None

    def no_answer(self, call):
        self.fail(f'{self.ip} did not answer ({call})')

    def page(self, index, size=8):
        """One page of the current level; None when the player did not answer."""
        p = self.get(f'netusb/getListInfo?input={self.input}&index={index}&size={size}')
        return p if isinstance(p, dict) and 'max_line' in p else None

    def control(self, kind, index=None):
        """setListControl; its response_code, or None without an answer."""
        call = f'netusb/setListControl?list_id=main&type={kind}' + (f'&index={index}' if index is not None else '')
        p = self.get(call)
        return p.get('response_code') if isinstance(p, dict) else None

    def to_top(self):
        """Returns to the top of the menu; return at the top is harmless."""
        for _ in range(10):
            p = self.get(f'netusb/getListInfo?input={self.input}&index=0&size=8')
            layer = p.get('menu_layer') if isinstance(p, dict) else None
            if layer is None:
                self.no_answer('getListInfo')
            if layer == 0:
                return
            self.control('return')
        self.fail(f'could not reach the top of the {self.label} menu')

    def find(self, name, hint=-1):
        """Row index of name in the current level: the hint when that row still has
        the name, else a search by name 8 rows at a time; None when absent."""
        if hint >= 0:
            p = self.page(hint // 8 * 8)
            rows = (p or {}).get('list_info') or []
            if hint % 8 < len(rows) and rows[hint % 8].get('text') == name:
                return hint
        index, total = 0, 1
        while index < total:
            p = self.page(index)
            if p is None:
                self.no_answer('getListInfo')
            total = p['max_line']
            for k, row in enumerate(p.get('list_info') or []):
                if row.get('text') == name:
                    return index + k
            index += 8
        return None

    def walk(self, path, hints=()):
        """Selects each segment of path in turn from the top; returns the walked path."""
        walked = ''
        for s, name in enumerate(segments(path)):
            found = self.find(name, hints[s] if s < len(hints) else -1)
            if found is None:
                self.fail(f'"{name}" not found in {walked or "the server list"}')
            code = self.control('select', found)
            if code != 0:
                self.fail(f'could not open "{name}" (code {"no answer" if code is None else code})')
            walked = f'{walked}/{name}' if walked else name
        return walked
