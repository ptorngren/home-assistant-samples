#!/usr/bin/env python3
"""MusicCast Net Radio Play.

Plays a Net Radio station on a player through its own Net Radio input. A
station has no stable reference in the menu, so it is found again by the
player's search: to the top, into Radio, search the played name, then play the
result row whose logo (Airable thumbnail id) is the saved one. Station names
repeat (three different "Radio 105"), so no id match is a failure, never a
guess. Whether the player starts is checked by the caller.

Usage: python3 play_netradio.py <ip> <logo_id> <name_b64>
  name: the station name as playback reports it,
        e.g. "Radio 105 (Ħamrun/English)"
Output: {"sent":true} | {"ok":false,"reason":"..."}
"""
import sys
import time

from yxc_menu import Menu, b64_arg, emit


def fail(reason):
    emit({'ok': False, 'reason': reason})


def rows_ready(menu, seconds):
    """First page of the current level once it holds rows; None after seconds."""
    deadline = time.time() + seconds
    while True:
        p = menu.page(0)
        if p is not None and p['max_line'] > 0:
            return p
        if time.time() >= deadline:
            return None
        time.sleep(0.5)


def main():
    ip = sys.argv[1] if len(sys.argv) > 1 else ''
    logo = sys.argv[2] if len(sys.argv) > 2 else ''
    name = b64_arg(sys.argv, 3)
    if ip in ('', 'unknown'):
        fail('no address for the master')
    if not logo.isdigit() or name == '':
        fail('not a Net Radio key (netradio:<logo id>:<name>)')

    menu = Menu(ip, 'net_radio', fail, 'Net Radio')
    answer = menu.get('main/setInput?input=net_radio')
    code = answer.get('response_code') if isinstance(answer, dict) else None
    if code is None:
        menu.no_answer('setInput')
    if code != 0:
        fail(f'the player refused its Net Radio input (code {code})')

    # Right after power-on or an input change the top level reads empty for a while.
    if rows_ready(menu, 10) is None:
        fail('the Net Radio menu stayed empty')
    menu.to_top()
    menu.walk('Radio')

    search_row = menu.find('Search')
    if search_row is None:
        fail('"Search" not found in Radio')
    answer = menu.get('netusb/setSearchString',
                      {'list_id': 'main', 'string': name, 'index': search_row})
    code = answer.get('response_code') if isinstance(answer, dict) else None
    if code != 0:
        fail(f'the search was refused (code {"no answer" if code is None else code})')

    first = rows_ready(menu, 10)
    if first is None:
        fail(f'no search results for "{name}"')
    suffix = f'/{logo}.png'
    index, total, page = 0, first['max_line'], first
    while index < total:
        if page is None:
            page = menu.page(index)
            if page is None:
                menu.no_answer('getListInfo')
        for k, row in enumerate(page.get('list_info') or []):
            if (row.get('thumbnail') or '').endswith(suffix):
                code = menu.control('play', index + k)
                if code != 0:
                    fail(f'"{name}" did not start (code {"no answer" if code is None else code})')
                emit({'sent': True})
        index += 8
        page = None
    fail(f'"{name}" not among the search results (logo {logo})')


main()
