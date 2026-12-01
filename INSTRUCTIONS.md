Use README.md as basic reference.

## Source of truth

`.pi/steer.md` is the source of truth for agent rules. Other md files
derive from it — restate or expand, never invent rules. Where steer
delegates a topic to a dedicated doc (diagrams → `docs/d2.md`, logging
→ `docs/logging.md`, test debugging → `docs/debugging-tests.md`), that
doc is the source instead. A rule missing from its source is drift:
add it there first. Derived files add examples and mechanics — never
obligations, permissions, or prohibitions.

## Environment files
Dev env config lives in root `.env` (gitignored), copied from `.env.example`.
The test VM has NO operator env file: its whole config is the tracked static
`deploy/template.env.txt`, which `inside-vm.sh provision` validates, installs
to `/etc/credentials/ribbeans/.env.vm`, and extends with the three minted
machine secrets. The machine secrets are never hand-filled: on the VM,
`SECRET_KEY` / `DB_PASSWORD` / `VAPID_PRIVATE_KEY` are all generated at
provision time (`SECRET_KEY`/`DB_PASSWORD` via openssl; `VAPID_PRIVATE_KEY`
via deploy/gen-vapid.py — run by inside-vm.sh provision, which refuses if
generated secrets are already installed — build-only); in dev, `./run init`
generates `SECRET_KEY` and `VAPID_PRIVATE_KEY`, and `DB_PASSWORD` is the
local postgres password. The agent's provider auth lives in pi's own
stores — written by the first run from `--pi-key`, by pi's own login for
an account provider, or by hand (`/login`) — and the startup model is
pi's own pick (`/model` + Ctrl+S); neither is in the env files.

## MAINTAIN-CONSISTENCY markers

Some files must be edited together — a key added to one must land in its
twin, a list in one must match another's. Every such file carries a
`MAINTAIN-CONSISTENCY <group>` comment near its end (JSON files carry it as
a fake key). Before finishing a change that touches a marked file, grep the
repo for its group marker (`rg 'MAINTAIN-CONSISTENCY <group>'`) and make
every twin edit in the same change.

Do not run commands like:
```bash
python3 << 'EOF'
...
```
Create the file, run it. I will delete them later. Or the agent will interpret it as a series of bash commands and wait for my approval.  
Create the file inside the project dir or my agent will pause and wait for my approval.  

Run uv command instead of running python/python3 directly.

Announce any `rm` before running it — deletions are never silent.
When opening or sharing the app's URL, prefer `https://localhost:8443/` over `http://localhost:8443/` — https is the deployed origin (the container's proxy device), some features may be https-only.

## In-VM scripts
Any command that runs inside the container — incus-exec'd from the host or
curl|bash'd by the operator — longer than two lines lives as a NAMED
FUNCTION in a script with a dispatcher at the bottom; call sites stay
one-liners. The banned forms (inline `bash -c` string blobs, `declare -f`
embedding — the "Wrong" examples below) stay banned; the rule is the
regression guard. Where a
function lives depends on its role:
- `localvm` (repo root) — the local test containers' interface: every
  command names its instance (`volatile-test-machine` = checkframework2's
  disposable one) —
  the HOST driver (`./localvm provision-full <inst>|provision-blank|delete|shell|…`)
  and `runasribbeans <inst> <cmd…>`, the run-as-ribbeans hop.
- `deploy/install.sh` — the production entry: curl|bash'd as root inside a
  fresh VM; checks the operator's flags, builds the payload from a
  published git ref, execs the provisioner, then starts the first run
  with those flags. Owns the repo identity (`repo_url`).
- `ops/checkframework2.py` — the testing battery only (checkframework2's
  in-container gate; run in-container as `uv run --no-sync python -m ops.checkframework2`).
- `deploy/inside-vm.sh` — the whole-script exception: the provisioner,
  exec'd once by whichever entry ships its payload (the MAINTAIN-CONSISTENCY
  vm-payload notes own the entry contract). Its `playwright` entry owns the
  headless shell's prerequisites.

**Wrong** — inline `bash -c` string blob (nested `python -c` grows a `\"`
per level, no editor support):
```bash
incus exec ribbeans -- sudo bash -c \
  "systemctl is-active ribbeans_granian.service ribbeans_huey.service && curl -fsSk -o /dev/null https://localhost/ && journalctl -u ribbeans_huey.service -n 5"
```

