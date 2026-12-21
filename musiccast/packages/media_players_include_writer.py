# Regenerate media_players.include from media_players.csv minus media_players.exclude
# Usage: media_players_include_writer.py <csv_path> <include_path>
# Exit codes: 0 written, 1 no players left after exclusions, 2 CSV not found
import datetime
import sys
csv_path = sys.argv[1]
incl_path = sys.argv[2]
excl_path = '/config/packages/musiccast/data/media_players.exclude'
try:
    excluded = set(l.strip() for l in open(excl_path) if l.strip() and not l.startswith('#'))
except FileNotFoundError:
    excluded = set()
try:
    seen = set()
    entities = []
    for line in open(csv_path):
        line = line.strip()
        if '=' in line:
            _, entity = line.split('=', 1)
            if entity not in seen:
                seen.add(entity)
                entities.append(entity)
except FileNotFoundError:
    print('CSV not found'); sys.exit(2)
# Sorted by entity_id (codepoint order), so two runs differ only where the input does
players = sorted(e for e in entities if e not in excluded)
if not players:
    print('No players left after exclusions — media_players.include not written'); sys.exit(1)
ts = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
with open(incl_path, 'w') as f:
    f.write('# MusicCast player list — single source of truth for the player group and automation triggers\n')
    f.write('# Written by media_players_include_writer.py, ' + ts + ' — edits are lost.\n')
    f.write('# NOTE: .include suffix (not .yaml) prevents HA package loader from treating this as a package definition\n')
    for entity in players:
        f.write('- ' + entity + '\n')
