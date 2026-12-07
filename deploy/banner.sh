#!/bin/bash
# ribbeans banner — what the agent sees on every interactive shell.
#
# Hooked from /home/ribbeansagent/.bashrc; deploy/inside-vm.sh installs this
# file as /usr/local/bin/ribbeans-banner. It reports the machine's health,
# then says how to start the agent. RIBBEANS_BANNER=0 silences it for one
# shell only: the installer's landing shell, which opens right under its
# report.
#
# Example — a healthy machine:
#
#   ribbeans · vps3906389
#     disk   31% used · 25G free
#     mem    620M of 2.0G
#     swap   0 of 2.0G
#     load   0.05 on 1 cpu
#     app    up · 5 services · 0 failed
#     site   200 · https://example.com
#
#   The agent is one command away: type pi
#
# Example — a machine in trouble (the wrong values print yellow or red, and
# so does the name line):
#
#   ribbeans · vps3906389
#     disk   91% used · 3G free
#     mem    1.9G of 2.0G
#     swap   1.9G of 2.0G
#     load   0.10 on 1 cpu
#     app    DOWN granian · 1 failed
#     site   000 · no answer (https://example.com)
#
#   The agent is one command away: type pi

# ── Gate: interactive shells only ─────────────────────────────────────────
# `su ribbeansagent`, `su - ribbeansagent` and SSH all qualify. A script or
# `sudo -u ribbeansagent bash -c …` gets no output and cannot be slowed down.
# The gate lives in a function so the file also behaves when run directly
# (a top-level `return` would error there). Run directly, it always shows
# the banner; sourced, only for interactive shells.
# "yes" when this file is sourced: BASH_SOURCE[0] then differs from $0
# (when the file is executed, the two are the same path).
__ribbeans_banner_sourced=
[ "${BASH_SOURCE[0]:-}" = "$0" ] || __ribbeans_banner_sourced=yes