**Right** — the body lives in the matched guest-side script; call sites are
one-liners:
```bash
# deploy/inside-vm.sh — a repo edit lands the function there (ordinary shell,
# lintable, reusable; fake-smoke-app is illustrative):
fake-smoke-app() {
  systemctl is-active ribbeans_granian.service ribbeans_huey.service
  curl -fsSk -o /dev/null https://localhost/
  journalctl -u ribbeans_huey.service -n 5
}

# …and every call site becomes:
incus exec ribbeans -- sudo bash /srv/ribbeans/main/deploy/inside-vm.sh fake-smoke-app
```

(The Python gate modules follow the same shape: step functions in
`ops/checkframework2.py`, not inline blobs.)

**Wrong** — re-typing the env/cwd/PATH dance for every app command:
```bash
incus exec ribbeans -- sudo -u ribbeans -H bash -c \
  'set -a; . /etc/credentials/ribbeans/.env.vm; set +a; cd /srv/ribbeans/main; ./run djangomanage makeloginlink <email>'
```

**Right** — one command as the ribbeans user goes through `localvm`'s
`runasribbeans` wrapper (env sourced, repo cwd — the dance lives in the
wrapper, not at the call site):
```bash
./localvm runasribbeans ribbeans ./run djangomanage makeloginlink <email>
```

**Right** — a whole guest-side job (decisions included) lives in one
script; the host call site is a one-liner with zero host-side probing:
```bash
# inside-vm.sh playwright-prereqs: platform table, override keys, headless shell,
# system libs, a launch check:
incus exec ribbeans -- sudo bash /srv/ribbeans/main/deploy/inside-vm.sh playwright-prereqs
```

**Wrong** — unreadable: three operators deep (`-n`, `||`, a grouped
`{ …; }`) before you know what happens when it's empty:
```bash
[ -n "$full_backup" ] || { echo "REFUSING: no full backup in the ribbeans stanza yet" >&2; exit 1; }
```

**Right** — the positive multi-line guard reads top-to-bottom: empty →
refuse → stop. Applies to every hard-fail check in `run`/
`localvm`/`deploy/*.sh`:
```bash
if [ -z "$full_backup" ]; then
  echo "REFUSING: no full backup in the ribbeans stanza yet" >&2
  exit 1
fi
```

**Wrong** — cramming several params onto a continuation line (which flag
sits where? diffs and reviews read per line):
```bash
incus exec ribbeans -- sudo -u postgres pgbackrest --stanza=ribbeans --set=2026-10-02-000010F \
  --type=immediate --target-action=promote restore
```

**Right** — if a command must split, one param per line:
```bash
incus exec ribbeans -- sudo -u postgres pgbackrest \
  --stanza=ribbeans \
  --set=2026-10-02-000010F \
  --type=immediate \
  --target-action=promote \
  restore
```

**Wrong** — three statements semicolon-chained on one line: the loop's
body and bounds hide, and it waits FOREVER if the cluster never comes up:
```bash
until sudo -u postgres pg_isready -q; do sleep 1; done
```

**Right** — the loop wears its shape (indented body) and is bounded: a
try counter fails loudly after 60s instead of hanging:
```bash
local tries=0
until sudo -u postgres pg_isready -q; do
  tries=$((tries + 1))
  if [ "$tries" -ge 60 ]; then
    echo "FAILED: postgres not ready after 60s" >&2
    return 1
  fi
  sleep 1
done
```

Two lines or fewer may stay inline at the call site. Functions run under
`set -euo pipefail` — the function's exit code is the incus call's
exit code, which call sites gate on (`if ! incus exec ribbeans -- … agent-browsers; then …`).

## aihere
If I mention `aihere`, grep for `aihere` in whole codebase except `.idea`, copy all of them into some todo list. They may not be comments — a marker can sit on any line of any file (code, strings, docs); treat the line it's on (plus its surroundings) as the instruction. The comments are instructions to modify the codebase. If you have lines with aihere in context and I mention aihere again, look at the new instances. Never remove the comments before addressing them. If you are not implementing them, write them down in existing md file.

## Prompts
They are present in `prompts/` directory and have a filename format of `yyyymmdd-slug-slug.md`.

I will write brief requirements by hand. I will then want you to prepare a detailed plan and then checklists. Append to my handwritten contents.

Add tests in checklist as soon as possible after implementing them.

Before you mark something as complete in your todo, ensure the checklist items are crossed out. Only then proceed.

