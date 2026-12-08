#!/bin/bash
# inside-vm.sh — the WHOLE provisioner: runs AS ROOT inside a FRESH test
# VM or container (instance "ribbeans"), driven by ONE exec from ONE of two
# manufacturers (never by hand):
# - deploy/install.sh — the curl|bash entry: seeds from a published git
#   ref and exports BASE_URL.
# - ./localvm provision-full — default: seeds from the working tree;
#   --repo <url> runs that same installer for you.
#
# Build-only, two refusal guards:
# - the driver refuses an existing instance;
# - phase 0 refuses any VM where /srv/ribbeans already exists (any prior
#   provision, complete or half-failed, leaves it behind).
#
# One linear function, phase-banner'd — read it top to bottom.
#
# Payload — THE manifest: install.sh ships exactly TWO files (the phase-10
# rm list below must match this block; no entry keeps a list of
# its own):
#   /tmp/inside-vm.sh       this script
#   /tmp/ribbeans-seed.tgz  the tracked working tree → /srv/ribbeans/main (phase 2);
#                           its deploy/ carries the static env template and
#                           the render templates (the gate battery lives in ops/)
#
# All config is the TRACKED deploy/template.env.txt — zero operator inputs:
# - BASE_URL (exported by deploy/install.sh, the curl|bash entry)
#   overrides the template's BASE_URLS value — plain env-over-file,
#   honored in phases 0 (validation + derivation), 3 (installed
#   env), and 4 (the caddy site's TLS).
# - Phase 0 validates the template straight out of the tarball (before
#   any mutation); phase 3 installs it as the credentials env and mints
#   the three machine secrets into it.
# - `set-domain` (after provisioning, by hand as root) is the one later
#   operator input — the origin itself came from install.sh's --base-url:
#   it rewrites BASE_URLS in the installed env, renders
#   the caddy site again, and restarts the services that read them.
#
# ── The fs this provision creates/touches (phase in parens) ────────────────
#   /                             users (1): ribbeansapp (nologin, no sudo) +
#   │                             ribbeansagent (full sudo); VM-only hardening (5):
#   │                             ufw default-deny, ssh limited + 80/443; sshd;
#   │                             unattended-upgrades
#   ├── etc/
#   │   ├── credentials/ribbeans/       750 root:ribbeansapp (3)
#   │   │   └── .env.vm                 640 root:ribbeansapp — the template + minted
#   │   │                               SECRET_KEY/DB_PASSWORD/VAPID (3)
#   │   ├── ssh/sshd_config       + the ribbeans-vm hardening block (5)
#   │   ├── systemd/system/
#   │   │   ├── ribbeans_granian.service       rendered 644 (4); enabled (7),
#   │   │   ├── ribbeans_huey.service          started (11)
#   │   │   ├── ribbeans_pgbackrest.service    nightly backup shim (4)
#   │   │   └── ribbeans_pgbackrest.timer      00:00 UTC (4; enable --now 7)
#   │   ├── pgbackrest/
#   │   │   └── pgbackrest.conf      640 root:postgres, stanza `ribbeans` (4)
#   │   ├── caddy/
#   │   │   ├── Caddyfile           + "import sites/*.caddy" (5, guarded)
#   │   │   └── sites/ribbeans.caddy the app site, 644 (4)
#   │   ├── redis/redis.conf     + maxmemory block (5, guarded)
#   │   └── sudoers.d/90-ribbeans-ribbeansagent  440: the agent, passwordless (1)
#   ├── usr/local/bin/
#   │   ├── pi                            agent launcher (2)
#   │   ├── ribbeans-banner               the agent shell banner: health + pi hint (2)
#   │   ├── ribbeanssetup                 post-provision setup: superuser, Google, a report of commands
#   │   ├── ribbeanssuperuserloginlink    the first superuser's login link (2)
#   │   └── fd                            symlink → fdfind (1); uv, node ride
#   │                                     apt/npm/NodeSource repos; caddy rides the
#   │                                     GitHub-release .deb (1)
#   ├── srv/ribbeans/             775 ribbeansapp:ribbeansapp (1)
#   │   ├── main/                 the seed extract, app-owned, g+w (2)
#   │   │   ├── dbbackups/        postgres 700 — self-contained pgbackrest
#   │   │   │                     repo (2; stanza-create 6)
#   │   │   ├── .git              first commit = provisioned baseline (8)
#   │   │   ├── .venv, frontend/  uv sync + npm build (9)
#   │   │   └── staticfiles/      collectstatic (9)
#   │   └── scratch/                throwaway agent edit copy
#   ├── usr/local/share/playwright-browsers/  shared browser cache (10); its system libraries ride phase 1's apt
#   ├── swapfile                  2G (1, guarded) + /etc/fstab line +
#   │                             /etc/sysctl.d/99-swap.conf (1)
#   └── tmp/                      payload + template probe rm'd (10)
#
#   Not fs, same provision: postgres role ribbeans_user + DBs ribbeans_db and
#   ribbeans_db_test + WAL archiving via ALTER SYSTEM (6); git --system
#   safe.directory main + scratch (7); DB migrations (9).
#
# Usage: inside-vm.sh {provision|seed-commit|bootstrap|playwright-prereqs|playwright-verify|set-domain <https origin>}
#   provision          as ROOT — the one the driver execs (all phases)
#   seed-commit        as ribbeansapp — self-dispatched by phase 8
#   bootstrap          as ribbeansapp — self-dispatched by phase 9
#   playwright-prereqs  as ROOT — phase 10's, or by hand to redo it
#   playwright-verify  as ribbeansapp — self-dispatched by phase 10
#   set-domain         as ROOT — after provisioning, by hand

set -Eeuo pipefail

