#!/usr/bin/env python3
"""MusicCast Walk Server Menu.

Moves a player's Server menu to a folder by name, from the top (YXC netusb
getListInfo and setListControl). Playback is not touched.

Usage: python3 walk_server.py <ip> <path_b64>      path: "<server>/<menu names>"
Output: {"ok":true,"path":"...","depth":N} | {"ok":false,"reason":"..."}
"""
import sys

from yxc_menu import Menu, b64_arg, emit, segments


def fail(reason):
    emit({'ok': False, 'reason': reason})


def main():
    ip = sys.argv[1] if len(sys.argv) > 1 else ''
    path = b64_arg(sys.argv, 2)
    if ip in ('', 'unknown'):
        fail('no address for the master')
    if not segments(path):
        fail('no path given')
    menu = Menu(ip, 'server', fail)
    menu.to_top()
    walked = menu.walk(path)
    emit({'ok': True, 'path': walked, 'depth': len(segments(walked))})


main()