When I ask you act, add checklist items into your todo before implementing.

Don't add `aihere` to headings or citations. 
You have created examples like `#### Phase 22: Code Refactoring (aihere items)` and `- [x] Add `_modelname()` method to  [aihere-modelname-method] [djangoapp/models.py:197-213]`
In both places `aihere` is just adding noise.

Nest stuff
Instead of:
```markdown
- [ ] Added .clean() to class A
- [ ] Added .clean() to class B
- [ ] Added .clean() to class C
```

Have
```markdown
- [ ] added .clean() to
    - [ ] class A
    - [ ] class B
    - [ ] class C
```

## Backend
Ensure that functions are imported correctly. When introducing new symbols to a file, always ensure its imported.  
Imports must be at top of the file, except to solve circular import problems. If you import somewhere but the top, explain why with a comment. Dont just do `# noqa: PLC0415` and leave it.

Dont write inane docstrings. Explain why, not what.

Annotate inputs and outputs of all python functions you write.  

When I ask you to remove a python function, delete all usages and import too.  

Keep my TODOs and commented code. Do not reformat.
Keep my comments. Do not delete till I explicitly ask you.

If a user cannot access a resource due to `model.method()` then they should get a 404 error.

If we have to suppress both mypy and ruff in a single like do `# type: ignore[no-untyped-def] # noqa: ANN002, ARG002, ANN003` instead of `# noqa: ANN002, ARG002, ANN003 # type: ignore[no-untyped-def] `

When adding suppressing comments like ` # noqa: C901` add `# noqa: C901 # function too complex: 11`. Instead of `noqa: E501` write `noqa: E501 let comments exceed line width`. Explain why this particular line needs linting suppression.

Do not edit pyproject.toml tool.ruff.lint.ignore to suppress errors.

Use `./run python` to run python commands. Or it will interrupt my workflow.  

You must not allow `.pk` and `.id` to be sent to client. It is an unacceptable leak. Send only the designated public ids (which may be the pk) to client. All url paths and api responses use public ids.

### Tests
We need docstrings like:
```
class SomeTests(TestCase):
    """A title-like line

    Brief explanation. More why than what

    Common characteristics. One line per method in correct order.
    - method1, whats being asserted, one line
    - method2, whats being asserted, one line
    - ....


    Tests verify correct pydantic model type, field name, value, and choice title when applicable.
    """
    def method1():
        "method1, whats being asserted, maybe in more detail"
        ...
    
    def method2():
        "method2, whats being asserted, maybe in more detail"
        ...

# example class:
class RowUpdateValueSerializerTests(TestCase):
    """Tests for ROW_VALUE_SERIALIZERS dictionary functions.

    Tests use dictionary lookups: ROW_VALUE_SERIALIZERS[type(field)](field, value)

    Returns RowUpdate*Value pydantic models for row column display:
    - CharField: RowUpdateCharValue or RowUpdateCharChoiceValue (with value_title)
    - TextField: RowUpdateTextValue
    - IntegerField: RowUpdateIntegerValue or RowUpdateIntegerChoiceValue (with value_title)
    - BooleanField: RowUpdateBooleanValue
    - DecimalField: RowUpdateDecimalValue (value as string or None)
    - DateTimeField: RowUpdateDatetimeValue (value as ISO string or None)
    - FileField: RowUpdateFileValue (value as dict or None)
    - ForeignKey: RowUpdateForeignKeyValue (value as dict with id/title or None)

    Tests verify correct pydantic model type, field name, value, and choice title when applicable.
    """
```

In the bullet list, if two adjacent lines seem similar, in one line, mention whats different than previous line.

Method docstrings follow the same shape — a one-line summary, then one
bullet per asserted outcome, stating briefly and broadly what is
asserted. No single-line docstrings, no prose paragraphs:

```python
def test_expired_token_refuses(self) -> None:
    """An expired token is rejected instead of renewed.

    - the token row still exists, now past expires_at
    - redeeming returns None and marks nothing used
    - the refusal is the expiry guard's own, matched by its message
    """
```

Error assertions match the error's content, not just its class:
`assertRaisesRegex`, never a bare `assertRaises`. A class-only assert
passes for any stray error of that class; the regex pins the raise to
the code under test:

```python
with self.assertRaisesRegex(ValueError, r"^close_session refused: no active session"):
    close_session(request, None)
```