appdir="/srv/ribbeans"
maindir="$appdir/main"
seed_deploy="$maindir/deploy"   # templates ride IN the seed (checkframework2.py lives in ops/)
creds_dir="/etc/credentials/ribbeans"
creds_env="$creds_dir/.env.vm"
# pi CLI version for the npm -g install (lockstep with dev's
# npm install -g @earendil-works/pi-coding-agent).
_PI_NPM_VERSION="1.6.1"
# Caddy version for the GitHub-release .deb (2026-10-09: the Cloudsmith
# apt repo upstream documents began answering 402 "repository restricted";
# the SAME official .deb rides caddyserver/caddy GitHub releases).
_CADDY_VERSION="2.11.7"
# The two accounts the provisioner creates on every image:
# - most clouds ship root only; an image's own debian user stays, unused
# - the agent (full sudo): runs the installer and pi
# - the app user, also its group (no sudo, no login shell): runs the
#   services and owns the tree
_AGENT_USER="ribbeansagent"
_APP_USER="ribbeansapp"
# Playwright's system packages for its native debian13-x64 platform (tools +
# chromium libraries, from playwright 1.63's registry). They ride phase 1's
# apt; phase 10 refuses if playwright wants one this list lacks.
_PLAYWRIGHT_APT=(
  xvfb fonts-noto-color-emoji fonts-unifont libfontconfig1 libfreetype6
  xfonts-scalable fonts-liberation fonts-ipafont-gothic fonts-wqy-zenhei
  fonts-tlwg-loma-otf fonts-freefont-ttf libasound2t64 libatk-bridge2.0-0t64
  libatk1.0-0t64 libatspi2.0-0t64 libcairo2 libcups2t64 libdbus-1-3 libdrm2
  libgbm1 libglib2.0-0t64 libnspr4 libnss3 libpango-1.0-0 libx11-6 libxcb1
  libxcomposite1 libxdamage1 libxext6 libxfixes3 libxkbcommon0 libxrandr2
)

# KEY="value" from an env-format file (first match wins; missing → empty —
# the `|| true` keeps set -e/pipefail from aborting BEFORE the friendly
# refusal paths that consume missing keys).
_envval() { # <key> <file>
  { grep -E "^$1=" "$2" | head -1 | cut -d= -f2- | tr -d '"'; } || true
}

# Wall-clock stamp on every phase banner — absolute, rounded to the
# second; consecutive banners diff into per-phase durations.
_banner() { echo "[$(date +%T)] $*"; }

# The same stamp on a phase's sub-steps: consecutive stamps diff into
# nested durations. (The message carries its own indent.)
_step() { echo "[$(date +%T)]$*"; }

# Timestamp every line piped in — per-package apt timings.
_stamp() { local l; while IFS= read -r l || [ -n "$l" ]; do printf '[%(%T)T] %s\n' -1 "$l"; done; }

# A failed step must fail the WHOLE provision loudly: set -e aborts, and
# this trap names the line (-E errtrace: fires inside functions and
# subshells too). Handled failures — if/||/until conditions, `|| true`
# contracts — correctly do NOT fire it. The by-hand entries drop it
# (below): they are no provision, and their own last line names the cause.
trap 'st=$?; echo "[$(date +%T)] PROVISION FAILED (line $LINENO, exit $st)" >&2' ERR

