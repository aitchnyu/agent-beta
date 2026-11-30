"""piauth — pi's providers, its credentials and the test prompt that checks them.

``catalog`` runs one node call on pi's registry.
``login_command`` builds the command the report prints.
``store_key`` writes a key into pi's credentials file.
``login`` runs a sign-in provider's login on this terminal.
``test_prompt`` runs ``VERIFY_COMMAND`` and returns pi's exit code.

A failure raises ``PiError``. The handler in ``setup.py`` decides what a
failure means.
"""

from __future__ import annotations

import asyncio
import json
import signal
import subprocess
from dataclasses import dataclass
from pathlib import Path

# The launcher on PATH: /usr/local/bin/pi on the VM (it delegates to
# ./run pi), npm's own binary in dev.
PI = "pi"
# Where pi runs — the repo root, as ./run pi would use.
REPO_ROOT = Path(__file__).resolve().parent.parent
# The test prompt: one cheap call is the whole test of a credential.
# pi answers with the model it has selected, and --no-session keeps the
# check out of its session list.
VERIFY_COMMAND = [PI, "--print", "Reply with just: ok", "--no-session"]

# Reads pi's provider registry at runtime: every provider, and whether
# it signs in with an account (oauth) or takes a pasted key.
#
# The node runtime is the ONLY live source. The CLI has no verb for it
# (probed on 1.5.2 and 1.6.1, whose CLIs are identical): `--list-models`
# carries no auth column; `print-api-key --provider X` reports the same
# "No usable API key is configured" for both kinds; `auth login` refuses
# non-interactive use. A hardcoded list would go stale, so the registry
# wins over a stale constant.
#
# pi's entry module: HARDCODED on purpose. deploy/inside-vm.sh installs pi
# with `npm -g` as root, which always lands in /usr/lib/node_modules. If
# that install prefix ever changes, change it here too. It is the library
# entry: the CLI binary is dist/bundle/cli.js.
PI_ENTRY = "/usr/lib/node_modules/@earendil-works/pi-coding-agent/dist/index.js"
_CATALOG_SCRIPT = f"""
import * as pi from "{PI_ENTRY}";
const rt = await pi.ModelRuntime.create({{ refreshOnCreate: false }});
const out = {{}};
for (const id of rt.providerIds()) {{
  const auth = rt.getProvider(id)?.auth ?? {{}};
  out[id] = {{ oauth: !!auth.oauth, api_key: !!auth.apiKey }};
}}
console.log(JSON.stringify(out));
"""


class PiError(Exception):
    """A refusal the caller can show as is."""


@dataclass(frozen=True, kw_only=True)
class Provider:
    """One provider as pi's registry lists it."""

    id: str
    uses_oauth: bool = False  # can sign in with an account
    uses_api_key: bool = False  # takes a pasted key


async def catalog() -> list[Provider]:
    """Return every provider pi knows, with how each can authenticate.

    One call on pi's registry gives both the ids and the capabilities.
    It failing raises, because defaulting the capabilities would print
    the wrong way to sign in: ``PiError`` carries the registry's own
    last line.
    """
    proc = await asyncio.create_subprocess_exec(
        "node",
        "--input-type=module",
        "-e",
        _CATALOG_SCRIPT,
        cwd=REPO_ROOT,
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout_bytes, stderr_bytes = await proc.communicate()
    stdout_text = stdout_bytes.decode(errors="replace")
    return_code = proc.returncode or 0
    if return_code != 0 or not stdout_text.strip():
        said = stdout_text + stderr_bytes.decode(errors="replace")
        lines = [line.strip() for line in said.splitlines() if line.strip()]
        detail = lines[-1][:120] if lines else "no output"
        raise PiError(f"auth registry failed (exit code {return_code}): {detail}")
    support: dict[str, dict[str, object]] = json.loads(stdout_text)
    return [
        Provider(
            id=provider_id,
            uses_oauth=bool(flags.get("oauth")),
            uses_api_key=bool(flags.get("api_key")),
        )
        for provider_id, flags in support.items()
    ]


def login_command(provider: Provider) -> list[str]:
    """Return pi's own login command for the provider, as the report prints it.

    A provider that takes an API key gets ``--api-key`` (pi then asks for
    it); a sign-in-only provider gets ``--no-browser`` (pi prints a
    link). Nothing here runs it.
    """
    flag = "--api-key" if provider.uses_api_key else "--no-browser"
    return [PI, "auth", "login", provider.id, flag]


# How long the test prompt may take: a provider that never answers must
# not hold the installer.
TIMEOUT = 120
# Where pi keeps its logins: a provider mapped to what it stored.
AUTH_FILE = Path.home() / ".pi" / "agent" / "auth.json"


def unignore_sigint() -> None:
    """Give a pi child its ctrl+c back; passed as preexec_fn.

    The first run ignores SIGINT, and a child would inherit that. A login
    the operator drives must be cancellable, and a hung prompt abortable,
    without the report dying with it.
    """
    signal.signal(signal.SIGINT, signal.SIG_DFL)


def store_key(provider: Provider, key: str) -> None:
    """Store the key in pi's own credentials file, as pi's login would.

    pi's login writes no more than ``{"type": "api_key", "key": …}`` under
    the provider's name. Other providers' logins in the file stay as they
    are. The new file is written beside and swapped in, private from its
    first moment, so a failed write leaves what was there whole. A failure
    raises PiError.
    """
    try:
        held: dict[str, dict[str, str]] = (
            json.loads(AUTH_FILE.read_text(encoding="utf-8")) if AUTH_FILE.exists() else {}
        )
        held[provider.id] = {"type": "api_key", "key": key}
        AUTH_FILE.parent.parent.mkdir(mode=0o700, exist_ok=True)
        AUTH_FILE.parent.mkdir(mode=0o700, exist_ok=True)
        staged = AUTH_FILE.with_name(AUTH_FILE.name + ".new")
        try:
            staged.touch(mode=0o600)  # private from its first moment
            staged.write_text(json.dumps(held, indent=2) + "\n", encoding="utf-8")
            staged.replace(AUTH_FILE)  # one step: readers see the old file or the new
        finally:
            staged.unlink(missing_ok=True)
    except (OSError, ValueError, TypeError) as error:
        raise PiError(f"pi's key could not be stored: {error}") from error


def login(provider: Provider) -> None:
    """Run pi's login on this terminal, for the operator to sign in by hand.

    pi prints the link a sign-in provider needs and waits for the browser.
    The exit code is not read: the test prompt that follows says
    whether a credential exists.
    """
    subprocess.run(login_command(provider), check=False, preexec_fn=unignore_sigint)


def test_prompt() -> int:
    """Run the test prompt and return pi's exit code: 0 means it answered.

    Only the exit code is read; what pi printed is discarded. A pi that
    cannot start, or one still running past TIMEOUT, raises PiError: there
    is no exit code to read.
    """
    try:
        done = subprocess.run(
            VERIFY_COMMAND,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=TIMEOUT,
            check=False,
            preexec_fn=unignore_sigint,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise PiError(f"the test prompt did not finish: {error}") from error
    return done.returncode
