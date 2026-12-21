# ----------------------------------------------------------------
# scenario_persistor.py
# Helper script to Read/Write MusicCast scenarios: member volumes
# (scenario_<name>.csv) and scenario metadata (scenarios.json)
# ----------------------------------------------------------------
import base64, json, os, re, sys, tempfile, unicodedata

args = sys.argv[1:] + [""] * 4
ACTION = args[0]
SCENARIO = args[1]
CONTENT = args[2]

# Path configuration
BASE_DIR = "/config/packages/musiccast/data"
FILE_PATH = f"{BASE_DIR}/scenario_{SCENARIO}.csv"
META_FILE = f"{BASE_DIR}/scenarios.json"

# Default volume for newly added players (HA scale 0.0–1.0)
DEFAULT_VOLUME = "0.25"

# Ensure directory exists
os.makedirs(BASE_DIR, exist_ok=True)


def b64(text):
    # Decoded free-text argument; trailing newlines dropped.
    return base64.b64decode(text).decode().rstrip("\n")


# Atomic. The text is written to a temp file beside the target and moved into place
# with os.replace. Writing straight into open(path,'w') truncates the file first, so
# anything that raises mid-write (an unencodable value, a full disk) leaves the file
# cut off at that point.
def atomic_write(path, text, prefix):
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=prefix, suffix=".tmp")
    try:
        with os.fdopen(fd, "w") as f:
            f.write(text)
        os.replace(tmp, path)
    except Exception:
        os.unlink(tmp)
        raise


# ----------------------------------------------------------------
# scenarios.json — the one place that reads and writes the metadata file
# ----------------------------------------------------------------
# Every mutation goes through here so the two properties below hold for all of
# them rather than for whichever branch was written most carefully.
#
#   Atomic. The JSON is serialised to a string first and written with
#   atomic_write. A file cut off mid-dump would be invalid JSON, and every
#   scenario would disappear from the dashboard.
#
#   Loud about a file it cannot read. A missing file is a legitimate first run
#   and starts an empty document; a file that exists but does not parse aborts
#   and changes nothing. Treating the second case as "start over" turns one
#   unreadable file into an erased one.
#
# Usage: meta_write(<op>, <scenario_id>, [args…])
#   create <id> <name> <icon>   add or replace an entry
#   delete <id>                 remove an entry
#   set    <id> <field=value>   update one field of an existing entry
#   move   <id> earlier|later   swap an entry with its neighbour; at either end it
#                               wraps to the other end. Entry order is tile order.
#
# Values are passed as separate arguments rather than assembled into JSON text,
# so a quote or a brace in a scenario name cannot corrupt the document.
def meta_write(op, sid, value=None, value2=None):
    path = META_FILE

    if os.path.exists(path):
        try:
            with open(path) as f:
                data = json.load(f)
        except Exception as e:
            print(f"Error: {path} exists but does not parse ({e}); refusing to overwrite it",
                  file=sys.stderr)
            sys.exit(1)
    else:
        data = {"scenarios": {}}

    scenarios = data.setdefault("scenarios", {})

    if op == "create":
        scenarios[sid] = {"name": value, "icon": value2}
    elif op == "delete":
        scenarios.pop(sid, None)
    elif op == "set":
        field, _, new = value.partition("=")
        if sid in scenarios:
            scenarios[sid][field] = new
    elif op == "move":
        keys = list(scenarios)
        if sid in keys:
            i = keys.index(sid)
            last = len(keys) - 1
            if value == "earlier" and i == 0:
                keys.append(keys.pop(0))
            elif value == "later" and i == last:
                keys.insert(0, keys.pop())
            else:
                j = i - 1 if value == "earlier" else i + 1
                keys[i], keys[j] = keys[j], keys[i]
            data["scenarios"] = {k: scenarios[k] for k in keys}
    else:
        print(f"Error: unknown op {op}", file=sys.stderr)
        sys.exit(1)

    # Serialise first: a failure here must not have touched the file yet.
    payload = json.dumps(data, ensure_ascii=False, indent=2)
    atomic_write(path, payload, ".scenarios.")


def csv_pairs(path):
    # Lines of exactly two ':'-separated fields (player:volume), in file order.
    with open(path, newline="") as f:
        return [fields for fields in (line.split(":") for line in f.read().split("\n"))
                if len(fields) == 2]


if ACTION == "write":
    # Write content to file.
    # TODO: Security hardening - pass data via stdin instead of command-line argument
    #       to safely handle special characters (quotes, etc.) in data
    #       See: packages/triangulation/bt_fingerprints_persistor.py for safer pattern
    atomic_write(FILE_PATH, CONTENT + "\n", ".scenario.")

elif ACTION == "read":
    if os.path.isfile(FILE_PATH):
        # "key":value, value written raw
        sys.stdout.write("{" + ",".join(f'"{k}":{v}' for k, v in csv_pairs(FILE_PATH)) + "}")
    else:
        print("{}")

elif ACTION == "players":
    # Return ordered JSON array of player entity IDs (first line = master)
    if os.path.isfile(FILE_PATH):
        sys.stdout.write("[" + ",".join(f'"{k}"' for k, _ in csv_pairs(FILE_PATH)) + "]")
    else:
        print("[]")