provision() {
  # One detection for every capability that differs between a VM and a
  # container (swap + vm.* sysctls, netfilter, sshd): a container sits on
  # the host's kernel and firewall and has neither.
  local is_not_inside_container=0
  systemd-detect-virt -q --container || is_not_inside_container=1

  # ── Phase 0/11: guards — payload, template values, VM freshness ────────
  _banner "==> [0/11] guards"
  # Fresh-VM-only, checked by the one thing every prior provision leaves
  # behind: /srv/ribbeans itself (phase 1 creates it). Existence — complete
  # or half-failed — means no in-place retry, no convergent resume; the
  # only path is a rebuild.
  if [ -e "$appdir" ]; then
    echo "REFUSING: $appdir exists — this provisioner is fresh-VM-only." >&2
    echo "  Rebuild: ./localvm delete <instance> && ./localvm provision-full <instance>" >&2
    exit 1
  fi
  if [ ! -f /tmp/ribbeans-seed.tgz ]; then
    echo "REFUSING: /tmp/ribbeans-seed.tgz missing (deploy/install.sh or ./localvm provision-full builds + ships it)." >&2
    exit 1
  fi
  # Probe the static template straight out of the tarball — no extraction,
  # no mutation; a bad template refuses before anything runs. The SAME
  # probed file becomes the credentials env in phase 3.
  template=/tmp/template.env.txt
  if ! tar -xzOf /tmp/ribbeans-seed.tgz deploy/template.env.txt > "$template" 2>/dev/null; then
    echo "REFUSING: deploy/template.env.txt missing from the seed tarball." >&2
    exit 1
  fi

  # Template value checks — fail-hard. A bad value is a REPO bug (the
  # template is tracked and reviewed; there is no operator input), so these
  # guard drift, not typos. Worker knobs are baked into the units at render
  # (digits only — a `/` or `&` would corrupt the sed).
  local granian_workers granian_threads huey_workers site_hostname tls_directive base_url
  granian_workers="$(_envval GRANIAN_WORKERS "$template")"
  granian_threads="$(_envval GRANIAN_THREADS "$template")"
  huey_workers="$(_envval HUEY_WORKERS "$template")"
  if [ -z "$granian_workers" ] || [ -z "$granian_threads" ] || [ -z "$huey_workers" ]; then
    echo "REFUSING: GRANIAN_WORKERS/GRANIAN_THREADS/HUEY_WORKERS must be set explicitly in deploy/template.env.txt (huey needs at least 1 worker)." >&2
    exit 1
  fi
  local knob
  for knob in "$granian_workers" "$granian_threads" "$huey_workers"; do
    if [[ ! "$knob" =~ ^[0-9]+$ ]]; then
      echo "REFUSING: worker knobs must be non-negative integers in deploy/template.env.txt (got: '$knob')." >&2
      exit 1
    fi
  done
  # Huey always runs — 0 workers is not a valid deployment (periodic tasks
  # like the daily pick would silently never run).
  if [ "$huey_workers" -lt 1 ]; then
    echo "REFUSING: HUEY_WORKERS must be at least 1 in deploy/template.env.txt (got: $huey_workers)." >&2
    exit 1
  fi
  # BASE_URLS — the origin(s) behind ALLOWED_HOSTS, the CSRF origins,
  # the caddy site name, and link defaults; derived ONCE here, phase 3
  # installs it and phase 4 renders from these vars. An exported BASE_URL
  # (the curl|bash entry's operator input, always exported — possibly
  # empty) overrides the template's value; empty → the tracked template.
  base_url="$BASE_URL"
  if [ -z "$base_url" ]; then
    base_url="$(_envval BASE_URLS "$template")"
  fi
  if [ -z "$base_url" ]; then
    echo "REFUSING: BASE_URLS must be set in deploy/template.env.txt (the app's origin)." >&2
    exit 1
  fi
  if [[ ! "$base_url" =~ ^https://[A-Za-z0-9.-]+(:[0-9]+)?/?$ ]]; then
    echo "REFUSING: BASE_URL must be ONE https origin, https://host[:port] (got: '$base_url')." >&2
    exit 1
  fi
  # The hostname part of the origin (scheme + port stripped) — what
  # Django's ALLOWED_HOSTS and the caddy site name consume. Loopback vs
  # public is decided per site by matching it directly (phases 1, 4, 11).
  site_hostname="${base_url#*://}"       # strip the scheme
  site_hostname="${site_hostname%%/*}"   # strip any trailing path
  site_hostname="${site_hostname%%:*}"   # strip the port
  # The TLS mode renders like any knob: loopback keeps the internal CA;
  # a public hostname renders the directive empty → caddy's automatic ACME.
  case "$site_hostname" in
    localhost|127.*|::1) tls_directive="tls internal" ;;
    *)                   tls_directive="" ;;
  esac
  # The three machine-secret keys must ship as their @NAME@ placeholders —
  # the mint fills exactly those tokens; anything else (empty included)
  # would ship verbatim, so refuse with the offending lines named.
  local secrets_bad
  secrets_bad="$(grep -E '^(SECRET_KEY|DB_PASSWORD|VAPID_PRIVATE_KEY)=' "$template" \
    | grep -vxF -e 'SECRET_KEY="@SECRET_KEY@"' \
              -e 'DB_PASSWORD="@DB_PASSWORD@"' \
              -e 'VAPID_PRIVATE_KEY="@VAPID_PRIVATE_KEY@"' \
    || true)"
  if [ -n "$secrets_bad" ]; then
    echo "REFUSING: the three machine secrets in deploy/template.env.txt must ship as their @NAME@ placeholders (provision fills them); fix these lines:" >&2
    printf '%s\n' "$secrets_bad" | sed -E 's/=.*/=<not-the-placeholder>/' >&2
    exit 1
  fi
  # Shared browser cache: without the key browsers land per-user and the
  # agent's scratch tests can't find them (drift guard for a template edit).
  if ! grep -qE '^PLAYWRIGHT_BROWSERS_PATH=' "$template"; then
    echo "WARNING: PLAYWRIGHT_BROWSERS_PATH unset in the template — browsers land in per-user caches." >&2
  fi

  # Pin the umask: dirs this body creates (/etc/pgbackrest,
  # /etc/caddy/sites) and every redirect-written config ride 022 — a
  # stricter caller shell would land e.g. /etc/redis 700 (redis can't
  # traverse). Explicit installs/chmods pin everything else.
  umask 022

  # ── Phase 1/11: machine — users, packages, node, pi, caddy, uv, swap ───
  _banner "==> [1/11] machine (users, apt, node, pi, caddy, uv, swap, redis)"
  _step "    users: $_APP_USER (less powerful) + $_AGENT_USER (powerful)"
  # Idempotent: useradd dies under set -e if the user already exists.
  id "$_APP_USER" >/dev/null 2>&1 \
    || useradd --create-home --shell /usr/sbin/nologin "$_APP_USER"
  id "$_AGENT_USER" >/dev/null 2>&1 \
    || useradd --create-home --shell /bin/bash "$_AGENT_USER"
  # Passwordless sudo for the agent, written once.
  if [ ! -f "/etc/sudoers.d/90-ribbeans-$_AGENT_USER" ]; then
    printf '%s ALL=(ALL) NOPASSWD: ALL\n' "$_AGENT_USER" \
      > "/etc/sudoers.d/90-ribbeans-$_AGENT_USER"
    chmod 440 "/etc/sudoers.d/90-ribbeans-$_AGENT_USER"
  fi
  # Group-app-writable: the app user runs everything here, the agent edits too.
  install -d -m775 -o "$_APP_USER" -g "$_APP_USER" "$appdir"
  # The agent joins the app group → reads the creds env (root:ribbeansapp 640).
  usermod -aG "$_APP_USER" "$_AGENT_USER"
  # `journalctl -u ribbeans_*` works without sudo for the agent.
  usermod -aG systemd-journal "$_AGENT_USER"
  # commit marker = GIT_COMMITTER_NAME env (creds file); a global git
  # identity would OVERRIDE env vars — so none is ever set here.

  # The agent launcher: `pi` == cd /srv/ribbeans/main + launch env + the
  # real TUI binary; deploy/pi.sh is the source — phase 2 bakes + installs
  # it on PATH. (No general ./run wrapper anymore: the operator shells
  # into the tree; the agent TUI is the sanctioned entry.)

  _step "    apt packages"
  export DEBIAN_FRONTEND=noninteractive
  apt-get update -y
  apt-get install -y curl rsync git htop ripgrep fd-find miller pgbackrest sudo \
    postgresql postgresql-client redis-server ca-certificates gnupg librsvg2-bin \
    python3-cryptography gcc "${_PLAYWRIGHT_APT[@]}" 2>&1 | _stamp
  # fd-find: pi auto-downloads fd to ~/.pi/agent/bin on first launch
  # otherwise; Debian names the binary fdfind, pi wants fd.
  ln -sf /usr/bin/fdfind /usr/local/bin/fd
  # miller (mlr): journal error-log queries per docs/logging.md.
  # python3-cryptography: deploy/gen-vapid.py mints the VAPID key via the
  # system python3 — the secrets phase runs before phase 9's venv exists.
  # TODO remove gcc?
  # gcc: aiohttp (pywebpush's) ships no cp315 wheel — uv builds its sdist
  # in phase 9.

  _step "    node 24 LTS (NodeSource; apt's node is too old for vite/rolldown — the frontend build needs it)"
  curl -fsSL https://deb.nodesource.com/setup_24.x | bash -
  apt-get install -y nodejs 2>&1 | _stamp

  # the operator's agent, started via the `pi` launcher; npm global (arch-agnostic).
  # --ignore-scripts: pi needs no install scripts — none should run as root.
  _step "    pi CLI (npm -g, version-pinned)"
  npm install -g --ignore-scripts "@earendil-works/pi-coding-agent@$_PI_NPM_VERSION"

  # Trust pi's project root — one /srv/ribbeans entry covers main/ and
  # scratch/ for every session, headless subagent children included
  # (they never get the launcher's --approve); anything outside stays
  # untrusted. Create pi's state dirs AS the operator user (this script
  # runs as root — a root-owned ~/.pi would strand pi's own writes and
  # hide the trust file).
  install -d -o "$_AGENT_USER" -g "$_AGENT_USER" -m 700 \
    "/home/$_AGENT_USER/.pi" "/home/$_AGENT_USER/.pi/agent"
  printf '{\n  "/srv/ribbeans": true\n}\n' \
    | install -o "$_AGENT_USER" -g "$_AGENT_USER" -m 600 /dev/stdin \
      "/home/$_AGENT_USER/.pi/agent/trust.json"

  _step "    caddy (official GitHub-release .deb, version-pinned)"
  local caddy_arch caddy_deb
  caddy_arch="$(dpkg --print-architecture)"
  caddy_deb="caddy_${_CADDY_VERSION}_linux_${caddy_arch}.deb"
  # stalls on some networks — a bounded wait beats a frozen provision.
  curl -fsSL --retry 2 --retry-delay 5 --max-time 180 -o "/tmp/${caddy_deb}" \
    "https://github.com/caddyserver/caddy/releases/download/v${_CADDY_VERSION}/${caddy_deb}"
  apt-get install -y "/tmp/${caddy_deb}"
  rm -f "/tmp/${caddy_deb}"

  # uv SYSTEM-WIDE — on every user's default PATH. pipefail INSIDE the
  # bash -c (not inherited): a failed curl | sh must not read as success.
  _step "    uv system-wide (/usr/local/bin)"
  UV_INSTALL_DIR=/usr/local/bin \
    bash -c 'set -o pipefail; curl -fsSL https://astral.sh/uv/install.sh | sh'
  # uv's downloaded interpreters land in this shared dir, not a home dir:
  # the app units sandbox /home away (ProtectHome) — a .venv python
  # symlinked into a home is unreadable at unit start. VMs with a system
  # Python never download anything; containers (no system 3.15) do.
  install -d -o "$_APP_USER" -g "$_APP_USER" /usr/local/share/uv/python

  # The swap dance — VMs only: containers can't swapon or set the global
  # vm.* sysctls (not namespaced); the HOST kernel owns memory there.
  if [ "$is_not_inside_container" = 1 ]; then
    _step "    2G swapfile + swappiness (2G RAM absorbs build spikes)"
    # Idempotent whole-block (live truth from /proc/swaps): re-entry would
    # hit an active swapfile — fallocate/mkswap/swapon on it would fail, and
    # a second fstab append would duplicate the entry.
    if ! grep -q '^/swapfile' /proc/swaps; then
      fallocate -l 2G /swapfile
      chmod 600 /swapfile
      mkswap /swapfile
      swapon /swapfile
      echo '/swapfile none swap sw 0 0' >> /etc/fstab
    fi
    echo 'vm.swappiness=10' > /etc/sysctl.d/99-swap.conf
    sysctl -w vm.swappiness=10 >/dev/null
  fi

  # redis: config lands in phase 5; start it stock.
  _step "    redis (stock; phase 5 appends the maxmemory block)"
  systemctl enable --now redis-server >/dev/null

  # ── Phase 2/11: seed — extract /srv/ribbeans/main from the tarball ─────
  _banner "==> [2/11] seed /srv/ribbeans/main (tarball from the tracked working tree)"
  install -d -o "$_APP_USER" -g "$_APP_USER" "$maindir"
  tar xzf /tmp/ribbeans-seed.tgz -C "$maindir"
  # Own the tree as the app user:
  #   - main tree: the agent's user edits it (builds, git resets)
  #   - dbbackups/: PRUNED — stays postgres-owned (pgbackrest runs as
  #     postgres and refuses root); "-path <dir> -prune" is find's
  #     skip, cutting the subtree so the -exec beyond -o never fires
  #     inside it
  find "$maindir" -path "$maindir/dbbackups" -prune -o \
    -exec chown "$_APP_USER:$_APP_USER" {} +
  # Group-write the tree (like the enclosing /srv/ribbeans 775):
  #   - main tree: chown alone leaves 644/755 files — the next build
  #     as the agent dies on app-owned dirs without g+w
  #   - dbbackups/: PRUNED — the repo stays mode 700; g+w would open
  #     it to the app group
  find "$maindir" -path "$maindir/dbbackups" -prune -o -exec chmod g+w {} +
  # Nightly-backup substrate: dbbackups/ is the self-contained
  # pgbackrest repo (chunks + WAL archive together — copying the one
  # folder carries the whole backup), owned by postgres — every
  # pgbackrest invocation runs as postgres (it refuses root). The
  # stanza is created in phase 6 (needs the phase-4 conf + live pg);
  # the conf and archive_command are phase 4/6's.
  install -d -o postgres -g postgres -m 700 "$maindir/dbbackups"

  # The agent launcher: deploy/pi.sh — PATH install after the seed exists.
  # @PI_BIN@ is baked to npm's global binary: /usr/local/bin/pi SHADOWS it,
  # so the wrapper exports it as PI_REAL_BIN and delegates to ./run pi
  # (the one copy of the launch env — see the wrapper's header).
  pi_bin="$(npm prefix -g)/bin/pi"
  [ -x "$pi_bin" ] || {
    echo "REFUSING: npm's global pi binary not found at $pi_bin — phase 1's npm install failed?" >&2
    exit 1
  }
  sed "s|@PI_BIN@|$pi_bin|" "$maindir/deploy/pi.sh" > /usr/local/bin/pi
  chmod 755 /usr/local/bin/pi
  # The operator's first-run commands: the same delegation as pi, with no
  # placeholder to bake (deploy/install.sh runs ribbeanssetup once, as the agent).
  install -m 755 "$maindir/deploy/ribbeanssetup.sh" /usr/local/bin/ribbeanssetup
  install -m 755 "$maindir/deploy/ribbeanssuperuserloginlink.sh" /usr/local/bin/ribbeanssuperuserloginlink

  # The agent's banner (health + the pi hint) on every interactive shell.
  install -m 755 "$maindir/deploy/banner.sh" /usr/local/bin/ribbeans-banner
  grep -q 'ribbeans-banner' "/home/$_AGENT_USER/.bashrc" || printf '%s\n' \
    '# ribbeans: health + agent banner on every interactive shell' \
    '[ -r /usr/local/bin/ribbeans-banner ] && . /usr/local/bin/ribbeans-banner' \
    >> "/home/$_AGENT_USER/.bashrc"

  # ── Phase 3/11: credentials env — install + mint the machine secrets ───
  _banner "==> [3/11] credentials env + machine secrets"
  install -d -o root -g "$_APP_USER" -m 750 "$creds_dir"
  # The phase-0 probe — the SAME bytes that were validated — pinned at
  # birth (root:ribbeansapp 640, no umask window); the mint below fills its three
  # @NAME@ placeholders.
  install -o root -g "$_APP_USER" -m 640 "$template" "$creds_env"

  # BASE_URL env override: the operator's origin replaces the template's
  # BASE_URLS line in the INSTALLED env (Django + every unit
  # source this file, not the template). Runs BEFORE the mint —
  # sed -i swaps the inode (root:root 644 under the pinned umask), but
  # the mint re-pins the final file root:ribbeansapp 640 via its .new install;
  # at sed time no secret exists in the file yet.
  if [ -n "$BASE_URL" ]; then
    _step "    BASE_URLS = $base_url (env override)"
    sed -i "s|^BASE_URLS=.*|BASE_URLS=\"$base_url\"|" "$creds_env"
  fi

  # The three machine secrets, minted exactly once (phase 0 enforced the
  # @NAME@ placeholders, so the tokens await fill here).
  local new_secret new_dbpass new_vapid
  _step "    SECRET_KEY generated"
  new_secret="$(openssl rand -hex 32)"
  _step "    DB_PASSWORD generated"
  new_dbpass="$(openssl rand -hex 32)"
  _step "    VAPID_PRIVATE_KEY generated"
  # The seeded repo's mint — same recipe as run init's deploy/ copy.
  # System python3 (no venv until phase 9) + apt's python3-cryptography.
  new_vapid="$(python3 "$seed_deploy/gen-vapid.py")"

  # Fill the @NAME@ tokens in place — the .new file is born root:ribbeansapp 640
  # (install), awk fills it, and mv swaps it onto the final name carrying
  # that mode; the env file never holds a secret with a wrong mode. Secrets
  # travel via ENVIRON (not argv — no ps exposure), and gsub-in-place keeps
  # each line's surrounding text. Minted values are hex/base64url, so no
  # gsub-special char (`&`, `\`) can appear in a replacement.
  install -o root -g "$_APP_USER" -m 640 /dev/null "$creds_env.new"
  # Exported INSIDE a subshell — awk's ENVIRON needs exports, lets do them locally
  (
    export SECRET_KEY_NEW="$new_secret"
    export DB_PASSWORD_NEW="$new_dbpass"
    export VAPID_PRIVATE_KEY_NEW="$new_vapid"
    awk '
      { gsub(/@SECRET_KEY@/, ENVIRON["SECRET_KEY_NEW"])
        gsub(/@DB_PASSWORD@/, ENVIRON["DB_PASSWORD_NEW"])
        gsub(/@VAPID_PRIVATE_KEY@/, ENVIRON["VAPID_PRIVATE_KEY_NEW"])
        print }
    ' "$creds_env" > "$creds_env.new"
  )
  mv -f "$creds_env.new" "$creds_env"
  # No @TOKEN@ may survive the fill (guards a placeholder/pattern drift
  # becoming a literal "secret").
  if grep -qE '@(SECRET_KEY|DB_PASSWORD|VAPID_PRIVATE_KEY)@' "$creds_env"; then
    echo "REFUSING: a mint placeholder survived the fill" >&2
    exit 1
  fi

  # Source + assert: keys non-empty (guards the generation/rewrite path),
  # DB identity present.
  set -a; . "$creds_env"; set +a
  if [ -z "${SECRET_KEY:-}" ]; then
    echo "REFUSING: SECRET_KEY is empty after generation" >&2
    exit 1
  fi
  if [ -z "${DB_PASSWORD:-}" ]; then
    echo "REFUSING: DB_PASSWORD is empty after generation" >&2
    exit 1
  fi
  if [ -z "${VAPID_PRIVATE_KEY:-}" ]; then
    echo "REFUSING: VAPID_PRIVATE_KEY is empty after generation" >&2
    exit 1
  fi
  if [ -z "${DB_NAME:-}" ] || [ -z "${DB_USER:-}" ]; then
    echo "REFUSING: DB_NAME/DB_USER missing in env" >&2
    exit 1
  fi

  # ── Phase 4/11: config render — seeded templates → final paths ─────────
  _banner "==> [4/11] render configs (templates from the seeded deploy/*.in)"
  # Render inputs: knobs + site names were resolved (and validated) in
  # phase 0; only pg_main resolves here — the versioned postgres data dir
  # (Debian paths it per major — /var/lib/postgresql/<v>/main) needs the
  # phase-1 install.
  local pg_main
  pg_main="$(echo /var/lib/postgresql/*/main)"

  sed -e "s/@GRANIAN_WORKERS@/$granian_workers/g" \
      -e "s/@GRANIAN_THREADS@/$granian_threads/g" \
      "$seed_deploy/granian.service.in" \
      > /etc/systemd/system/ribbeans_granian.service
  sed -e "s/@HUEY_WORKERS@/$huey_workers/g" \
      "$seed_deploy/huey.service.in" \
      > /etc/systemd/system/ribbeans_huey.service
  install -m 644 "$seed_deploy/pgbackrest.service.in" \
    /etc/systemd/system/ribbeans_pgbackrest.service
  install -m 644 "$seed_deploy/pgbackrest.timer.in" \
    /etc/systemd/system/ribbeans_pgbackrest.timer
  chmod 644 /etc/systemd/system/ribbeans_granian.service \
    /etc/systemd/system/ribbeans_huey.service

  # pgbackrest.conf — stanza `ribbeans`, plain unencrypted repo (self-contained
  # dbbackups/), 14-full retention. root:postgres 640 — postgres (the only
  # reader) gets group read.
  install -d -m 755 /etc/pgbackrest
  sed -e "s|@PG_MAIN@|$pg_main|g" \
      "$seed_deploy/pgbackrest.conf.in" \
      > /etc/pgbackrest/pgbackrest.conf
  chown root:postgres /etc/pgbackrest/pgbackrest.conf
  chmod 640 /etc/pgbackrest/pgbackrest.conf

  # The app site — caddy picks it up via the phase-5 import line. The TLS
  # mode rides the @TLS_DIRECTIVE@ knob (phase 0 derived it).
  install -d -m 755 /etc/caddy/sites
  sed -e "s/@SITE_HOSTNAMES@/$site_hostname/g" \
      -e "s/@TLS_DIRECTIVE@/$tls_directive/g" \
      "$seed_deploy/Caddyfile.site.in" \
      > /etc/caddy/sites/ribbeans.caddy
  chmod 644 /etc/caddy/sites/ribbeans.caddy

  # ── Phase 5/11: stock configs — mutate the live ones in place ──────────
  _banner "==> [5/11] VM hardening (firewall, sshd, security updates) + stock configs (redis, caddy)"
  # ── VM-only hardening: firewall, sshd, security updates. Root password
  # SSH is left as the image set it (no keys get installed).
  if [ "$is_not_inside_container" = 1 ]; then
    _step "    firewall (default deny; ssh limited, 80/443)"
    # Explicit policy: an image's ufw may default to allow incoming.
    apt-get install -y ufw >/dev/null
    ufw default deny incoming >/dev/null
    ufw default allow outgoing >/dev/null
    # Plain allows from the image (any spelling) would shadow the limit.
    ufw --force delete allow 22/tcp >/dev/null 2>&1 || true
    ufw --force delete allow 22 >/dev/null 2>&1 || true
    ufw --force delete allow OpenSSH >/dev/null 2>&1 || true
    ufw limit 22/tcp >/dev/null
    ufw allow 80/tcp >/dev/null
    ufw allow 443/tcp >/dev/null
    ufw --force enable >/dev/null

    _step "    sshd (20s grace, source penalties)"
    # sshd keeps the FIRST value of a keyword and includes sshd_config.d at
    # the top, so an existing setting would shadow our appended one.
    local sshd_keys='LoginGraceTime|PerSourcePenalties|PerSourceNetBlockSize|PerSourceMaxStartups'
    if grep -qiE "^[[:space:]]*($sshd_keys)[[:space:]=]" \
      /etc/ssh/sshd_config /etc/ssh/sshd_config.d/*.conf 2>/dev/null; then
      echo "REFUSING: sshd already sets one of: $sshd_keys;" \
        "ours is appended and would be ignored." >&2
      exit 1
    fi
    # Prove sshd takes the result before it lands — a bad line would only
    # bite at the next restart, when no session can fix it.
    cat /etc/ssh/sshd_config "$seed_deploy/sshd-append.conf" \
      | sshd -t -f /dev/stdin
    cat "$seed_deploy/sshd-append.conf" >> /etc/ssh/sshd_config
    systemctl reload ssh >/dev/null

    _step "    unattended-upgrades (security updates)"
    # No-op if already installed; the package enables itself on install.
    apt-get install -y unattended-upgrades >/dev/null
  fi

  # Grep-guarded appends (the safe.directory pattern from phase 7) — a
  # duplicate import line would fail `systemctl reload caddy` below. The
  # old fetch-host/append/ship-back round trip is gone — the files are
  # right here.
  grep -q '^# BEGIN ribbeans-vm' /etc/redis/redis.conf \
    || cat "$seed_deploy/redis-append.conf" >> /etc/redis/redis.conf
  grep -q '^import sites/\*\.caddy' /etc/caddy/Caddyfile \
    || printf '\nimport sites/*.caddy\n' >> /etc/caddy/Caddyfile
  # Restart applies the maxmemory cap.
  systemctl restart redis-server

  # ── Phase 6/11: postgres — role, databases, WAL archive, stanza ────────
  _banner "==> [6/11] postgres (role + DBs aligned to the env file, WAL archive, stanza)"
  systemctl enable --now postgresql >/dev/null

  # Wait for the cluster for 60s. (Arithmetic stays out of (( )) so set -e cannot abort the loop itself.)
  local pg_tries=0
  until sudo -u postgres pg_isready -q >/dev/null 2>&1; do
    pg_tries=$((pg_tries + 1))
    if [ "$pg_tries" -ge 60 ]; then
      echo "REFUSING: postgres not ready after 60s" >&2
      exit 1
    fi
    sleep 1
  done

  # Role + the app/_test databases, owned by the role. %I/%L quoting (a
  # quote in the password cannot inject); \gexec runs each statement.
  # Plain CREATE, no existence checks: the phase-0 guard makes this a
  # fresh-VM-only path, and an already-existing role or database (created
  # by hand between provisions) must FAIL LOUDLY here — not silently
  # diverge from the minted password.
  sudo -u postgres psql -tAq -v ON_ERROR_STOP=1 \
    -v db_user="$DB_USER" -v db_pass="$DB_PASSWORD" \
    -v db_name="$DB_NAME" -v db_test="${DB_NAME}_test" <<'SQL'
SELECT format('CREATE ROLE %I LOGIN CREATEDB PASSWORD %L', :'db_user', :'db_pass')
\gexec
SELECT format('CREATE DATABASE %I OWNER %I', :'db_name', :'db_user')
\gexec
SELECT format('CREATE DATABASE %I OWNER %I', :'db_test', :'db_user')
\gexec
SQL

  # WAL archiving into the self-contained dbbackups/ repo via ALTER SYSTEM
  # (not file edits). archive_mode needs an instance restart — resolved by
  # name (pg_lsclusters): the postgresql meta unit doesn't re-run instances.
  sudo -u postgres psql -q -c "ALTER SYSTEM SET archive_mode = 'on'"
  sudo -u postgres psql -q \
    -c "ALTER SYSTEM SET archive_command = 'pgbackrest --stanza=ribbeans archive-push %p'"
  local pg_instance
  pg_instance="$(pg_lsclusters -h | awk 'NR==1 {print $1 "-" $2}')"
  systemctl restart "postgresql@${pg_instance}.service"

  # stanza-create (the phase-2 dbbackups/ dir's other half — needs the
  # phase-4 conf + a live postgres, hence here and not in phase 2).
  sudo -u postgres pgbackrest --stanza=ribbeans stanza-create

  # ── Phase 7/11: enable units + caddy (started in phase 11) ─────────────
  _banner "==> [7/11] enable units + caddy (start happens in phase 11)"
  # Enable only — START happens after the app bootstrap (phase 9/10). The
  # backup pair: the service is a one-line shim into `./run backupdb` (all
  # backup logic lives in ./run). The timer is enable --now — enable alone
  # never activates a unit, and nothing reboots the VM after provisioning
  # (no last-trigger stamp yet → no Persistent catch-up fire).
  systemctl daemon-reload
  systemctl enable "ribbeans_granian.service" >/dev/null
  systemctl enable "ribbeans_huey.service" >/dev/null
  systemctl enable --now "ribbeans_pgbackrest.timer" >/dev/null

  # reload picks up sites/*.caddy (the phase-5 import line).
  systemctl enable caddy >/dev/null
  systemctl reload caddy

  # granian serves /git reading both main and scratch repos; safe.directory
  # exempts them from git's dubious-ownership refusal. Grep-guarded adds
  # avoid the duplicate (--add) and multi-value-overwrite (plain set) errors.
  git config --system --get-all safe.directory 2>/dev/null | grep -qxF "$maindir" \
    || git config --system --add safe.directory "$maindir"
  git config --system --get-all safe.directory 2>/dev/null | grep -qxF "$appdir/scratch" \
    || git config --system --add safe.directory "$appdir/scratch"

  # ── Phase 8/11: first commit — the provisioned baseline ────────────────
  _banner "==> [8/11] git init + first commit in /srv/ribbeans/main"
  # Self-dispatch as the app user (see the seed_commit subcommand at the bottom).
  sudo -u "$_APP_USER" -H bash "$0" seed-commit

  # ── Phase 9/11: bootstrap the app as the app user ───────────────────────────
  _banner "==> [9/11] bootstrap (uv sync, npm install, npm build, migrate, collectstatic)"
  sudo -u "$_APP_USER" -H bash "$0" bootstrap

  # ── Phase 10/11: playwright's prerequisites + /tmp hygiene ──────────────
  _banner "==> [10/11] playwright: deps check, chromium headless shell, launch check"
  install_playwright_prereqs

  # /tmp leftovers — the payload + the phase-0 probe:
  # - ribbeans-seed.tgz  the repo snapshot tarball
  # - template.env.txt   the probe (config-only, but /tmp is world-readable)
  # - inside-vm.sh       THIS script — open fds survive unlink (bash holds the
  #                      fd; only systemctl calls follow in phase 11)
  rm -f /tmp/ribbeans-seed.tgz /tmp/template.env.txt /tmp/inside-vm.sh

  # ── Phase 11/11: start services ────────────────────────────────────────
  _banner "==> [11/11] start services"
  # Huey's unit always ships (HUEY_WORKERS ≥ 1 is validated in phase 0).
  systemctl restart ribbeans_granian.service ribbeans_huey.service
  systemctl restart caddy

  case "$site_hostname" in
    localhost|127.*|::1) _banner "==> provision done (site: localhost — host https://localhost:8443 via the proxy device)" ;;
    *) _banner "==> provision done (site: $base_url — public, ACME TLS)" ;;
  esac
}

# ── phases 8-10; their app-user steps are self-dispatched through "$0" ───

# The first commit marking the provisioned baseline: main/ is its OWN repo
# (the seed ships no .git; /srv/ribbeans is not one — scratch/ is external).
seed_commit() {
  set -a; . "$creds_env"; set +a
  cd "$maindir"
  git init -q
  # Group-shared: the agent (the pi TUI) commits here too —
  # sharedRepository + the chmod fix what init made under the umask.
  git config core.sharedRepository group
  chmod -R g+w .git
  # Author identity via repo config (NOT env — that holds only the
  # committer marker). Blank email by design: git can't auto-derive one
  # here, and without it every commit fails.
  git config user.name "agent"
  git config user.email ""
  git add -A
  git commit -qm 'First commit: provisioned from the repo seed'
}

# The app bootstrap: dependencies, frontend build, migrations, static files.
bootstrap() {
  set -a; . "$creds_env"; set +a
  cd "$maindir"
  export PATH="/usr/local/bin:$HOME/.local/bin:$PATH"
  # Keep downloaded interpreters in the shared dir (see phase 1) — the
  # .venv symlinks must resolve for the sandboxed app units.
  export UV_PYTHON_INSTALL_DIR=/usr/local/share/uv/python
  _step "    uv sync"
  uv sync
  _step "    npm install"
  (cd frontend && npm install --no-audit --no-fund)
  _step "    npm run build"
  (cd frontend && npm run build)
  _step "    migrate"
  uv run python manage.py migrate --noinput
  _step "    collectstatic"
  uv run python manage.py collectstatic --noinput --clear
}

# Phase 10, also by hand: sudo bash deploy/inside-vm.sh playwright-prereqs
install_playwright_prereqs() { # root
  if [ "$(id -u)" != 0 ]; then
    echo "REFUSING: playwright-prereqs runs as root (use sudo)." >&2
    exit 1
  fi
  # The platform table: playwright validates host requirements natively for
  # debian 13. An OS not listed here refuses; it never falls back silently.
  . /etc/os-release
  case "$ID ${VERSION_ID:-}" in
    "debian 13") ;;
    *)
      echo "REFUSING: $ID ${VERSION_ID:-} is not in this script's playwright platform table (install_playwright_prereqs()) — extend the table after verifying playwright supports it natively, then rebuild the VM." >&2
      exit 1
      ;;
  esac

  # The shared cache, outside /srv/ribbeans. Without its path, root and the app user would use two.
  local browsers="$(_envval PLAYWRIGHT_BROWSERS_PATH "$creds_env")"
  if [ -z "$browsers" ]; then
    echo "REFUSING: PLAYWRIGHT_BROWSERS_PATH is not in $creds_env." >&2
    exit 1
  fi
  install -d -o "$_APP_USER" -g "$_APP_USER" -m 775 "$browsers"

  # The credentials env is scoped to the subshell.
  _banner "==> playwright: system libraries check, chromium headless shell"
  (
    trap - ERR  # the parent's banner is enough
    set -a; . "$creds_env"; set +a
    _step "    system libraries (rode phase 1's apt)"
    # A playwright upgrade may want a package _PLAYWRIGHT_APT lacks: its dry
    # run exits non-zero and lists what is missing.
    report="$(uv run --no-sync --directory "$maindir" \
      python -m playwright install-deps --dry-run chromium 2>&1)" || {
      echo "REFUSING: playwright reports system libraries missing or outdated (its report is below)." >&2
      printf '%s\n' "$report" >&2
      exit 1
    }
    _step "    chromium headless shell (downloaded to the shared cache)"
    uv run --no-sync --directory "$maindir" python -m playwright install --only-shell chromium
  )
  # root downloaded; the app user must be able to install here later.
  chown -R "$_APP_USER:$_APP_USER" "$browsers"

  # The real assertion: the shell must launch as the app user, who runs the tests.
  sudo -u "$_APP_USER" -H bash "$0" playwright-verify
}

playwright_verify() { # as the app user — the headless shell must launch
  set -a; . "$creds_env"; set +a
  cd "$maindir"
  if ! uv run --no-sync python - <<'PY'
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    browser.close()
print("headless chromium launch OK")
PY
  then
    echo "REFUSING: headless chromium failed to launch after install — missing system deps or a bad platform-table entry (traceback above)." >&2
    exit 1
  fi
}

# Change the site's origin after provisioning (root): the env file, the
# caddy site and the services that read them — the writes phases 3, 4 and
# 11 do, for one new origin. Run it by hand:
#   sudo bash deploy/inside-vm.sh set-domain https://host[:port]
set_domain() { # <https origin>
  local url="${1:-}" hostname tls new_env
  # Checks first — each refuses before anything is written:
  # - root: the env and the site are root's to write.
  # - the origin: https, then a host of letters, digits, dots and
  #   hyphens, an optional port, an optional trailing slash (dropped
  #   below). Nothing else reaches sed or the site template.
  # - the env exists: an unprovisioned machine has nothing to change.
  # - a BASE_URLS line in it: without one sed changes nothing, yet
  #   "domain set" would still print.
  # - the site template: without it the site cannot be rendered.
  if [ "$(id -u)" != 0 ]; then
    echo "REFUSING: set-domain runs as root (use sudo)." >&2
    exit 1
  fi
  if [[ ! "$url" =~ ^https://[A-Za-z0-9.-]+(:[0-9]+)?/?$ ]]; then
    echo "REFUSING: one https origin, https://host[:port] (got: '$url')." >&2
    exit 1
  fi
  url="${url%/}"                # one spelling of one origin: no trailing slash
  if [ ! -f "$creds_env" ]; then
    echo "REFUSING: $creds_env is missing — this machine is not provisioned." >&2
    exit 1
  fi
  if ! grep -q '^BASE_URLS=' "$creds_env"; then
    echo "REFUSING: no BASE_URLS line in $creds_env — fix the env by hand." >&2
    exit 1
  fi
  if [ ! -f "$seed_deploy/Caddyfile.site.in" ]; then
    echo "REFUSING: $seed_deploy/Caddyfile.site.in is missing — provision again." >&2
    exit 1
  fi

  hostname="${url#*://}"       # strip the scheme
  hostname="${hostname%%/*}"   # strip any trailing path
  hostname="${hostname%%:*}"   # strip the port
  case "$hostname" in
    localhost|127.*|::1) tls="tls internal" ;;
    *)                   tls="" ;;
  esac
  # Through the inode, never sed -i (it swaps the inode and drops the
  # file's owner and mode), and never a temp file: the env holds secrets.
  new_env="$(sed "s|^BASE_URLS=.*|BASE_URLS=\"$url\"|" "$creds_env")"
  printf '%s\n' "$new_env" > "$creds_env"
  # The site goes in place too, as phase 4 writes it; its template was
  # checked above.
  sed -e "s/@SITE_HOSTNAMES@/$hostname/g" \
      -e "s/@TLS_DIRECTIVE@/$tls/g" \
      "$seed_deploy/Caddyfile.site.in" \
      > /etc/caddy/sites/ribbeans.caddy
  chmod 644 /etc/caddy/sites/ribbeans.caddy
  systemctl restart ribbeans_granian.service ribbeans_huey.service
  # Reload keeps the serving process
  systemctl reload-or-restart caddy
  # The app takes a moment to bind its port again. Wait for it, bounded,
  # so "domain set" means the site is back — on the port caddy proxies
  # to, which needs no certificate (ACME can be in flight for hours).
  local tries=0
  until curl -m 2 -s -o /dev/null http://127.0.0.1:8000/; do
    tries=$((tries + 1))
    if [ "$tries" -ge 30 ]; then
      echo "FAILED: the app did not answer on 127.0.0.1:8000 after 30s (journalctl -u ribbeans_granian.service)." >&2
      exit 1
    fi
    sleep 1
  done
  echo "domain set: $url"
}

case "${1:-}" in
  provision) provision ;;        # root — the one the driver execs
  seed-commit) seed_commit ;;    # as the app user — phase 8
  bootstrap) bootstrap ;;        # as the app user — phase 9
  playwright-prereqs)
    # By hand: no banner, the failing command's own last line is the cause.
    trap - ERR
    install_playwright_prereqs
    ;;  # root — phase 10's, or by hand
  playwright-verify) playwright_verify ;;  # as the app user — phase 10
  set-domain)
    # No PROVISION FAILED banner: the failing command's own last line is
    # the cause.
    trap - ERR
    set_domain "${2:-}"
    ;;  # root — after provisioning, by hand
  *)
    echo "usage: inside-vm.sh {provision|seed-commit|bootstrap|playwright-prereqs|playwright-verify|set-domain <https origin>}" >&2
    exit 1
    ;;
esac

# MAINTAIN-CONSISTENCY vm-payload — the payload manifest (header) + the
# phase-10 rm list must match what ships the payload: deploy/install.sh
# (published git ref) and ./localvm's local mode both build + exec
# exactly these two files; localvm's --repo curl-line derivation
# reads install.sh's repo_url.
