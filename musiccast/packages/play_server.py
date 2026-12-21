#!/usr/bin/env python3
"""MusicCast Server Play.

Plays a media server path (DLNA) on a player through its own Server input, so the
whole playlist becomes the device's queue. Walks the player's Server menu by
name (yxc_menu): to the top, then each path segment is searched 8 rows at a
time and selected, then plays from the first track. Whether the player starts
is checked by the caller.

Usage: python3 play_server.py <ip> <path_b64>
  path: "<server name>/<menu name>/.../<playlist>", the menu names as the
        player shows them, e.g. "NAS (minidlnad)/Music/Playlists/x"
Output: {"sent":true} | {"ok":false,"reason":"..."}
"""
import sys

from yxc_menu import Menu, b64_arg, emit


def fail(reason):
    emit({'ok': False, 'reason': reason})


def main():
    ip = sys.argv[1] if len(sys.argv) > 1 else ''
    path = b64_arg(sys.argv, 2)
    if ip in ('', 'unknown'):
        fail('no address for the master')
    if path == '':
        fail('empty Server path')

    menu = Menu(ip, 'server', fail)
    answer = menu.get('main/setInput?input=server')
    code = answer.get('response_code') if isinstance(answer, dict) else None
    if code is None:
        menu.no_answer('setInput')
    if code != 0:
        fail(f'the player refused its Server input (code {code})')

    menu.to_top()
    walked = menu.walk(path)

    code = menu.control('play', 0)
    if code != 0:
        fail(f'"{walked}" did not start (code {"no answer" if code is None else code})')
    emit({'sent': True})


main()