When adding/editing tests, keep method and class docstrings up to date.

## Comments and markdown

Comments and markdown are for humans first. The rule covers:

- comments — shell, Python, TypeScript, config files
- markdown — steer.md, docs/, `.pi/agents/`, prompts

It binds prose you write or edit; the keep-my-comments rules above still
govern the operator's existing text.

Rules:

- listings become points — one item per line, each duty its own bullet;
  never pack them into parentheticals inside one sentence
- a paragraph that mixes distinct rules (mechanics, evidence, timing)
  splits into points

Cutoffs (the unit is the sentence/bullet/paragraph — lines wrap at ~72-78
chars and carry no signal):

- one sentence: ≤ 25 words; past that it carries multiple ideas — split
- one bullet: ≤ 50 words, max 2 sentences; past that, promote its parts to
  sub-points or separate bullets
- ≥ 3 enumerable items (parentheticals, comma chains) → points, however
  short — structure beats count
- ≥ 2 distinct rules in one paragraph → split, regardless of length
- noun-phrase inventories (duty labels, file lists) stay inline — the
  cutoffs bind clauses and rules, not short lists

Counterexamples (both fixed in steer.md):

- `reviewer-correctness (spec-vs-code drift, API contract, edge cases), reviewer-conventions (doc-claims-vs-code, style), reviewer-trace (…)` — three reviewers packed into one sentence with parenthetical duty lists
- a Stage-5 bullet running the resume call, the evidence rule, and the
  launch timing in one paragraph — each rule now sits on its own point

## Frontend
Do not introduce inline css or Vue scoped styles. Feature rules go in their own module `app/styles/<feature>.scss`, side-effect imported by that feature's pages; only app-wide rules go in `app/styles/app.scss` (below the append marker). Framework rules in the system stylesheets.
Do not create `<a href='#'>...` with click handlers till I explicitly ask you.  
Do not run `npm run build-only` except when I explicitly mention.  
Use `await` with `try/catch`, not `.then(…).catch(…)` chains.  

After changes to TS/JS files, run these lint commands and iterate till it reports zero errors.

When you run npm commands, do not `cd ..` or it will cause my harness to interrupt me. If you must, know the pwd and `cd <absolute_path>` instead of `cd ..`

`npm run dev` shouldn't be run from an agent since it does not terminate.

Every client-side HTTP call must go through the framework's `utils/http.ts` (`postJSON`/`getJSON`/`streamPost`), be wrapped in `try/catch`, call `showErrorToast(e, fallback)` in the catch, and parse the response with a zod schema when the page has one. No silent `console.error`, no bare `catch {}` that swallows the error, and never `throw` after toasting (it double-toasts via the global handler). Form submits are the exception pattern: rethrow anything that is not a `NinjaError` (`if (!(e instanceof NinjaError)) throw e`), surface field errors via `childForPath` — `main.ts` toasts `NinjaError` globally.

## Linting
I have added linting commands in backend and frontend. When I ask you backend changes, run first backend lint command, make fixes and then run same command till it passes. Do not report something is fixed till the command succeeds. Then run second lint command the same way. Ensure all lint commands are done.  
Commands in this section should be considered safe.   
Never give up on a lint by claiming its a preexisting issue. You are always given a successfully linting codebase. You must fix it.  

### Backend
After changing Python/Backend code, run these in order:

1. Lint fix: `./run lintfix`  
2. Mypy wrapper: `./run typecheck`  
3. Test suite: `./run test` (note that these will not run playwright tests at all)

Playwright tests are at: `./run playwrighttest`  
Since Playwright tests could take a long time, you can refer playwrighttest and run each failing test individually.  
If there are fixable linting errors, please fix them before proceeding  
If there are more than 5 test failures, run typecheck and ensure its error free.

### Frontend
After changing TS/frontend code, run these in order:

1. Lint fix `cd frontend && npm run lint:fix`  
2. Type check: `cd frontend && npm run type-check`  
3. Lint: `cd frontend && npm run lint`  
4. Final check (host-side dev): `./run checkframework1` (this checks backend and then frontend; in the pi workflow the gate is `./run checkscratch` in ../scratch on the VM)

Playwright tests are at: `./run playwrighttest`
It forwards test labels: `./run playwrighttest djangoapp.tests.playwright.test_users` runs just that module (Django intersects the label with the `--tag playwright` filter); no label = the full tagged suite.

