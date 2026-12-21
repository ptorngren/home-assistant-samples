# ----------------------------------------------------------------
# library_persistor.py
# Read/Write the source library: data/library.csv, one row per source
# ----------------------------------------------------------------
#
# File: header row "key,label,account,randomize", then one row per source, in the order added.
#   key        typed source key, "<type>:<rest>", e.g. spotify:playlist:<id>
#   label      name shown on the dashboard, typed by the user
#   account    Spotify account (entity_id) that saved a spotify: key and plays it;
#              blank for other types and for rows written without one
#   randomize  blank: in every scenario's random pool unless a scenario excludes it;
#              X: excluded, only in scenarios that include it
# A missing file is an empty library; the header is written by the first add. A row
# without an account or randomize column reads as blank.
#
# Usage:
#   read                                   print {"items": [{key, label, account, randomize}, ...]}
#   add       <key-b64> <label-b64> [<account-b64>]   append a row
#   set_label <key-b64> <label-b64>        change the label
#   set_randomize <key-b64> <value-b64>    set randomize to X or blank
#   remove    <key-b64>                    delete the row (library.csv only)
#
# Key and value arrive base64-encoded so commas, quotes and spaces in labels and Server paths
# survive the command line. Python's csv module quotes them in the file.
#
# Every refusal exits 1 with a message on stderr and leaves the file unchanged:
#   - a key not shaped <type>:<rest>
#   - a blank label
#   - a randomize value other than X or blank
#   - add of a key already present; set_label, set_randomize or remove of a key not present
#
# Writes are atomic: the new file goes to a temp file beside the target and is moved into
# place with os.replace, so a failure mid-write leaves the old file intact.

import base64, csv, io, json, os, re, sys, tempfile

PATH = "/config/packages/musiccast/data/library.csv"
FIELDS = ["key", "label", "account", "randomize"]
RANDOMIZE_VALUES = ("X", "")
KEY_SHAPE = re.compile(r"[a-z][a-z0-9_]*:[^\r\n]+")


def fail(message):
    print(f"Error: {message}", file=sys.stderr)
    sys.exit(1)


def load():
    if not os.path.exists(PATH):
        return []
    with open(PATH, newline="", encoding="utf-8") as f:
        return [{k: row.get(k) or "" for k in FIELDS} for row in csv.DictReader(f)]


def save(rows):
    # Serialise first: a failure here must not have touched the file yet.
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=FIELDS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(PATH), prefix=".library.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(buf.getvalue())
        os.replace(tmp, PATH)
    except Exception:
        os.unlink(tmp)
        raise


def decode(args, i, op, name):
    if len(args) <= i:
        fail(f"{op} needs a {name}")
    try:
        return base64.b64decode(args[i]).decode("utf-8")
    except Exception as e:
        fail(f"{name} is not valid base64 UTF-8 ({e})")


def main():
    op = sys.argv[1] if len(sys.argv) > 1 else ""
    args = sys.argv[2:]

    if op == "read":
        print(json.dumps({"items": load()}, ensure_ascii=False, separators=(",", ":")))
        return

    if op not in ("add", "set_label", "set_randomize", "remove"):
        fail(f"unknown op \"{op}\"; use read, add, set_label, set_randomize or remove")

    key = decode(args, 0, op, "key")
    if not KEY_SHAPE.fullmatch(key):
        fail(f"key \"{key}\" is not shaped <type>:<rest>")

    rows = load()
    row = next((r for r in rows if r["key"] == key), None)

    if op == "add":
        label = decode(args, 1, op, "label")
        if not label.strip():
            fail(f"{key} needs a label")
        if row:
            existing = row["label"]
            fail(f"{key} is already in the library as \"{existing}\"")
        account = decode(args, 2, op, "account") if len(args) > 2 else ""
        rows.append({"key": key, "label": label, "account": account, "randomize": ""})
    else:
        if not row:
            fail(f"{key} is not in the library")
        if op == "set_label":
            label = decode(args, 1, op, "label")
            if not label.strip():
                fail(f"{key} needs a label")
            row["label"] = label
        elif op == "set_randomize":
            value = decode(args, 1, op, "randomize value")
            if value not in RANDOMIZE_VALUES:
                fail(f"randomize must be X or blank, not \"{value}\"")
            row["randomize"] = value
        elif op == "remove":
            rows.remove(row)

    save(rows)


main()
