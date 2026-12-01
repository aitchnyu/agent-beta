"""setup — ``ribbeanssetup``: the first run after provision, on the terminal.

Everything came on the installer's command line. This module creates the
first superuser and stores Google. It gives pi its key or runs its
sign-in, tries one test prompt, then prints the report. One run only:
nothing here asks what the machine holds.

A failing step raises, and Python's traceback says where. A pi failure is
the exception: ``piauth.PiError`` becomes a report line.
"""

from __future__ import annotations

import argparse
import asyncio
import re
import shlex
import signal
import sys
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from ops import googleoauth, piauth, superuserloginlink
from ops.command import Command
from ops.googleoauth import GoogleStatus

if TYPE_CHECKING:
    from collections.abc import Sequence

GREEN, YELLOW, RED, BOLD, RESET = "\033[32m", "\033[33m", "\033[31m", "\033[1m", "\033[0m"
# One https origin: a scheme, a host, an optional port. The installer
# checks the same shape before it changes anything.
ORIGIN_RE = re.compile(r"^https://[A-Za-z0-9.-]+(:[0-9]+)?$")
ORIGIN_HINT = "one https origin, https://host[:port]"
GOOGLE_PAIR_HINT = "--google-key and --google-secret go together"
# A provider id as pi names it.
PROVIDER_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
PROVIDER_HINT = "a provider as pi names it: letters, digits, dots and hyphens"
# What a placeholder leaves behind when nobody filled it in.
PLACEHOLDERS = ("<", ">", "…")
DESCRIPTION = "The first run: superuser, Google and a report of the commands that follow."


@dataclass(frozen=True, kw_only=True)
class InstallArgs:
    """What the installer collected on its command line; each value checked for shape."""

    homepage: str
    first: str
    last: str
    email: str
    pi_provider: str
    pi_key: str = ""
    google_key: str = ""
    google_secret: str = ""


@dataclass(frozen=True, kw_only=True)
class StepValues:
    """The arguments the terminal steps take: the origin, the superuser, Google's pair."""

    homepage: str
    first: str
    last: str
    email: str
    google_key: str
    google_secret: str


@dataclass(frozen=True, kw_only=True)
class StepsOutcome:
    """What the terminal steps achieved: the superuser, its login link, Google's status."""

    superuser: superuserloginlink.Superuser
    link: str
    homepage: str
    google: GoogleStatus


@dataclass(frozen=True, kw_only=True)
class PiPlan:
    """What the report says about pi: the provider, or why it names no command.

    ``provider`` is None when pi lists no such id (``known`` then names
    its providers) or when pi could not be asked at all (``error``).
    """

    provider_id: str
    provider: piauth.Provider | None = None
    known: list[str] = field(default_factory=list)
    error: str = ""


@dataclass(frozen=True, kw_only=True)
class PiAuthOutput:
    """What became of pi's credential and of the test prompt that proves it.

    ``passed`` is True only when pi exited 0. ``note`` says why there is
    no result: the key could not be stored, was given for a provider that
    takes none, or pi could not run. A prompt that ran leaves it empty:
    the exit code is the whole result.
    """

    passed: bool = False
    note: str = ""


def add_install_flags(parser: argparse.ArgumentParser) -> None:
    """Declare the installer's flags on ``parser``."""
    add = parser.add_argument
    add("--base-url", required=True, help=f"the site's origin: {ORIGIN_HINT}")
    add("--first-name", required=True, help="the first superuser's first name")
    add("--last-name", required=True, help="the first superuser's last name")
    add("--email", required=True, help="the first superuser's email")
    add("--pi-provider", required=True, help=f"pi's provider: {PROVIDER_HINT}")
    add("--pi-key", default="", help="the provider's API key, for a provider that takes one")
    add("--google-key", default="", help="Google OAuth client key; both Google flags or neither")
    add("--google-secret", default="", help="Google OAuth client secret")


def _not_placeholder(flag: str, text: str) -> None:
    """Refuse a value that still carries a placeholder's brackets or ellipsis; a usage error."""
    if any(mark in text for mark in PLACEHOLDERS):
        raise SystemExit(f"{flag}: a placeholder is not a value (got: '{text}')")


def _origin(text: str) -> str:
    """Return the origin without its spaces and trailing slash; a bad shape is a usage error.

    Spaces go as the installer drops them: a value pasted with one is
    still the origin the operator meant.
    """
    _not_placeholder("--base-url", text)
    origin = text.replace(" ", "").rstrip("/")
    if not ORIGIN_RE.match(origin):
        raise SystemExit(f"--base-url must be {ORIGIN_HINT} (got: '{text}')")
    return origin


