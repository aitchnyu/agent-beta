<img src="frontend/src/system/icons/wordmark.svg" alt="ribbeans" width="400">

Bring your domain, VPS and an LLM provider, stand up a web app quickly. Powered by Django, Vue, Pi.

## Install on your VM

1. Get your domain
2. Get your VM - prefer SSH keys instead of passwords. Choose long passwords, from https://bitwarden.com/password-generator/#password-generator
3. Get your LLM provider key.

Run this in VM
```bash
# copy the leading space too: it keeps the line out of bash history (root's
# shell needs HISTCONTROL=ignorespace for that)
 args=(
  --base-url https://your-domain.com
  --first-name Jane
  --last-name Doe
  --email jane@example.com
  --pi-provider zai
  # --pi-key <key>
  # --google-key 1234567890-abc123.apps.googleusercontent.com
  # --google-secret GOCSPX-…
  # --release v1
  # --branch main
)
 curl -fsSL https://raw.githubusercontent.com/aitchnyu/agent-beta/main/deploy/install.sh \
  | sudo bash -s -- "${args[@]}"
```

`sudo` writes the whole command line, key and secret included, to the
journal, and other users can read it in `ps` while the install runs. To
leave no such trace, become root first (`sudo -i`) and run the command as
root, without `sudo`.

The arguments are:

Always needed: `--base-url`. A terminal run also needs the superuser's
three flags and `--pi-provider`; everything else is optional.

- **`--base-url`** — the site's origin, with `https://`: a domain,
  a subdomain, or `https://localhost:8443` for local. DNS must already point at the VM.
- **First superuser**
  - `--first-name`
  - `--last-name`
  - `--email`
- **Pi** — the agent
  - `--pi-provider` — the provider, as pi names it (`zai`, `openai-codex`, …).
  - `--pi-key` — Some providers provide API keys.
  - Others like OpenAI Codex start an OAuth workflow where you have to login to their app in a browser
