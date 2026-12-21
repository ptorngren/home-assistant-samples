#!/usr/bin/env python3
"""MusicCast Recent Entry.

Reads the top entry of a player's recently played list (YXC
netusb/getRecentInfo), read-only.

Usage: python3 get_recent_netradio.py <ip>
Output: {"ok":true,"input":"...","text":"...","albumart_url":"..."}
      | {"ok":false,"reason":"..."}
"""
import sys

from yxc_menu import Menu, emit


def fail(reason):
    emit({'ok': False, 'reason': reason})


def main():
    ip = sys.argv[1] if len(sys.argv) > 1 else ''
    if ip in ('', 'unknown'):
        fail('no address for the master')
    menu = Menu(ip, 'net_radio', fail, 'Net Radio')
    answer = menu.get('netusb/getRecentInfo')
    if not isinstance(answer, dict):
        menu.no_answer('getRecentInfo')
    recent = answer.get('recent_info') or []
    if not recent:
        fail('the recently played list is empty')
    top = recent[0]
    emit({'ok': True, 'input': top.get('input', ''), 'text': top.get('text', ''),
          'albumart_url': top.get('albumart_url', '')})


main()
