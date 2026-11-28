#!/usr/bin/env bash
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
py=${OBSD_PYTHON:-${PYTHON:-}}
if [ -z "$py" ]; then
	for cand in python3.14 python3.13 python3.12 python3.11 /opt/homebrew/bin/python3.13 /opt/homebrew/bin/python3.12 /opt/homebrew/bin/python3.11 python3; do
		if command -v "$cand" >/dev/null 2>&1; then
			py=$(command -v "$cand")
			break
		fi
	done
fi
bash "$here/audit_tree_layout.sh"
bash "$here/audit_make_hierarchy.sh"
bash "$here/audit_matrix_seams.sh"
bash "$here/audit_vendor_clean.sh"
"$py" -I "$here/audit_extra_ports.py"
printf 'all obsd-ports audits: PASS\n'