def _name(flag: str, text: str) -> str:
    """Return a superuser name; a bad shape is a usage error."""
    _not_placeholder(flag, text)
    if not superuserloginlink.NAME_RE.match(text):
        raise SystemExit(f"{flag}: {superuserloginlink.NAME_HINT} (got: '{text}')")
    return text


def _email(text: str) -> str:
    """Return the superuser's email; a bad shape is a usage error."""
    _not_placeholder("--email", text)
    if not superuserloginlink.EMAIL_RE.match(text) or len(text) > superuserloginlink.EMAIL_MAX:
        raise SystemExit(f"--email: {superuserloginlink.EMAIL_HINT} (got: '{text}')")
    return text


def _provider(text: str) -> str:
    """Return pi's provider id; a bad shape is a usage error."""
    _not_placeholder("--pi-provider", text)
    if not PROVIDER_RE.match(text):
        raise SystemExit(f"--pi-provider: {PROVIDER_HINT} (got: '{text}')")
    return text


def parse_args(argv: Sequence[str] | None = None) -> InstallArgs:
    """Return the installer's arguments from ``argv`` (the process's own when None).

    A missing or an unknown flag is argparse's refusal; a value of the
    wrong shape is a usage error carrying its message.
    """
    parser = argparse.ArgumentParser(prog="ribbeanssetup", description=DESCRIPTION)
    add_install_flags(parser)
    parsed = parser.parse_args(argv)
    key, secret = str(parsed.google_key), str(parsed.google_secret)
    pi_key = str(parsed.pi_key)
    _not_placeholder("--pi-key", pi_key)
    _not_placeholder("--google-key", key)
    _not_placeholder("--google-secret", secret)
    if bool(key) != bool(secret):
        raise SystemExit(GOOGLE_PAIR_HINT)
    problem = googleoauth.check_values(key, secret) if key else None
    if problem is not None:
        flag = "--google-key" if problem == googleoauth.CLIENT_ID_HINT else "--google-secret"
        raise SystemExit(f"{flag}: {problem}")
    return InstallArgs(
        homepage=_origin(str(parsed.base_url)),
        first=_name("--first-name", str(parsed.first_name)),
        last=_name("--last-name", str(parsed.last_name)),
        email=_email(str(parsed.email)),
        pi_provider=_provider(str(parsed.pi_provider)),
        pi_key=pi_key,
        google_key=key,
        google_secret=secret,
    )


def values_of(install: InstallArgs) -> StepValues:
    """Return the arguments as the steps take them."""
    return StepValues(
        homepage=install.homepage,
        first=install.first,
        last=install.last,
        email=install.email,
        google_key=install.google_key,
        google_secret=install.google_secret,
    )


def google_step(values: StepValues) -> GoogleStatus:
    """Store the Google credentials when both were given; left empty means not set."""
    if not values.google_key and not values.google_secret:
        return GoogleStatus(configured=False)
    return googleoauth.store(values.google_key, values.google_secret)


def run_steps(values: StepValues) -> StepsOutcome:
    """Run the terminal steps in order: superuser, Google."""
    superuser = superuserloginlink.create_first(values.first, values.last, values.email)
    link = superuserloginlink.login_link(superuser.email)
    return StepsOutcome(
        superuser=superuser,
        link=link,
        homepage=values.homepage,
        google=google_step(values),
    )


def plan_pi(provider_id: str) -> PiPlan:
    """Look the provider up in pi's registry; nothing is named for an unknown or unreachable one.

    A registry that cannot be read is pi's refusal: the plan carries it,
    as a line of the report.
    """
    try:
        providers = asyncio.run(piauth.catalog())
    except piauth.PiError as error:
        return PiPlan(provider_id=provider_id, error=str(error))
    known = [provider.id for provider in providers]
    asked = next((provider for provider in providers if provider.id == provider_id), None)
    return PiPlan(provider_id=provider_id, provider=asked, known=known)


def paint(text: str, colour: str) -> None:
    """Print the text in one ANSI code; plain when the code is empty."""
    print(f"{colour}{text}{RESET}" if colour else text)


def google_unset_message() -> str:
    """Return the way to add Google later, by hand: the one command that stores it."""
    repo = superuserloginlink.REPO_ROOT
    return (
        "Google login not set. You may run "
        f"`cd {repo} && ./run djangomanage addoauth google <client_id> <secret>`"
    )