### Playwright
When you encounter Playwright tests failing, consider that a showstopper. Isolate one failing module with the direct command above (it will be time consuming to run the full suite) and diagnose it.

Dont change any timeout settings for Playwright tests. Everything is expected to run before timeout. I dont want any statement like `timeout=5000` in my tests. 
Use only `page.wait_for_url` or `page.wait_for_selector` for Playwright tests except to debug stuff. Prefer role/label locators (`get_by_role`, `get_by_label` with `exact=True`); add a stable class only when neither fits. page.wait_for_event, page.wait_for_timeout, page.wait_for_function, page.wait_for_load_state will lead to fragile, hard to understand tests. Do not use them except temporarily.

Assert page state with Playwright's web-first `expect(locator).to_be_visible() / to_have_text(...) / to_have_count(...) / to_have_attribute(...)` (`from playwright.sync_api import expect`), NOT Django-style snapshots of page values. `expect` auto-retries until the assertion holds (or times out), so async Inertia renders don't flake, and the assertion reads as a claim about the page rather than about Python values:
- ✗ `self.assertEqual(page.locator(".x").count(), 1)` — instant snapshot; races the render.
- ✓ `expect(page.locator(".x")).to_have_count(1)`
- `assertTrue(loc.is_visible())` → `expect(loc).to_be_visible()` (`assertFalse` → `to_be_hidden()`); `assertIn(t, loc.inner_text())` → `expect(loc).to_contain_text(t)`; `assertEqual(loc.get_attribute("k"), v)` → `expect(loc).to_have_attribute("k", v)`; `assertIn(s, page.url)` → `expect(page).to_have_url(re.compile(re.escape(s)))`.
- Python-side values keep `self.assert*`: response statuses, request JSON bodies, ORM state, and page comparisons `expect()` can't express (bounding-box geometry, `> N` counts, token-list class checks).

Something like:
```python
def handle_console(msg: ConsoleMessage) -> None:
    print(
        {
            "type": msg.type,
            "text": msg.text,
            "location": msg.location,
        }
    )


page.on("console", handle_console)
```

### Finally

The completion gate is the full battery: `./run checkscratch` from ../scratch on the VM (the pi workflow), or `./run checkframework1` host-side in main/ — both run every stage. If a stage fails, iterate on just that stage's command (a failing command reruns in a fraction of the time), then re-run the gate.

For example, when this happens, keep fixing and running `npm run lint` many times before re-running the gate.

```bash
Running frontend linting

> frontend@0.0.0 lint
> eslint .


/Users/jesvin/dev/tables/frontend/src/components/RichTextEditor.vue
  80:22  error    '_items' is defined but never used. Allowed unused args must ...used                                           @typescript-eslint/no-unused-vars
  94:7   warning  Unused eslint-disable directive (no problems were reported from 'no-unused-vars')

✖ 5 problems (4 errors, 1 warning)
```


Only after the gate succeeds to the finish can you say the task is complete. If there are errors, you must fix them and keep iterating till the gate passes.

## Review
I may ask you to review code. If its a commit or a set of commits, check the changed prompts file. Verify each checklist item is correctly reflected in code, especially when conflicting checklist items exist. Check the code itself. Find any security issues and put them as high priority.

## Mirrors (host-side — never an in-session reviewer)
The repo records the same facts in several places on purpose; the
mechanized part is HOST duties, checked by plain-repo tests
(`python3 -m unittest discover -s ops/tests` — no VM, no app env):

- `ops/tests/test_steer_inventory.py` — steer's management-command
  inventory vs the commands dir.
- `ops/tests/test_repo_map.py` — every path repo-map.md names exists.

The rest of the mirror pairs (steer's allowlist block vs the
permission config; run verbs vs help vs scripts) are checked by eye
when you touch steer's allowlist block, the permission config, `run`'s
verbs/help, or management commands — fix drift BEFORE committing; the
in-session review fleet no longer carries a mirrors reviewer.

## Commit messages

When a commit or squash is wanted, propose the message first and wait for approval — commits stay
the human's call.

- Title ≤ 120 chars, user/feature-focused — what the operator got, not a change-list (e.g. "Added
  theme in light and dark mode, icon, favicon, reference for both theme colors and images").
- Body: one bullet per deliverable, ≤ 120 chars each, same framing; file paths only when the path is
  the deliverable.
- For multi-commit work: offer to squash into one with this message before proposing the final log.