__ribbeans_banner() {
  # ── Colors: only on a terminal ──────────────────────────────────────────
  # red = act now, yellow = worth a look, grn = everything is fine.
  local red='' grn='' yel='' end=''
  if [ -t 1 ]; then
    red=$'\033[1;31m' grn=$'\033[1;32m' yel=$'\033[1;33m' end=$'\033[0m'
  fi
  local bad=0 rows='' v down='' u code=000 origin host load cpus

  # ── row: add one labelled line ──────────────────────────────────────────
  # Every probe below produces "<level> <label> <text>": level 0 is plain,
  # 1 yellow, 2 red. Anything above 0 turns the name line red.
  row() {
    local text=$3 pad
    case "${1:-0}" in
      1) text="${yel}$text${end}"; bad=1 ;;
      2) text="${red}$text${end}"; bad=1 ;;
    esac
    printf -v pad '%-6s' "$2"
    rows+="  ${pad} ${text}"$'\n'
  }

  # ── Disk: / used and free ───────────────────────────────────────────────
  # Yellow at 70 %, red at 85 %: app, database, backups and logs share /.
  v=$(df -P / | awk 'NR==2{
    u=$5+0
    printf "%d|%d%% used · %.0fG free", (u>=85?2:(u>=70?1:0)), u, $4/1048576
  }')
  [ -n "$v" ] && row "${v%%|*}" disk "${v#*|}"

  # ── Memory: used of total ───────────────────────────────────────────────
  # Red when under 10 % of the total is still available (OOM kills the app).
  v=$(awk '/^MemTotal/{t=$2} /^MemAvailable/{a=$2} END{
    if (t>0) printf "%d|%.0fM of %.1fG", (a<t/10?2:0), (t-a)/1024, t/1048576
  }' /proc/meminfo)
  [ -n "$v" ] && row "${v%%|*}" mem "${v#*|}"

  # ── Swap: used of total ─────────────────────────────────────────────────
  # "none" when absent, "0 of 2.0G" when unused. Yellow once in use, red
  # above a quarter: the swapfile is a safety net, not memory.
  # /proc/swaps columns: Filename, Type, Size, Used, Priority (kB).
  v=$(awk 'NR>1{t+=$3; u+=$4} END{
    if (t==0) printf "0|none"
    else if (u==0) printf "0|0 of %.1fG", t/1048576
    else printf "%d|%.0fM of %.1fG", (u>t/4?2:1), u/1024, t/1048576
  }' /proc/swaps)
  [ -n "$v" ] && row "${v%%|*}" swap "${v#*|}"

  # ── Load: 1-minute average on the CPU count ─────────────────────────────
  # Red above 1.5 per CPU. With one vCPU a sustained load over 1 saturates it.
  load=$(awk '{print $1}' /proc/loadavg 2>/dev/null)
  cpus=$(getconf _NPROCESSORS_ONLN 2>/dev/null || echo 1)
  v=$(awk -v l="${load:-0}" -v c="$cpus" 'BEGIN{
    printf "%d|%s on %d cpu", (l>1.5*c?2:0), l, c
  }')
  row "${v%%|*}" load "${v#*|}"

  # ── Services: the app's units, plus any failed unit ─────────────────────
  # "up · 5 services · 0 failed" when all is well; otherwise what is down.
  for u in ribbeans_granian ribbeans_huey caddy postgresql redis-server; do
    if [ "$(systemctl is-active "$u" 2>/dev/null)" != active ]; then
      down="$down${down:+ }${u#ribbeans_}"
    fi
  done
  # `|| true`: a zero count or a dead site must not trip a shell's set -e.
  v=$(systemctl --failed --no-legend --plain 2>/dev/null | grep -c . || true)
  if [ -z "$down" ] && [ "${v:-0}" -eq 0 ]; then
    row 0 app "up · 5 services · 0 failed"
  else
    row 2 app "DOWN ${down:-none} · ${v:-?} failed"
  fi

  # ── Site: the origin over loopback ──────────────────────────────────────
  # The installed BASE_URLS host pinned to this machine's :443 — an origin
  # port is the operator's forward, not caddy's. Proves the stack serves,
  # not just that processes exist. -k: a loopback origin's certificate is
  # from the machine's own CA. 2xx and 3xx are fine; 000 means no answer.
  if [ -r /etc/credentials/ribbeans/.env.vm ]; then
    origin=$(awk -F= '/^BASE_URLS/{
      gsub(/"/,"",$2); print $2; exit
    }' /etc/credentials/ribbeans/.env.vm)
    origin=${origin%%[, ]*}
    host=${origin#*://}
    host=${host%%:*}
    code=$(curl -sk -o /dev/null -m 3 -w '%{http_code}' \
      --resolve "$host:443:127.0.0.1" "https://$host/" 2>/dev/null || true)
  fi
  if [ "${code:-000}" -ge 200 ] && [ "${code:-000}" -le 399 ]; then
    row 0 site "$code · https://${host:-?}"
  else
    row 2 site "${code:-000} · no answer (https://${host:-?})"
  fi

  # ── Print: name line, the rows, a blank line, then the agent line ───────
  # No credential check: the command line stays static and cheap.
  local name_color
  [ "$bad" = 0 ] && name_color=$grn || name_color=$red
  printf '\n%sribbeans%s · %s\n%s\n' \
    "$name_color" "$end" "$(hostname 2>/dev/null || echo this-machine)" "$rows"
  printf '%sThe agent is one command away: type pi%s\n\n' "$yel" "$end"
}
__ribbeans_banner_guarded() {
  case $- in
    *i*) ;;
    *) [ -n "$__ribbeans_banner_sourced" ] && return ;;
  esac
  if [ "${RIBBEANS_BANNER:-1}" = 0 ]; then unset RIBBEANS_BANNER; return; fi
  __ribbeans_banner
}
# ── Cleanup ───────────────────────────────────────────────────────────────
# This file is sourced into the agent's own shell, so without the unsets the
# two helpers would stay defined there for the rest of the session.
# __ribbeans_banner_guarded runs first; the unsets then remove it and the
# function it called, leaving the shell exactly as the user had it.
__ribbeans_banner_guarded
unset -f __ribbeans_banner_guarded __ribbeans_banner row
unset __ribbeans_banner_sourced
