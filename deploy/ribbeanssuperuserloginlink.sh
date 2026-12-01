#!/bin/sh
# ribbeanssuperuserloginlink — the operator's PATH entry for the first
# superuser's login link: pure delegation to ./run
# ribbeanssuperuserloginlink (ops/superuserloginlink.py).
[ -f /srv/ribbeans/main/run ] || { echo "no /srv/ribbeans/main (provision the VM first)" >&2; exit 1; }
exec /srv/ribbeans/main/run ribbeanssuperuserloginlink "$@"
