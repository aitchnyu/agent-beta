#!/bin/sh
# ribbeanssetup — the operator's PATH entry for the post-provision setup:
# pure delegation to ./run ribbeanssetup (ops/setup.py).
[ -f /srv/ribbeans/main/run ] || { echo "no /srv/ribbeans/main (provision the VM first)" >&2; exit 1; }
exec /srv/ribbeans/main/run ribbeanssetup "$@"
