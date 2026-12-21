# Toggle a player in/out of the exclude list (media_players.exclude)
# Usage: media_players_exclude_writer.py <entity_id>
import sys
entity = sys.argv[1]
path = "/config/packages/musiccast/data/media_players.exclude"
try:
    lines = [l.strip() for l in open(path) if l.strip() and not l.startswith("#")]
except FileNotFoundError:
    lines = []
if entity in lines:
    lines.remove(entity)
else:
    lines.append(entity)
with open(path, "w") as f:
    f.write("# MusicCast player exclusion list — players left out of the player list\n")
    f.write("# Written by media_players_exclude_writer.py\n")
    f.write("# Format: one media_player entity_id per line\n")
    f.write("# NOTE: .exclude suffix prevents HA package loader from treating this as a package definition\n")
    if lines:
        f.write("\n".join(lines) + "\n")
