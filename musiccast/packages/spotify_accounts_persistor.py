# ----------------------------------------------------------------
# spotify_accounts_persistor.py
# Read/Write the person -> Spotify account mapping: data/spotify_accounts.csv
# ----------------------------------------------------------------
#
# File: one line per mapped person, "<person>=<account>", no header.
#   person   entity_id of a person, e.g. person.alice
#   account  entity_id of a media_player of HA's Spotify integration
# The first line's account is the default account: it plays library entries saved without
# an owner, and saves and browses for persons without a line. A missing or empty file is
# an empty mapping (the first Spotify account is then the default).
#
# Usage:
#   read                                       print {"accounts": {person: account, ...},
#                                                     "default": account, "default_person": person}
#   add          <person-b64> <account-b64>    append a line
#   set          <person-b64> <account-b64>    change a line's account
#   remove       <person-b64>                  delete a line
#   set_default  <person-b64>                  move the person's line to the top
#
# Values arrive base64-encoded so spaces and non-ASCII names survive the command line.
#
# Every refusal exits 1 with a message on stderr and leaves the file unchanged:
#   - a person not shaped person.<id>
#   - a blank account
#   - add of a person already mapped; set, remove or set_default of a person not mapped
#
# Writes are atomic: the new file goes to a temp file beside the target and is moved into
# place with os.replace, so a failure mid-write leaves the old file intact.

import base64
import json
import os
import re
import sys
import tempfile

PATH = "/config/packages/musiccast/data/spotify_accounts.csv"
PERSON_SHAPE = re.compile(r"person\.[a-z0-9_]+")


def fail(message):
    print(f"Error: {message}", file=sys.stderr)
    sys.exit(1)


def load():
    if not os.path.exists(PATH):
        return []
    rows = []
    with open(PATH, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if "=" not in line:
                continue
            person, account = line.split("=", 1)
            rows.append({"person": person.strip(), "account": account.strip()})
    return rows


def save(rows):
    content = "".join(f"{r['person']}={r['account']}\n" for r in rows)
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(PATH), prefix=".spotify_accounts.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(content)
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
        rows = load()
        print(json.dumps({"accounts": {r["person"]: r["account"] for r in rows},
                          "default": rows[0]["account"] if rows else "",
                          "default_person": rows[0]["person"] if rows else ""},
                         ensure_ascii=False, separators=(",", ":")))
        return

    if op not in ("add", "set", "remove", "set_default"):
        fail(f"unknown op \"{op}\"; use read, add, set, remove or set_default")

    person = decode(args, 0, op, "person")
    if not PERSON_SHAPE.fullmatch(person):
        fail(f"\"{person}\" is not shaped person.<id>")

    rows = load()
    row = next((r for r in rows if r["person"] == person), None)

    if op == "add":
        account = decode(args, 1, op, "account").strip()
        if not account:
            fail(f"{person} needs an account")
        if row:
            fail(f"{person} is already mapped to \"{row['account']}\"")
        rows.append({"person": person, "account": account})
    else:
        if not row:
            fail(f"{person} is not mapped")
        if op == "set":
            account = decode(args, 1, op, "account").strip()
            if not account:
                fail(f"{person} needs an account")
            row["account"] = account
        elif op == "remove":
            rows.remove(row)
        else:
            rows.remove(row)
            rows.insert(0, row)

    save(rows)


main()
