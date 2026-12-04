#!/bin/bash
# Thin wrapper so the gcode_shell_command extension only has to start bash.
# All arguments are passed straight to resonance_check.py.
exec python3 "$(dirname "$(readlink -f "$0")")/resonance_check.py" "$@"
