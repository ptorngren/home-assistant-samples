# ----------------------------------------------------------------
# randomization_persistor.py
# Read/write MusicCast randomization state: data/presets_<scenario>.csv,
# one "source_key,state" line per source.
#
#   read  <scenario>                 -> JSON object {"source_key": "state", ...}, {} if no file
#   write <scenario> <base64 csv>    -> file content replaced by the decoded CSV plus a newline,
#                                       lines sorted: favorites (preset:N) first in slot order,
#                                       then the other keys alphabetically, ignoring case
#
# The CSV arrives base64-encoded so quotes, backslashes and commas in Server keys survive
# the shell_command argument split.
# ----------------------------------------------------------------

import base64, json, os, sys, tempfile

base_dir = "/config/packages/musiccast/data"

op = sys.argv[1] if len(sys.argv) > 1 else ""
scenario = sys.argv[2] if len(sys.argv) > 2 else ""
path = os.path.join(base_dir, f"presets_{scenario}.csv")

if op == "write":
    content = base64.b64decode(sys.argv[3] if len(sys.argv) > 3 else "").decode("utf-8")

    def line_order(line):
        key = line.rpartition(",")[0]
        slot = key[len("preset:"):]
        if key.startswith("preset:") and slot.isascii() and slot.isdigit():
            return (0, int(slot), "")
        return (1, 0, key.lower())

    if content:
        content = "\n".join(sorted(content.split("\n"), key=line_order))
    # Atomic: written to a temp file beside the target and moved into place with
    # os.replace, so a failure mid-write leaves the old file intact.
    os.makedirs(base_dir, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=base_dir, prefix=".presets.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(content + "\n")
        os.replace(tmp, path)
    except Exception:
        os.unlink(tmp)
        raise

elif op == "read":
    if not os.path.exists(path):
        print("{}")
        sys.exit(0)
    with open(path, encoding="utf-8", newline="") as f:
        lines = f.read().split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    pairs = []
    for line in lines:
        # source_key,state - split at the last comma: a Server key may contain commas,
        # a state code never does. Lines without a comma are skipped.
        src, sep, state = line.rpartition(",")
        if not sep:
            continue
        # A bare slot number is a favorite: key it as preset:N
        key = "preset:" + src if src.isascii() and src.isdigit() else src
        # Pairs are written one by one so the file's order and any repeated keys pass through
        pairs.append(json.dumps(key, ensure_ascii=False) + ":" + json.dumps(state, ensure_ascii=False))
    sys.stdout.write("{" + ",".join(pairs) + "}")

else:
    print(f"Usage: {sys.argv[0]} {{read|write}} <scenario> [base64 content]")
    sys.exit(1)
