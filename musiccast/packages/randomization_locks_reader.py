# ================================================================
# MusicCast Randomization Locks Reader
# ================================================================
# Reads every presets_*.csv ("source_key,state" lines) for all scenarios. A bare slot number
# is read as the typed key preset:N.
#
# Output: JSON {"locks": {scenario: source_key}, "states": {scenario: {source_key: code}}}
#   locks  — the locked source per scenario; scenarios without a lock are left out
#   states — every stored code per scenario (locked, excluded and included; normal is not stored)
# Used by: sensor.musiccast_randomization_locks (command_line sensor)

import glob
import json
import os

# code_locked in mixer.yaml's RANDOMIZATION STATE CONSTANTS — keep in sync
CODE_LOCKED = 'L'

locks = {}
states = {}
for f in sorted(glob.glob('/config/packages/musiccast/data/presets_*.csv')):
    scenario = os.path.basename(f).replace('presets_', '').replace('.csv', '')
    codes = {}
    try:
        for line in open(f):
            # Split at the last comma: a Server key may contain commas, a code never does.
            parts = [p.strip() for p in line.strip().rsplit(',', 1)]
            if len(parts) != 2 or not parts[0]:
                continue
            key = 'preset:' + parts[0] if parts[0].isdigit() else parts[0]
            codes[key] = parts[1]
            if parts[1] == CODE_LOCKED and scenario not in locks:
                locks[scenario] = key
    except Exception:
        pass
    states[scenario] = codes
print(json.dumps({'locks': locks, 'states': states}, separators=(',', ':')))