- **Google login** — see [Google OAuth (social login)](#google-oauth-social-login)
  - `--google-key` — the OAuth client key.
  - `--google-secret` — its secret
  - Give both or neither.
- **Non-default releases**
  - `--release <tag>` - published tag
  - `--branch <name>` 
  - the two are mutually exclusive
  - the default is the latest published tag (`main` when none exist).
The installer runs the full provision (`deploy/inside-vm.sh`, all phases)
and then runs a few self-tests.

On a VM or cloud instance it also hardens ssh against password guessing:

- **Firewall** — default-deny; ssh rate-limited, 80/443 open.
- **sshd** — a 20s login grace; the fourth failed login in a row refuses the
  address for 20 minutes (the first three cost nothing).
- **Security updates** — installed unattended.

Root password login stays as your image set it — the installer adds no keys
and changes nothing about who may log in.

The installer finishes in the ssh session you opened, still on your terminal. The post-install script runs - see [The end of the install (`ribbeanssetup`)](#the-end-of-the-install-ribbeanssetup):

- the first superuser and Google, then a report: the links, and for pi
  whether it answered the test prompt;
- pi's key is stored and tested for you; a failed test prints the
  commands that fix it.

You land at the machine's prompt as `ribbeansagent`.

The login link signs you in once, then expires. A second superuser later, by
hand — from `/srv/ribbeans/main`, where `./run` lives (no email/password
signup exists, only row + one-time link):

```console
$ cd /srv/ribbeans/main
$ ./run djangomanage createuser You Name you@example.com --superuser
{"message": "Created user 'you' (you@example.com) + superuser/staff. login link: ./run djangomanage makeloginlink you@example.com", "created": true, "email": "you@example.com", "username": "you"}

$ ./run djangomanage makeloginlink you@example.com
{"message": "One-time login for 'you' (valid 60 min, single use):\nhttps://your.domain/login-with-secret/<key>/", "login_url": "https://your.domain/login-with-secret/<key>/"}
```

Each prints one JSON line — `message` is human-readable, the other fields
are for scripts.

The agent surface is the `pi` TUI, run as `ribbeansagent`: ssh in as root
(or your image's own user), then `su - ribbeansagent`. The account is
created locked, so it cannot be ssh'd into directly.
Providers and models change inside pi later (`/login`, `/model`); Google
by hand — see [Google OAuth (social login)](#google-oauth-social-login).

### The end of the install (`ribbeanssetup`)

`ribbeanssetup` runs once, at the end of the interactive install. It is the
only run: nothing in it asks what the machine already holds, and no
message names the command again. Everything came on the installer's
command line — the site's origin, the first superuser, Google, pi's
provider and, for a provider that takes one, its key. The one thing done
by hand is an account sign-in.

1. **Superuser** — created from `--first-name`, `--last-name` and
   `--email`, then its 24-hour link is minted.
2. **Google** — `--google-key` and `--google-secret` are stored when both
   were given; see [Google OAuth (social login)](#google-oauth-social-login).
3. **pi gets its credential, then answers a test prompt.**
   - A key provider (`zai`, …) takes `--pi-key`: the first run writes
     it into pi's own credentials file, `~/.pi/agent/auth.json`, as
     `pi auth login <provider> --api-key` would have.
   - A provider with an account login (`openai-codex`, …) runs
     `pi auth login <provider> --no-browser` on your terminal: pi prints
     a link and a code for a browser on any machine, and waits.
     ctrl+c leaves it; the report still prints.

   Then the test prompt, `pi --print 'Reply with just: ok' --no-session`,
   runs once, and only its exit code is read.
   - Green `Test: Passed`: pi answered the test prompt; nothing more to
     run.
   - Red `Test: Failed — …`: the result, then the two commands to run, in
     order, each under its own heading: `Sign in:`, then `Test again:`.
     For a key provider pi asks for the key itself: `--api-key` takes no
     value, and it does not appear on screen as you paste it.
   - A reason in brackets when pi could not run at all, or the key was
     given for a provider that takes none.
   - The test runs with the model pi has selected, and `--no-session`
     keeps it out of pi's session list. pi picks its own model; nothing
     about models is saved. For Z.AI that is `glm-5.3` at `high` today:
     pi's own default, which lags its catalog. Its footer shows the
     model.
   - pi asks about analytics at its first start, since nothing has
     answered for it; answer it there, once.

4. **The report** — three sections, commands and links only, on your
   terminal:

   ```text
   Login
     Login link for Jane Doe: https://your.domain/login-with-secret/AbCdEfGhIjKlMnOpQrStUvWxYz0123456789-_/
     Homepage link: https://your.domain

   Google
     Google login is set
       Authorized redirect URL: https://your.domain/accounts/google/login/callback/

   Pi
     Test: Passed — pi answered the test prompt
   ```

   In a real terminal the headings are bold, the login link and the
   redirect URL are green, and the test's result is green or red. Under
   `Pi`, `Test:` is the test prompt's result. A failed test prints the
   result first, then the two commands that fix it, each under its own
   heading and highlighted:

   ```text
   Pi
     Test: Failed — pi could not answer the test prompt
     Sign in:
       pi auth login zai --api-key
       pi asks for the key: paste it, then press Enter. The key does not appear on screen as you paste it — that is normal.
     Test again:
       pi --print 'Reply with just: ok' --no-session
   ```

   Google left empty prints its by-hand line instead, `Google login not
   set. You may run …`.

You land at the machine's prompt as `ribbeansagent`, in its home. The banner
(one aligned line per item — disk, memory, swap, load, the services, the
site, then how to start the agent) stays silent in that first shell alone
(`RIBBEANS_BANNER=0`): start the agent with `pi`. Every interactive shell
after that shows it — `su ribbeansagent` from root included.

- The exit code is 0 whenever the report printed.
  - A Google login left empty is reported, not raised.
  - A provider pi does not list is said so in the report, with pi's own
    providers; no command is named for it.
  - pi failing its test, or timing out, is a report line, never a crash.
    A pi that is missing is a traceback: that means a broken provision.
- A crash in this repo's own code is a bug.
  - Python prints the traceback, and the exit code is 1.
  - The installer then shows one banner, naming no command:

```text
==> first-run setup did not finish — the traceback above says where
```

## Local Development

On a local incus container (instance `ribbeans`, Debian 13, 2 CPUs / 2G memory
+ 2G swap cap, no ssh anywhere — a proxy device forwards host `:8443` to
the container's caddy) or on your machine.

### Install in blank local container

This is the preferred method — the dress rehearsal of the production
path minus the domain (loopback-only), and the same install a real VM
gets.

Create the container and enter its shell (root on a blank container —
the `ribbeansagent` operator exists after install; no key setup either way):

```bash
./localvm provision-blank ribbeans
./localvm shell ribbeans
args=(
  --base-url https://localhost:8443
  --first-name Jane
  --last-name Doe
  --email jane@example.com
  --pi-provider zai
  # --pi-key <key>
  # --google-key 1234567890-abc123.apps.googleusercontent.com
  # --google-secret GOCSPX-…
  # --release v1
  # --branch main
)
curl -fsSL https://raw.githubusercontent.com/aitchnyu/agent-beta/main/deploy/install.sh | bash -s -- "${args[@]}"
```

The install streams its phases, runs the first run (once, automatically),
and ends logged in as `ribbeansagent`:

```console
[07:41:10] ==> self-tests
    units active (granian, huey, caddy, redis, postgres, backup timer)
    HTTPS smoke ok (https://localhost/)
==> Ribbeans is provisioned on ribbeans          (green, bold)
[07:41:12] ==> first-run setup
…(the report: Login, Google, Pi)…

ribbeansagent@ribbeans:~$
```

The first run is one command — `ribbeanssetup`, which the installer starts
with its flags: the first superuser, Google and pi's key. A sign-in
provider's login runs on the terminal; then the test prompt is tried.
All of it is in
[The end of the install (`ribbeanssetup`)](#the-end-of-the-install-ribbeanssetup). On the VM
it is on the agent's PATH; `./run` below needs `/srv/ribbeans/main`.

What the install sets, with the by-hand equivalent of each:

1. **Origin** — `--base-url` is the site's origin, baked in by the
    provisioner. To change it later, by hand:

    ```bash
    cd /srv/ribbeans/main
    sudo bash deploy/inside-vm.sh set-domain https://your.domain
    ```

2. **First superuser** — the installer's `--first-name`, `--last-name`
    and `--email` create the first superuser when none exists, and the
    report prints its one-time login link (24h). By hand:

    ```bash
    cd /srv/ribbeans/main
    ./run djangomanage createuser Jane Doe jane@example.com --superuser --if-absent
    ./run djangomanage makeloginlink jane@example.com --minutes 1440
    ```

3. **Google OAuth** — the installer's `--google-key` and
    `--google-secret` are stored. By hand:

    ```bash
    cd /srv/ribbeans/main && ./run djangomanage addoauth google <client_id> <client_secret>
    ```

4. **AI provider** — `--pi-provider` and, for a key provider, `--pi-key`:
   the first run writes the key into pi's credentials file, or runs an
   account provider's login on the terminal (`--no-browser` prints a
   link). Then the test prompt, `pi --print 'Reply with just: ok'
   --no-session`, decides `Passed` or `Failed`; on a fail the report
   prints the two commands that fix it.
   pi picks its own model. The provider list is pi's own
   43 — per-provider options, environment variables, regional endpoints
   and extra config are in pi's
   [Providers documentation](https://docs.pi.dev/latest/providers).
   By hand inside pi:
   [Pi setup](#pi-setup-provider-auth--model-one-time).

### Install in local container, everything included

The one-command convenience: `provision-full` builds the container and
provisions it from the **local working tree** by default (tracked files —
uncommitted edits included; no push needed). `--repo <url>` installs from
a published GitHub repo instead (`--ref <tag|branch>` picks the ref —
push first, then gate). Either way loopback-only:

```console
$ ./localvm provision-full ribbeans

...
...
==> incus launch ribbeans (debian 13, incusbr0 NAT, 2 CPUs / 2G memory + 2G swap cap) — blank
    https forward: host https://localhost:8443 → container :443 (proxy device)
==> payload from the LOCAL working tree (git ls-files + deploy/inside-vm.sh)
...
    headless chromium launch OK
==> [11/11] start services
PROVISION OK (local)

The container 'ribbeans' is up — the proxy device is attached. Browse:
  https://localhost:8443/        (internal CA — accept the warning)
```

The container ships with the agent unconfigured. `provision-full` runs
unattended, so it skips the first run: nothing has asked for the first
superuser, Google or pi's key. Run it yourself, with the installer's
flags — it is on the agent's PATH, so there is nothing to cd into:

```console
ribbeansagent@ribbeans:~$ ribbeanssetup --base-url https://localhost:8443 --first-name Jane --last-name Doe --email jane@example.com --pi-provider zai
```

The key from `--pi-key` is stored for pi (a sign-in provider's login
runs here instead), then the test prompt's result is shown. What it does
is in
[The end of the install (`ribbeanssetup`)](#the-end-of-the-install-ribbeanssetup). By hand
inside pi: [Pi setup](#pi-setup-provider-auth--model-one-time).

Everything else — access via the proxy device, secrets, the scratch edit
loop, and the one-time [pi setup](#pi-setup-provider-auth--model-one-time)
(provider auth + model) — is the
[VM (test server)](#vm-test-server) section below.

### Run locally

This is for running the local test suite without provisioning a machine.
There is no local app stack: the web app + huey run on the VM/container;
locally only the test suites (and the agent) are supported.

Steps to get the test suite working on your machine:

1. Prerequisites:
   - Python 3.15+ with [`uv`](https://docs.astral.sh/uv/)
   - Node.js + npm
   - PostgreSQL
   - Redis
2. `./run init` — copies `.env.example` → `.env`, generates `SECRET_KEY`,
   creates + migrates the database, and builds the frontend; set
   `DB_PASSWORD` to your local postgres afterwards.
3. `./run test` — the suite runs (against the test database).

To create test users:

- Sign in without email/password: create a row + a one-time link —
  `./run djangomanage createuser You Name you@example.com --superuser`, then
  `./run djangomanage makeloginlink you@example.com`.
- Google login: `./run djangomanage addoauth google <client_id> <secret>`.
- Agent: point it at `INSTRUCTIONS.md` (the operating manual); start it
  with `./run pi`.

## Features
- **Agent-driven development** — a [pi](https://pi.dev)
  TUI
  edits a throwaway `scratch/` copy of the repo; you review, then
  `deployscratch` checks + deploys to `main/` (server auto-reloads). Start it with
  `./run pi` — in the container, `./localvm shell ribbeans` (as `ribbeansagent`)
  then `pi`. See
  [Edit → test → deploy workflow](#edit--test--deploy-workflow).
- **Async tasks + cron (Huey)** — Redis-backed background tasks and scheduled
  jobs via `huey.contrib.djhuey` (reusing the same Redis as the error rate
  limiter), run by the `ribbeans_huey` systemd unit on the VM. The reference
  app ships a daily "Fact of the Day" cron as the example (`docs/reference/`).
- **Nightly DB backups (same machine)** — automated physical Postgres backups
  ([pgbackrest](https://pgbackrest.org/), apt-installed) into a plain,
  unencrypted, self-contained `dbbackups/`
  **on the same machine as the database** — copying that one folder carries
  the whole backup; every backend deploy snapshots first. Running one now, listing,
  checking, restoring to a point in time — `docs/backups.md` is the source
  of truth.
- **Models management** — a superuser UI at `/manage/models` to browse, sort,
  inspect and edit any model's rows, with a per-row audit log
  (create/update/delete diffs). See [Models management (superuser)](#models-management-superuser).
- **User management** — `/users` CRUD + search, identity by `public_id` (never
  the integer `pk`), audit history, and Google social login. See
  [User management](#user-management) and [Google OAuth](#google-oauth-social-login).
- **File browser** — `/files` to browse and preview the repo filesystem in-app.
  See [Code viewer (superuser)](#code-viewer-superuser).
- **Uploads + fast downloads** — app files (FileField) store under `media/`;
  apps serve them through `djangoapp.media.serve_file`, which streams a
  `FileResponse` in dev and, behind caddy, hands the bytes off via an
  `X-Accel-Redirect` interception — caddy streams the file straight from
  disk, so the app process never moves upload bytes. File cleanup rides the
  tracked pair (`save_plus`/`delete_plus`); the reference app's Downloads
  feature (`docs/reference/`) is the illustration.
- **Git viewer** — `/git` to browse commits, view diffs, and inspect the
  uncommitted working tree. See [Code viewer (superuser)](#code-viewer-superuser).
- **Notifications** — `/notifications`: every user's badge, list, and browser
  (Web Push) delivery — rows live until deleted; pushes ride the user's live
  sessions (logout/GC cascade-drops them) via VAPID. See
  [Notifications](#notifications).
- **Structured logging** — one NDJSON line per record across the backend **and**
  frontend-reported errors (`/client-errors`, rate-limited via Redis), all
  `jq`-filterable. See [Logging](#logging).
- **Single-page Inertia + Vue frontend** — one build, sourcemaps emitted for
  offline row:col resolution; the app's tree under `frontend/src/app/`,
  framework pages under `frontend/src/system/pages/`.
- **Page width** — every page is capped at 72rem and centered on wide screens,
  navbar included, with no page code of its own (the rules live in
  `frontend/src/system/styles/main.scss`).
  - a diff runs the full window width
  - reading text in the markdown viewer wraps at 48rem, centered; standalone
    images, code, tables and diagrams span the page width
- **Design mockups** — throwaway superuser-only `/mockup/<page>` pages with
  a crosshatch overlay let you review a UI before it's built
  (the convention lives in `.pi/steer.md`; `/mockup/MockupTodos` ships as the
  permanent demo — see [Edit → test → deploy workflow](#edit--test--deploy-workflow)).
- **Golden theme** — a worked example for building a Bootstrap color theme (one shipped gold
  option with light + dark tokens, AA contrast and a colorblind review, plus five unshipped
  options). Start from [docs/golden-theme.md](docs/golden-theme.md) when making a new theme.

## VM (test server)

The whole loop can run on a Linux container (incus, instance `ribbeans`)
instead of your local machine; the workstation becomes just a browser.
This is the LOCAL test container: built from the local working tree by
default (loopback-only, no domain) — the published-ref + domain path is
[Install on your VM (production)](#install-on-your-vm-production).
The operator/agent surface is a shell, not the web — `pi` starts
the agent TUI. There is nothing to configure: all
container config is the tracked static template `deploy/template.env.txt` (zero
operator inputs — editing it is a repo edit). The one value that can be
set after provision is the site's origin: `set-domain`, by hand, rewrites
`BASE_URLS` in the installed env.

- **Secrets are generated on the VM at provision time**: `SECRET_KEY` +
  `DB_PASSWORD` (openssl) and `VAPID_PRIVATE_KEY` (web push — the P-256
  scalar minted by `deploy/gen-vapid.py`) all inside
  `inside-vm.sh provision`, which REFUSES if generated secrets are
  already installed — provisioning is build-only; re-provisioning a kept
   VM is unsupported (delete to rebuild). Provider auth lives in pi's own
   stores — `--pi-key` is written there, or an account login runs. The
   startup model is pi's own pick (by hand: `/login`, `/model` + Ctrl+S —
   see [Pi setup](#pi-setup-provider-auth--model-one-time)).
 - Database names are fixed (`ribbeans_db`/`ribbeans_user` from the env values)
   — one app per VM by design.

Then one command builds everything (2G memory cap, postgres + redis
localhost-only, caddy TLS, `/srv/ribbeans/main` (a `scratch/` sibling appears
when you run `./run createscratch` there), systemd units
`ribbeans_granian` + `ribbeans_huey` under the **less powerful `ribbeansapp` user**
— huey always enabled, `HUEY_WORKERS` ≥ 1 enforced at provisioning). The
incus instance is named `ribbeans`; the operator + agent user is
`ribbeansagent` — created on every image with passwordless sudo (an image
that ships its own `debian` user keeps it, unused) — and gets the `pi`
launcher on its PATH:

```bash
./localvm provision-full ribbeans   # builds and prints access + login steps
```

One hostname, one port — an incus proxy device attached by provision
forwards host `:8443` to the container's caddy (`:443`); no ssh anywhere.
The internal-CA cert means a click-through warning (the supported mode):

- **`https://localhost:8443/`** — the app, no forward to run:

  Login is Google OAuth (localhost is Google's dev redirect exception):
  register `https://localhost:8443/accounts/google/login/callback/` in the
  Google console. `ribbeanssetup` stores the credentials and prints the
  first superuser's link; by hand, store them on the container —

  ```bash
  cd /srv/ribbeans/main && ./run djangomanage addoauth google <client_id> <secret>
  ```

  — or issue a one-time link for an existing user (single use, 15-min
  expiry), then `promotetosuperuser <email>` to unlock admin pages:

  ```bash
  ./localvm runasapp ribbeans ./run djangomanage makeloginlink <email>
  ```

**Everything else happens in the container**: `./run createscratch` → `pi`
(from `./localvm shell ribbeans`) edits `scratch/` →
`./run deployscratch` (checks + deploy; migrate + service restarts when
backend changed, collectstatic when the bundle changed — frontend/docs-only
diffs take a lint/build + d2-check fast path). Before the first
`pi`, do the one-time provider auth + model setup —
[Pi setup](#pi-setup-provider-auth--model-one-time). The env on the
container is a single file all services share
(`/etc/credentials/ribbeans/.env.vm`, staged from the tracked
`deploy/template.env.txt` + the minted machine secrets).

Provisioning is **build-or-destroy**: it refuses when the container exists —
to apply changes, delete and rebuild (`./localvm backup ribbeans <message>` first if you
want a rewind point; `./localvm rewind ribbeans <name>` restores the whole machine).

```bash
./localvm delete ribbeans      # incus delete -f — destructive, no backup step; one already gone counts as deleted
```

The container's `.git` is its own history — copy anything you need off it
(tar/pg_dump via `incus exec`) before deleting. Plan + as-built:
`prompts/20261116-incus-migration.md`.

## Pi setup: provider auth + model (one-time)

The install stores `--pi-key` for pi (or runs an account sign-in) and
tries the test prompt; the report states the result and the command to
fix it — see
[The end of the install (`ribbeanssetup`)](#the-end-of-the-install-ribbeanssetup).
These are the same steps by hand.

1. **Get an API key** from a supported provider — Z.AI is the first
   provider this template supports. In the
   [Z.AI console](https://z.ai/manage-apikey/apikey-list) → **API Keys**
   → **Add API Key**. The key is shown in full only once — copy it
   immediately.

    ![Z.AI API keys console — Add API Key](docs/screenshots/pi/zai-api-keys.png)

2. **Sign in** — run `pi auth login zai --api-key`: pi asks for the key,
   you paste it. The report's sign-in command, shown when the install's
   test fails, is this same command. A provider that only signs in gets
   `pi auth login <provider> --no-browser` instead: pi prints a link.

3. **Check** — the test prompt,
   `pi --print 'Reply with just: ok' --no-session`: pi answers `ok` only
   once its credential is usable. The install already ran it once and
   printed `Passed` or `Failed`. pi picks its own model: for Z.AI
   `glm-5.3` at `low` today. To choose another one, do it inside pi —
   the steps are below.

### By hand, inside pi

The screenshots below show `glm-5.3-flash`; pi's own default today is
`glm-5.3`. The steps work for any model.

Run `pi` from terminal (on the VM/container; `./run pi` in local dev).
Freshly provisioned, the TUI is
unconfigured — extensions load, but the warning "No models available…"
and a footer reading `unknown` mean no provider is set up yet:

![pi at first start — no provider configured](docs/screenshots/pi/pi-start.png)

1. **Authenticate**: `/login zai` → paste the key:

   ![pi /login zai — provider filtered, API key saved](docs/screenshots/pi/pi-login.png)

   pi confirms: Saved API key for Z.AI. `Credentials saved to
   /home/ribbeansagent/.pi/agent/auth.json` (per user; never in the repo or
   the env).

2. **Select model**: type `/model` and type to filter — pick the
   model you want — then **Ctrl+S** on it saves it as the default
   model for new sessions:

    ![pi /model — typing fla filters to glm-5.3-flash](docs/screenshots/pi/pi-model.png)

3. **Thinking level**: `/thinking` opens the picker for the current
   model → **high** → **Ctrl+S** sets it as the startup default (the
   Z.AI models ship at **low**). Shift+Tab cycles thinking levels
   in-session, and a one-off override rides `pi --model <provider/model>`.

    ![pi /thinking — selecting high](docs/screenshots/pi/pi-thinking-select.png)

4. **Confirm**: pi prints "Default thinking level: high" and the footer
   line (bottom edge) reads `glm-5.3-flash • high` — the whole setup
   done:

    ![pi configured — Default thinking level: high, footer glm-5.3-flash • high](docs/screenshots/pi/pi-thinking.png)

A fresh session orients itself inline — steer.md is injected
automatically and the session reads `.pi/repo-map.md` first; no
background setup agent runs.

## Google OAuth (social login)

On the machine, the installer stores the credentials: `--google-key` and
`--google-secret` (see
[Install on your VM](#install-on-your-vm-production)). The client must
exist first, so register its redirect URI when you create it; the report
then repeats it:

```text
Google login is set
     Authorized redirect URL: https://your.domain/accounts/google/login/callback/
```

Both flags left off means Google sign-in is not set, and the report names
the by-hand command below:

```text
Google login not set. You may run `cd /srv/ribbeans/main && ./run djangomanage addoauth google <client_id> <secret>`
```

Credentials live in the database, not in settings or `.env`. The same
storage by hand — from the tree, and the way to change the credentials
later — register the Google app once, after the first `migrate`:

```bash
# leading space should be kept to avoid storing command in bash history
 ./run djangomanage addoauth google <client_id> <secret>
```

This creates (or updates) a `SocialApp` for `provider="google"` linked to the
current `SITE_ID`, with
`scope=["profile","email"]` and
`auth_params={"access_type":"online"}` — the equivalent of the old
`SOCIALACCOUNT_PROVIDERS` block. Re-run it to rotate credentials; no duplicate
row is created. It prints one JSON line: `message`, `redirect_uri` (the
callback to register) and `created`. This is for DEV or any deployment whose hostname Google
accepts — the test VM included, whose setup stores them.
Without Google sign-in, a one-time `makeloginlink` URL gets you in — see
[VM (test server)](#vm-test-server).

Other providers: exactly two lines in `djangoproject/settings.py` are
hardcoded to Google (the `INSTALLED_APPS` provider app and the CSP
`form-action` domain) — the full recipe, plus the signup gate, is in
[docs/social-login.md](docs/social-login.md).

## Sign in (one-time login link)

There is no email/password signup flow (Google login, once configured, is the
only self-serve one) and (in dev) possibly no Google login yet — sign in by
issuing a one-time link for an existing user.

On the machine, `ribbeanssuperuserloginlink` prints the oldest superuser's
name, email and one-time link (24 hours, single use) — and creates
nothing: `ribbeanssetup` created the first superuser. Later superusers are
ignored: the oldest is always the one served (example values):

```console
$ ribbeanssuperuserloginlink
Superuser: Jane Doe (jane@example.com)
Login link — valid 24 hours, single use:

  https://your.domain/login-with-secret/<key>/

Open it in your browser to sign in.
```

With no superuser on the machine, it says how to make one and exits 1:

```console
$ ribbeanssuperuserloginlink
No superuser exists. Create one by hand, then run this again:
  cd /srv/ribbeans/main && ./run djangomanage createuser <first> <last> <email> --superuser
```

By hand, for any existing user (e.g. one created with `createuser`):

```bash
./run python manage.py makeloginlink alice@example.com
```

Open the printed `/login-with-secret/<key>/` URL once — single use,
60-minute expiry (`--minutes N` to extend, 60 minimum), and only the SHA-256
of the key is stored. Superusers can also issue the same link from a user's
details page (`/users/id/<public_id>` → "Login link"), with 1 h / 8 h / 24 h
TTLs and a copy button.

Session lifetime is **sliding**: a session expires `SESSION_IDLE_DAYS`
after the user's last *successful* request (set in `.env` — required, no
silent default), not after login. `SessionIdleTouchMiddleware`
re-arms the deadline (amortized at half-life; 5xx responses don't extend
it), and huey's daily `clearsessions` purges expired sessions.

## Promote a user to superuser

Social-login users can't be superuser at creation. Promote an existing user by
email (matched case-insensitively; sets both `is_superuser` and `is_staff` so
`/admin` works):

```bash
./run python manage.py promotetosuperuser alice@example.com
```

Once promoted, that user can reach the management routes below.

## The user app (`ourapp/`)

`ourapp/` is a normal Django app (in `INSTALLED_APPS`). It ships with only the
landing page — you add your features there and in its frontend. Features are
split into modules (one per feature), never stuffed into one file:

- **Models** (`ourapp/models/`): one module per feature (`models/<feature>.py`),
  imported in `models/__init__.py` so Django finds them. Each concrete class
  subclasses `djangoapp.models.BaseModel`, which provides `public_id`, audit
  fields (`created_by`, `created_at`, `last_updated_at`, `last_updated_by`) and
  `get_absolute_url()`. Give each a docstring. Add/change a model →
  `./run djangomanage makemigrations ourapp`.
- **API** (`ourapp/views/`): one django-ninja `Router` per feature
  (`views/<feature>.py`); `views/__init__.py` combines them onto one `Router`
  and builds the single API via `make_ninja_api` (error handlers + CSRF guard
  ride along). Page responses render via Inertia
  (`InertiaResponse(request, "<Page>", {"props": …})`), data responses are
  pydantic schemas.
- **URLs** (`ourapp/urls.py`): mounts the ninja API at the project root, so each
  route is served at its literal URL — **including the landing page `/`**, which
  the app owns (the framework serves no home route).
- **Commands** (`ourapp/management/commands/`): seed/setup commands, one module
  per command.
- **Tests**: `ourapp/tests/` — flat, one file per feature + layer
  (`test_<feature>_<layer>.py`; layer = `models`/`views`/`commands`/`playwright`).
  Playwright files are tagged so `./run test` skips them and `./run playwrighttest`
  runs them.
- **Frontend**: one Vue+Inertia app. App code lives under
  `frontend/src/app/` (pages in `app/pages/<Name>.vue`, component name =
  path, e.g. `Home`); framework code lives under `frontend/src/system/`.

The app also has its own `README.md` (a brief feature catalog) and `docs/`
(one markdown file per feature, linked from the README). See
`.pi/steer.md` for the "Checklist — adding or changing a feature".

See `docs/reference/` for a complete copyable example (the **facts** feature —
a `Topic` + `Fact`, a seed command, two pages — and the **todos** feature — a
`Todo` owned by a `User`, one page).

## Models management (superuser)

Mounted under `/manage` (superuser-only; anyone else gets a 404). Lists every
concrete `BaseModel` subclass in `ourapp/` by class name, with its docstring and
browseable rows. A foreign-key cell links to the referenced row via that row's
`get_absolute_url()`.

<figure>
  <img src="docs/screenshots/models.png" alt="Models list" />
  <figcaption><code>/manage/models</code> — every model with its docstring and row count.</figcaption>
</figure>

<figure>
  <img src="docs/screenshots/model-rows.png" alt="Rows for one model" />
  <figcaption><code>/manage/models/&lt;model&gt;/list</code> — paginated rows, sortable by created/edited.</figcaption>
</figure>

<figure>
  <img src="docs/screenshots/row-detail.png" alt="Row detail with audit log" />
  <figcaption><code>/manage/models/&lt;model&gt;/id/&lt;public_id&gt;</code> — the row's columns and audit log.</figcaption>
</figure>

## Code viewer (superuser)

The navbar's single "Code" link — one surface for reviewing what changed
before a deploy. Both parts are superuser-only (anyone else gets a 404) and
read-only; the git side reads `main` (and `scratch/` when it exists), the
files side browses the repo's parent directory (so `main/…` paths are the
deployed truth) and previews files in-app — rendered markdown, highlighted
code, and images.

### Git viewer

<figure>
  <img src="docs/screenshots/git-uncommitted.png" alt="Uncommitted changes" />
  <figcaption><code>/git/uncommitted</code> — both worktrees' uncommitted files, as folder trees.</figcaption>
</figure>

<figure>
  <img src="docs/screenshots/git-commits.png" alt="Commit list" />
  <figcaption><code>/git/commits</code> — newest-first history; each entry links to its files.</figcaption>
</figure>

<figure>
  <img src="docs/screenshots/git-commit.png" alt="Commit detail" />
  <figcaption><code>/git/commits/&lt;sha&gt;</code> — the commit's changed files.</figcaption>
</figure>

<figure>
  <img src="docs/screenshots/git-diff.png" alt="Diff viewer" />
  <figcaption><code>/git/uncommitted/&lt;worktree&gt;/&lt;path&gt;</code> — one file's diff, side by side (same view at <code>/git/commits/&lt;sha&gt;/&lt;path&gt;</code> for committed files).</figcaption>
</figure>

### File browser

<figure>
  <img src="docs/screenshots/files.png" alt="File browser" />
  <figcaption><code>/files/&lt;path&gt;</code> — directory listing with breadcrumb and hidden-entry toggle.</figcaption>
</figure>

<figure>
  <img src="docs/screenshots/file-viewer.png" alt="File viewer" />
  <figcaption><code>/files/&lt;path&gt;</code> — rendered markdown with its heading outline; d2 diagrams (when present) get zoom controls (+/−/1:1 buttons, ctrl/cmd+wheel, pinch).</figcaption>
</figure>

## Edit → test → deploy workflow

The repo is `main/` (with `.git`); `scratch/` is a throwaway sibling (the
agent reaches it via `../scratch` — pre-approved in agentconfig). For every
change:

1. `./run createscratch` (from `main/`) — copy `main/` (minus caches/build output)
   into a fresh `../scratch/`, sharing `main`'s `.git` (main's HEAD is frozen
   as the `scratch-baseline` ref), and bootstrap its env incrementally
   (`uv sync` + `npm install` over hardlink-copied `.venv`/`node_modules`).
2. Edit `../scratch/` — then review the changes against `main/` in the
   [code viewer](#code-viewer-superuser) (its uncommitted page shows both
   worktrees side by side).
 3. `./run deployscratch` — **run from `main/`, never from scratch's own
    `./run` (it refuses)**. The check battery: ruff + mypy + `ourapp` tests +
    frontend lint/type-check/build (the fast loop: the framework suite and
    Playwright stay in `main/`; frontend/docs-only diffs skip the backend
    battery — lint/build + d2 fence checks only). Must finish green.
    When scratch edits touch framework files (outside `ourapp/` + the app's
    `frontend/src/{pages,components,schemas,styles}/`), it also runs the
    tagged `scratch-test-subset` smoke tests. Run `checkframework1` in
    `main/` for the full gate.
4. the same command's tail — deploy `../scratch/` into `main/` (never
   overwriting `main/.env`; on the VM: backup + migrate + granian/huey
   restart when backend code changed, collectstatic when the bundle
   changed). This does **not** commit.

Mid-build UIs are reviewed as **mockups**: throwaway superuser-only
`/mockup/<page>` routes rendered with a crosshatch overlay, so a design is
visible in the real app before it's built (the convention lives in
`.pi/steer.md`; the repo ships `/mockup/MockupTodos` as the permanent demo —
append `?final=1` for its hatched-off "graduated" look).

<figure>
  <img src="docs/screenshots/mockup-todos.png" alt="Todos as a mockup" />
  <figcaption><code>/mockup/MockupTodos</code> — the todos page as a mockup: same markup, crosshatch overlay marks it unfinished.</figcaption>
</figure>

<figure>
  <img src="docs/screenshots/todos-final.png" alt="Todos finished" />
  <figcaption>the finished look it graduates to.</figcaption>
</figure>

In dev the server auto-reloads `main/` after a deploy, so the user sees the
change live. Commit in `main/` as a separate step when ready.

## User management

Users are managed under `/users/` (`djangoapp/views/users.py`). Every management
route requires a superuser; anyone else gets a 404. A user's identity in every
URL and response is `public_id` (a URL-safe UUID7); the integer `pk` is never
sent to clients. Trigram search (`/users/api/search?q=`, similarity across
first/last name + username) backs the list's jump-to-profile box;
`/users/edit/<public_id>` edits, and `/users/history/<public_id>` shows the
audit trail.

<figure>
  <img src="docs/screenshots/users.png" alt="User list" />
  <figcaption><code>/users/list</code> — paginated roster (25/page) with its jump-to-profile search.</figcaption>
</figure>

<figure>
  <img src="docs/screenshots/user-detail.png" alt="User details" />
  <figcaption><code>/users/id/&lt;public_id&gt;</code> — profile; superusers get the admin panel (edit, login link, log out everywhere, history).</figcaption>
</figure>

A superuser can't clear their own `is_superuser`/`is_active`, so the active
superuser count can never fall to zero through the UI.

New-account creation is gated by `SocialAccountAdapter.is_open_for_signup`
(`djangoapp/adapters.py`, default: open) —
[docs/social-login.md](docs/social-login.md) has the details and example
allowlist/denylist policies.

## Notifications

Every user's notifications live at `/notifications` (page + API), surfaced by
the notification count on the navbar — a link to the page, sitting before the
account menu (icon + caret; the dropdown carries Profile / Logout). Any view
or Huey task records one with `Notification.record(...)`, which (on commit)
enqueues the Web Push fan-out as its own task — push-service HTTP never runs
inline in a request.

- Checkbox selection with bulk Mark read / Delete
- Pagination with 50 rows per page
- filters the list by message kind, via `?kind=`
- Rows are stored till the user deletes
- Browser (Web Push) delivery sends to each logged in browser.

<figure>
  <img src="docs/screenshots/notifications.png" alt="Notifications list" />
  <figcaption><code>/notifications</code> — the user's list: mark read, delete, clear, and the browser-push card.</figcaption>
</figure>

## Commands

App/dev via the `run` script: test suites + agent on the dev machine; the
web app itself runs only on the VM/container.

### `run` — setup and agent

- `./run init`
- `./run pi`
- `./run ribbeanssetup` — a first-run command: first superuser, Google login and a report of the commands that follow
- `./run ribbeanssuperuserloginlink` — a first-run command: a fresh login link

### `run` — checks

- `./run test`
- `./run typecheck`
- `./run lintfix`
- `./run playwrighttest`
- `./run screenshots`
- `./run checkframework1`
- `./run checkframework2`
- `./run checkmarkdownd2`

### `run` — scratch loop

- `./run createscratch`
- `./run checkscratch`
- `./run deployscratch`
- `./run cleanscratch`
- `./run postdeploychecks`

### `run` — backups

- `./run backupdb`
- `./run restoredb <set>`

### `run` — passthroughs

- `./run djangomanage <command…>` — e.g. `./run djangomanage makemigrations`
- `./run python <args…>` — e.g. `./run python manage.py …`

User/management commands, via the passthrough:

- `./run djangomanage createuser <first> <last> <email> [--superuser]`
- `./run djangomanage listusers [--page N] [--superusers]`
- `./run djangomanage makeloginlink <email>` (one-time login URL)
- `./run djangomanage promotetosuperuser <email>`
- `./run djangomanage addoauth <provider> <client_id> <secret>` (one JSON line, with the redirect URI to register)

### Test-VM lifecycle

Test-VM lifecycle via `localvm` (root; every command names its instance —
`volatile-test-machine` is checkframework2's disposable one, `ribbeans` the persistent local one):

- `./localvm provision-blank <instance> [--release …]` (launch-only, for the curl|bash install)
- `./localvm provision-full <instance> [--repo <url>] [--ref <tag|branch>]` (default: the local working tree; `--repo` runs the curl|bash for you — published)
- `./localvm delete <instance>`
- `./localvm shell <instance>`
- `./localvm backup <instance> <message…>`
- `./localvm rewind <instance> <snap>`
- `./localvm portforward <instance>`
- `./localvm runasapp <instance> <cmd…>` (the sanctioned hop for commands that must run as the ribbeansapp user, e.g. the file-writing `./run djangomanage collectstatic`)


## Logging

The whole app — backend **and** frontend-reported errors — emits one
**JSON object per line** (NDJSON) so the stream is `jq`-filterable. Configure
it once in `djangoapp/logging.py`; `LoggingContextMiddleware` (in
`djangoapp/middleware.py`) binds per-request context.

### Backend

Every logger flows through one structlog `ProcessorFormatter`, so Django's own
loggers (`django.request`/`django.security`), third-party libs (allauth,
ninja, …) and our code all come out with the same shape. Import the logger from
`djangoapp.logging`, never `structlog` directly. Pass key/value fields (not an
f-string) so each line stays `jq`-filterable:

```python
from djangoapp.logging import get_logger

logger = get_logger(__name__)
logger.warning("files fetch failed", path=path, error=str(exc))  # recovered problem
try:
    risky()
except Exception:
    logger.exception("unhandled", method=request.method)  # structured traceback
```

`LoggingContextMiddleware` binds `method`, `path`, `user_public_id`, `username`
onto every line in a request (the integer `pk` is never logged). `exception` is a structured list of stack frames (local variables redacted), not a trailing string.

```bash
jq 'select(.level=="error")'
jq 'select(.logger=="client")'                              # frontend-reported errors
jq 'select(.event=="http request" and .user_public_id=="<id>")'
```

### Frontend errors

Uncaught browser errors are captured globally (`window error`,
`unhandledrejection`, Vue `errorHandler`) by `frontend/src/system/utils/clientError.ts`
and POSTed (async, `await`ed) to `/client-errors`, which logs them on the
**`client`** logger (`source=client`). Each report carries the browser source
location (`client_filename`/`client_lineno`/`client_colno`, resolvable against
the emitted sourcemap), `url`, `user_agent`, Vue's `info` hint, and the
reporter's `public_id`; the backend re-derives the authoritative identity from
`request.user` (never the body) and accepts anonymous reports (`user=null`). A
`navigator.sendBeacon` fallback fires on `pagehide` only while a POST is in
flight, so an error caught right before navigation isn't lost (and isn't re-sent
once delivered). Redis is a hard dependency for the rate limit (an hourly
budget per authenticated user; all anonymous reporters share one bucket):
`REDIS_URL` (required) + `CLIENT_ERROR_RATE_LIMIT` (required, a valid int
above 0; 50 per hour in `.env.example`) drive it, and if redis is unreachable
the endpoint **fails
closed** (500 — the redis error propagates to the global handler) rather than
accepting an unbounded stream.

```bash
jq 'select(.source=="client")'        # every frontend-reported error
jq 'select(.source=="client" and .user_public_id=="<id>")'
```

Sourcemaps are emitted in every build (`vite.config.js` `sourcemap: true`) for
offline/server-side row:col resolution; the serving layer must deny `*.map`
under `/static/djangoapp/` so they never reach clients.

### Searching captured errors

Backend errors, huey failures, and frontend-reported errors are all captured
as NDJSON in the journals (`ribbeans_granian`, `ribbeans_huey`) and can be queried with
[miller](https://miller.readthedocs.io) (`mlr`) straight off `journalctl` —
streaming, no intermediate files. Inside the VM:

```bash
# every error for one user — backend AND frontend, both units in one pass
journalctl -u ribbeans_granian.service -u ribbeans_huey.service -o cat --since=-1h \
  | grep '^{' \
  | mlr --jsonl filter '$level=="error" || $source=="client"' \
    then filter '$username=="<username>"' \
    then cut -o -f timestamp,source,level,event,client_message
```

Minified frontend stacks (`main-<hash>.js:line:col`) decode back to source
with `frontend/scripts/decode-stack.mjs` against the build's sourcemaps. The
full cookbook — per-origin queries, groupings, decoding, a real sample corpus
in `docs/errors/` — is in [docs/logging.md](docs/logging.md).

## Layout — what the VM (and provisioning) creates

One tree, rooted at `/` of the test VM — everything provisioning
creates/touches. `/srv/ribbeans/main` is this repo (deploy/install.sh's
clone-built tarball lands it, phase 2). The phase-by-phase version (who
creates what, when) lives in `deploy/inside-vm.sh`'s header.

```text
/                              the test VM — everything provisioning creates/touches
├── etc/
│   ├── credentials/ribbeans/.env.vm      THE env file — every unit + ./run source it
│   │                                     (the tracked deploy/template.env.txt + minted
│   │                                     secrets; root:ribbeansapp 640)
│   ├── systemd/system/
│   │   ├── ribbeans_granian.service      web server (ASGI via uv, User=ribbeansapp)
│   │   ├── ribbeans_huey.service         background/cron tasks (User=ribbeansapp)
│   │   ├── ribbeans_pgbackrest.service   nightly DB backup shim (fires
│   │   │                                 `./run backupdb` — the logic lives in ./run)
│   │   └── ribbeans_pgbackrest.timer     fires it 00:00 UTC (Persistent
│   │                                     catch-up after downtime)
│   ├── pgbackrest/pgbackrest.conf      stanza `ribbeans` → the dbbackups/ repo
│   ├── caddy/
│   │   ├── Caddyfile                   stock config + the "import sites/*.caddy" line
│   │   └── sites/ribbeans.caddy          the app's TLS site — loopback :443 + /static/*
│   ├── redis/redis.conf                stock config + the maxmemory/noeviction block
│   ├── ssh/sshd_config                stock config + the hardening block (VMs only)
│   ├── sysctl.d/99-swap.conf           swappiness (with /swapfile + the fstab line)
│   └── sudoers.d/90-ribbeans-ribbeansagent  the agent's passwordless sudo
├── usr/local/bin/
│   ├── pi                         the agent launcher (baked from deploy/pi.sh —
│   │                               pure delegation to ./run pi; shadows npm's pi)
│   ├── ribbeans-banner           the agent's shell banner: health + the pi hint
│   ├── ribbeanssetup,             the first-run commands (installed from deploy/*.sh,
│   │   ribbeanssuperuserloginlink same delegation: the first superuser and Google from the
│   │                              installer's flags, and the report; a fresh login link)
│   ├── uv, uvx                    system-wide uv (python envs, on every user's PATH)
│   ├── pgbackrest                 DB backup tool (apt; plain-file repo)
│   └── fd                         symlink → fdfind (Debian's binary name)
├── srv/ribbeans/
│   ├── main/                      THIS REPO, seeded from the tracked tree (own git
│   │   │                          repo; first commit = provisioned baseline)
│   │   ├── run                    command dispatcher (`./run <cmd>`)
│   │   │                          (`./run help` lists all; no args also prints help)
│   │   ├── djangoproject/         project config, not app logic
│   │   ├── djangoapp/             the reusable framework app (ships with the template)
│   │   │   ├── models/            User/UserHistory/Notification/LoginKey models
│   │   │   ├── views/             users, files, git viewer, notifications, client-errors
│   │   │   ├── management/commands/    users: createuser, listusers,
│   │   │   │                           promotetosuperuser, makeloginlink;
│   │   │   │                           oauth: addoauth;
│   │   │   │                           ops: baseurls, dbstate, generatesdk,
│   │   │   │                           backupmarker
│   │   │   └── templates/ static/      server-rendered shells + built frontend assets
│   │   ├── ourapp/                YOUR app — the one the template exists for
│   │   │   ├── views/             your pages (home page ships as the placeholder)
│   │   │   ├── tasks.py           your huey tasks (one file per feature)
│   │   │   └── urls.py apps.py migrations/ tests/ docs/
│   │   ├── frontend/              Vue 3 + Inertia SPA (vite build → djangoapp/static)
│   │   │   ├── src/main.ts        entry: Inertia + router + push service wiring
│   │   │   ├── src/app/           YOUR tree: pages/ (auto-globbed; component
│   │   │   │                      name = path), components/, styles/
│   │   │   └── src/system/        framework pages/components/schemas/styles/icons/utils
│   │   ├── .pi/                   pi CLI config: permissions allowlist, extensions,
│   │   │                          steer.md + repo-map.md, agents
│   │   ├── deploy/                guest-side scripts (inside-vm.sh, …)
│   │   └── dbbackups/             pgbackrest repo — plain unencrypted backup sets +
│   │                              WAL archive (nightly; runtime data, gitignored +
│   │                              rsync-excluded like media/)
│   └── scratch/                   throwaway agent edit copy (createscratch/deployscratch)
├── usr/local/share/playwright-browsers/
│                                  one shared browser cache for all users (outside
│                                  /srv/ribbeans: localvm copies .vmcache/ in)
├── var/lib/postgresql/            ribbeans_db + ribbeans_db_test (role ribbeans_user) — the
│                                  databases provisioning creates from the env values
├── home/ribbeansapp              the less-powerful app user's home (nologin; runs the units)
├── home/ribbeansagent            the operator: pi's credentials, the .bashrc banner hook
└── also on PATH: node 24 LTS (NodeSource apt) + the pi CLI (npm -g) — the operator is
   ribbeansagent, member of group ribbeansapp, full sudo
```

## Testing

Three tiers:

- **`deployscratch`** — the ONE command, run from `main/` once per edit batch:
  - ruff + mypy over the whole codebase, `ourapp`'s own tests only, and the
    frontend lint/type-check/build — unless the diff is frontend/docs-only,
    which takes the fast path (lint/build + d2 fence checks)
  - skips the framework suite and Playwright (those run in `main/`) — unless
    the edit touches framework files (outside `ourapp/` + `frontend/src/app/`),
    which adds the tagged `scratch-test-subset` smoke tests
- **`checkframework1`** — the full gate, run in `main/`. ruff + mypy + the whole backend
  suite + frontend lint/type-check + Playwright, then two scratch-overlay cycles —
  the **project tier** (test app + `RUN_PROJECT_TESTS=1`: real models/git/files, under
  coverage) and the **reference tier** (`docs/reference/` + its own tests, validated for
  its own sake — not measured). Stages 1-3 run under coverage and merge into one
  `report -m` + `htmlcov/` — the testapp scratch's `djangoapp/` folds onto main's via
  `[tool.coverage.paths]`; the overlay `ourapp/` is exercised but never measured.
  The merged total is ratcheted with --fail-under, fails the gate on any regression — raise it when coverage improves, never lower it.
- **`checkframework2`** — the deployment gate (destructive to its own
  `volatile-test-machine` instance ONLY — every other instance is untouched). The host rebuilds
  `volatile-test-machine` from scratch
  (`./localvm provision-full volatile-test-machine --no-forward` — local tree by default), then runs
  the in-container gate (`ops/checkframework2.py`, run as
  `uv run --no-sync python -m ops.checkframework2`) over one incus exec — the gate's exit code is the verdict. The
  gate:
  - refuses any non-loopback install first (the container's installed `BASE_URLS`:
    a public origin means real data — the battery's testapp overlay, smoke
    superuser, and live-DB restore never touch such a VM)
  - replaces the VM's `ourapp/` with the Books test app
  - smokes the live stack over HTTPS on the VM's loopback (login link →
    session, superuser gates, agent + `pi`-launcher readiness)
  - runs the agent's full scratch cycle as ribbeansagent:
    `createscratch` (with both refusal guards) → marker edit →
    `deployscratch` provably live (marker served after the granian restart) →
    `cleanscratch`

The **test app** (`djangoapp/tests/testapp/`) is a fixture: a complete `ourapp/`
with models exercising every field kind + both FK types, plus the gate's home
and media endpoints. The **reference app** (`docs/reference/`) is the user-facing
example, same format, shipping its own tests. Both are excluded from ruff/mypy
(they're only valid when overlaid onto `ourapp/`).

The README's committed screenshots ([docs/screenshots/](docs/screenshots/)) come
from a fourth, `screenshots`-tagged Playwright pass that self-gates on the
`GENERATE_SCREENSHOTS` env var: `./run test` never collects it (it carries the
`playwright` tag), `./run playwrighttest` collects it as skips, and `./run
screenshots` (which sets the var) runs it. The models-management shots need the
testapp overlay — [docs/screenshots/README.md](docs/screenshots/README.md) has the
recipe.

