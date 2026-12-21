#!/usr/bin/env python3
"""MusicCast Playing Server Folder.

Rebuilds the Server menu path of what a player plays: checks that the player is on
its Server input, then reads each folder name while returning up to the top (YXC
netusb getListInfo and setListControl return), then walks back down to the folder.
Playback continues; a failed walk back leaves the menu wherever it stopped and does
not fail the read. The current folder is taken to be where the track was picked: a
menu browsed on since gives that folder instead, unnoticed.

Usage: python3 get_playing_server.py <ip>
Output: {"ok":true,"path":"<server>/<menu names>","track":"..."}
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
    menu = Menu(ip, 'server', fail)

    play = menu.get('netusb/getPlayInfo')
    if not isinstance(play, dict):
        menu.no_answer('getPlayInfo')
    if play.get('input') != 'server':
        fail('the master is not playing from a media server')
    track = play.get('track', '')

    first = menu.page(0)
    if first is None:
        menu.no_answer('getListInfo')
    if first.get('menu_layer', 0) < 2:
        fail('the Server menu is not inside a folder')

    names = []
    for _ in range(12):
        p = menu.page(0)
        if p is None:
            menu.no_answer('getListInfo')
        if p.get('menu_layer', 0) == 0:
            break
        names.append(p.get('menu_name', ''))
        menu.control('return')
    else:
        fail('could not reach the top of the Server menu')

    path = '/'.join(reversed(names))

    # Best effort: back down to the folder, so the menu is where it was found and a later
    # pick from a Media page still showing that folder plays from it.
    def stop_restore(reason):
        raise RuntimeError(reason)
    try:
        Menu(ip, 'server', stop_restore).walk(path)
    except RuntimeError:
        pass

    emit({'ok': True, 'path': path, 'track': track})


main()