elif ACTION == "create":
    # create <name-b64> <icon-b64> <master_entity>
    # Derives scenario_id from display name, creates CSV + updates scenarios.json
    NAME = b64(args[1])
    ICON = b64(args[2])
    MASTER = args[3]

    # Generate scenario_id: strip diacritics, lowercase, spaces and hyphens to
    # underscores, keep only a-z0-9_, trim leading/trailing underscores
    normalized = unicodedata.normalize('NFD', NAME)
    ascii_name = ''.join(c for c in normalized if unicodedata.category(c) != 'Mn')
    with_underscores = re.sub(r'[\s\-]+', '_', ascii_name.lower())
    SCENARIO_ID = re.sub(r'[^a-z0-9_]', '', with_underscores).strip('_')

    # Refuse what cannot make a usable scenario, before anything is written. A blank
    # name derives a blank id, which writes a "" key and a file literally called
    # scenario_.csv; a blank master writes a CSV whose first line is ":0.25", giving a
    # scenario nothing can play. Both are reachable from the editor, which passes its
    # fields through untouched, and both leave junk that has to be cleared by hand.
    # The name is checked through the derived id, so a name of only punctuation — which
    # survives the field but derives to nothing — is caught with the empty one.
    if not SCENARIO_ID:
        print(f"Error: scenario name '{NAME}' gives no usable id; not created", file=sys.stderr)
        sys.exit(1)
    if not MASTER:
        print(f"Error: scenario '{NAME}' needs a master player; not created", file=sys.stderr)
        sys.exit(1)

    # Metadata first, because meta_write is the step that can refuse: it aborts on a
    # metadata file it cannot read. Ordered this way, that refusal leaves nothing at
    # all; the other way round it would leave an orphan CSV, which sensor.
    # musiccast_scenarios picks up by globbing scenario_*.csv and reports as a
    # scenario the dashboard cannot show — the tiles are built from scenarios.json.
    meta_write("create", SCENARIO_ID, NAME, ICON)

    # Create CSV with the master at DEFAULT_VOLUME if it does not already exist
    CSV_PATH = f"{BASE_DIR}/scenario_{SCENARIO_ID}.csv"
    if not os.path.isfile(CSV_PATH):
        atomic_write(CSV_PATH, f"{MASTER}:{DEFAULT_VOLUME}\n", ".scenario.")

    print(SCENARIO_ID)

elif ACTION == "set_master":
    # set_master <scenario_id> <new_master_entity>
    # Reorders CSV: new master first, old members follow in original order.
    # If new master was already a member, it is removed from that position.
    # If new master is not in the CSV at all, it is added with DEFAULT_VOLUME.
    SCENARIO_ID = args[1]
    NEW_MASTER = args[2]

    # The same refusal as create and rename, and the one that matters most: this is the
    # only write path that damages an *existing* scenario. An empty master writes a first
    # line of ":0.25" and demotes the real master to a member, leaving a scenario that
    # cannot play. The editor validates before calling, but these guards exist for the
    # callers this script does not own.
    if not NEW_MASTER:
        print(f"Error: scenario '{SCENARIO_ID}' cannot be given an empty master", file=sys.stderr)
        sys.exit(1)

    path, new_master, default_vol = f"{BASE_DIR}/scenario_{SCENARIO_ID}.csv", NEW_MASTER, DEFAULT_VOLUME
    try:
        lines = [l.strip() for l in open(path) if l.strip()]
        master_line = next((l for l in lines if l.split(':')[0] == new_master), new_master + ':' + default_vol)
        others = [l for l in lines if l.split(':')[0] != new_master]
        atomic_write(path, '\n'.join([master_line] + others) + '\n', ".scenario.")
    except Exception as e:
        print(f'Error: {e}', file=sys.stderr)
        sys.exit(1)

elif ACTION == "delete":
    # delete <scenario_id>
    # Removes CSV file and entry from scenarios.json
    SCENARIO_ID = args[1]

    # Metadata first, as in create, and for the same reason: meta_write is the step
    # that can refuse. Removing the CSV first would destroy the group and volumes and
    # then abort on an unreadable metadata file, losing the scenario's contents while
    # leaving its entry behind.
    meta_write("delete", SCENARIO_ID)

    try:
        os.remove(f"{BASE_DIR}/scenario_{SCENARIO_ID}.csv")
    except FileNotFoundError:
        pass

elif ACTION == "rename":
    # rename <scenario_id> <new_name-b64>
    # Updates display name in scenarios.json; ID and CSV file are unchanged
    SCENARIO_ID = args[1]
    NEW_NAME = b64(args[2])

    # Same refusal as create: a blank name leaves a tile with nothing written on it.
    # set_icon has no equivalent guard on purpose — a blank icon falls back to the
    # dashboard's default and the scenario still works, so it is a cosmetic choice
    # rather than an unusable state.
    if not NEW_NAME:
        print(f"Error: scenario '{SCENARIO_ID}' cannot be renamed to an empty name", file=sys.stderr)
        sys.exit(1)

    meta_write("set", SCENARIO_ID, f"name={NEW_NAME}")

elif ACTION == "set_icon":
    # set_icon <scenario_id> <new_icon-b64>
    # Updates icon field in scenarios.json; ID and CSV file are unchanged
    SCENARIO_ID = args[1]
    NEW_ICON = b64(args[2])

    meta_write("set", SCENARIO_ID, f"icon={NEW_ICON}")

elif ACTION == "move":
    # move <scenario_id> earlier|later
    # Changes the scenario's position in scenarios.json, which sets the tile order
    SCENARIO_ID = args[1]
    DIRECTION = args[2]

    if DIRECTION != "earlier" and DIRECTION != "later":
        print(f"Error: move direction must be 'earlier' or 'later', got '{DIRECTION}'", file=sys.stderr)
        sys.exit(1)

    meta_write("move", SCENARIO_ID, DIRECTION)

else:
    print(f"Usage: {sys.argv[0]} {{read|write|players|create|delete|rename|set_icon|set_master|move}} <args>")
    sys.exit(1)