def shell_command(argv: list[str]) -> str:
    """Return argv as one line a shell takes back, words with spaces quoted."""
    return shlex.join(argv)


def pi_test(provider: piauth.Provider, key: str = "") -> PiAuthOutput:
    """Store a key given, or start a sign-in provider's login; then run the test prompt.

    A key goes straight into pi's credentials file. A provider with an
    account login and no key runs that on this terminal, where the
    operator signs in. Every failure is a note, never a crash.
    """
    if key and not provider.uses_api_key:
        return PiAuthOutput(note=f"{provider.id} takes no API key")
    try:
        if key:
            piauth.store_key(provider, key)
        elif provider.uses_oauth and sys.stdin.isatty():
            piauth.login(provider)
        return PiAuthOutput(passed=piauth.test_prompt() == 0)
    except piauth.PiError as error:
        return PiAuthOutput(note=str(error))


def print_report(
    outcome: StepsOutcome, plan: PiPlan, auth: PiAuthOutput, *, color: bool = False
) -> None:
    """Print the report: three sections under bold headings, a blank line between them.

    Login carries the first superuser's one-time link, Google the redirect
    URL to register (or the by-hand command), Pi the test prompt's result.
    The sign-in has already run, so a pass prints that result alone. A
    fail prints it first, then the two commands that fix it, each under
    its own heading, and how the key is given.

    A line is coloured whole or not at all: the link, the by-hand line,
    the success, the failure, the commands.
    """
    green, yellow, red, bold = (GREEN, YELLOW, RED, BOLD) if color else ("", "", "", "")
    paint("Login", bold)
    paint(f"  Login link for {outcome.superuser.name}: {outcome.link}", green)
    print(f"  Homepage link: {outcome.homepage}")

    print()
    paint("Google", bold)
    if outcome.google.configured:
        print("  Google login is set")
        paint(f"    Authorized redirect URL: {outcome.google.redirect_uri}", green)
    else:
        paint(f"  {google_unset_message()}", yellow)

    print()
    paint("Pi", bold)
    if plan.error:
        paint(f"  pi could not be asked for its providers: {plan.error}", red)
    elif plan.provider is None:
        print(
            f"  pi lists no provider '{plan.provider_id}'. Its providers: {', '.join(plan.known)}"
        )
    elif auth.passed:
        paint("  Test: Passed — pi answered the test prompt", green)
    else:
        why = f" ({auth.note})" if auth.note else ""
        paint(f"  Test: Failed{why} — pi could not answer the test prompt", red)
        print("  Sign in:")
        paint(f"    {shell_command(piauth.login_command(plan.provider))}", yellow)
        if plan.provider.uses_api_key:
            print(
                "    pi asks for the key: paste it, then press Enter."
                " The key does not appear on screen as you paste it — that is normal."
            )
        else:
            print("    pi prints a link and a code: sign in with a browser on any machine.")
        print("  Test again:")
        paint(f"    {shell_command(piauth.VERIFY_COMMAND)}", yellow)
    sys.stdout.flush()


def run_first(install: InstallArgs) -> int:
    """Run the steps, try pi, print the report; return the exit code.

    A step that fails raises: the report is not printed over a failure it
    does not have.
    """
    # ctrl+c must not end the run: a half-made superuser is worse than a late one.
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    outcome = run_steps(values_of(install))
    plan = plan_pi(install.pi_provider)
    auth = pi_test(plan.provider, install.pi_key) if plan.provider is not None else PiAuthOutput()
    print_report(outcome, plan, auth, color=sys.stdout.isatty())
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """Run the first run from ``argv`` (the process's own arguments when None)."""
    return run_first(parse_args(argv))


class SetupCommand(Command):
    """Set the site up after provision: first superuser, Google login, a pi report."""

    name = "ribbeanssetup"

    def build_parser(self) -> argparse.ArgumentParser:
        """Build the command's parser: the installer's flags, for help and unknown flags."""
        parser = super().build_parser()
        add_install_flags(parser)
        return parser

    @staticmethod
    def run(args: argparse.Namespace, extra: list[str]) -> None:
        """Run the first run with the flags the dispatcher parsed, so the installer sees a failure."""
        if extra:
            raise SystemExit(f"unknown argument: {extra[0]}")
        # Back to a command line: parse_args is the one place that checks.
        argv = [
            part
            for flag, value in vars(args).items()
            if value
            for part in (f"--{flag.replace('_', '-')}", str(value))
        ]
        raise SystemExit(run_first(parse_args(argv)))
