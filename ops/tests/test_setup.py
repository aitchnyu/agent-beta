"""Tests for ops/setup.py — the ribbeanssetup command.

No terminal: tests script the steps and pi's registry, then read what
run_first() prints.

Class inventory:

- GoogleStepTests, Google left empty is not set; a pair is stored
- RunStepsTests, the steps run in order and make one StepsOutcome
- PlanPiTests, pi's registry decides which command the report names
- ReportTests, three sections under bold headings, coloured or plain
- PiTestTests, a key into pi's file or a sign-in's login, then the prompt's
  exit code; a note, never a crash
- MainTests, one way through: steps, pi's test, report; a crash
  propagates
- ArgsTests, the installer's eight flags, each checked for shape
- CommandTests, the command refuses an unknown argument and hands the
  flags on
"""

from __future__ import annotations

import contextlib
import io
import signal
import unittest
from dataclasses import replace
from typing import TYPE_CHECKING
from unittest import mock

from ops import googleoauth, piauth, setup, superuserloginlink
from ops.superuserloginlink import EMAIL_HINT, NAME_HINT

if TYPE_CHECKING:
    import argparse
    from collections.abc import Callable

ZAI = piauth.Provider(id="zai", uses_api_key=True)
CODEX = piauth.Provider(id="openai-codex", uses_oauth=True)
CATALOG = [ZAI, CODEX]
JANE = superuserloginlink.Superuser(first="Jane", last="Doe", email="jane@example.com")
LINK = "https://ribbeans.example/login-with-secret/abc/"
CALLBACK = "https://ribbeans.example/accounts/google/login/callback/"
CLIENT_ID = "1234567890-abc123.apps.googleusercontent.com"
SECRET = "GOCSPX-" + "x" * 30
SIGN_IN = "pi auth login zai --api-key"
CHECK = "pi --print 'Reply with just: ok' --no-session"
FLAGS = {
    "--base-url": "https://ribbeans.example",
    "--first-name": "Jane",
    "--last-name": "Doe",
    "--email": "jane@example.com",
    "--pi-provider": "zai",
}
ARGS = setup.InstallArgs(
    homepage="https://ribbeans.example",
    first="Jane",
    last="Doe",
    email="jane@example.com",
    pi_provider="zai",
)
WITH_GOOGLE = replace(ARGS, google_key=CLIENT_ID, google_secret=SECRET)
VALUES = setup.StepValues(
    homepage="https://ribbeans.example",
    first="Jane",
    last="Doe",
    email="jane@example.com",
    google_key="",
    google_secret="",
)
PLANNED = setup.PiPlan(provider_id="zai", provider=ZAI, known=["zai", "openai-codex"])
SET = googleoauth.GoogleStatus(configured=True, redirect_uri=CALLBACK)
UNSET = googleoauth.GoogleStatus(configured=False)
GOOD = setup.PiAuthOutput(passed=True)
BAD = setup.PiAuthOutput()
LOST = setup.PiAuthOutput(note="the test prompt did not finish: no pi")


def argv(**changes: str) -> list[str]:
    """Return the flags as a command line, with some values changed."""
    return [item for flag, value in {**FLAGS, **changes}.items() for item in (flag, value)]


def outcome(google: googleoauth.GoogleStatus) -> setup.StepsOutcome:
    """Return a StepsOutcome for Jane with the given Google part."""
    return setup.StepsOutcome(
        superuser=JANE, link=LINK, homepage="https://ribbeans.example", google=google
    )


def report(
    google: googleoauth.GoogleStatus,
    plan: setup.PiPlan = PLANNED,
    auth: setup.PiAuthOutput = GOOD,
    *,
    color: bool = False,
) -> str:
    """Return what print_report() prints for these pieces, without its last newline."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        setup.print_report(outcome(google), plan, auth, color=color)
    return out.getvalue().removesuffix("\n")


class GoogleStepTests(unittest.TestCase):
    """Google left empty is not set; a pair is stored.

    Tests script the one googleoauth verb and read the GoogleStatus.

    - test_left_empty_is_not_set, no field given: nothing runs, the
      status reads as not set
    - test_pair_is_stored, both fields given: the pair goes through store
    """

    def test_left_empty_is_not_set(self) -> None:
        """No field given: nothing runs, and the status reads as not set.

        - the first run is the only run: no one asks what the machine holds
        """
        with mock.patch.object(googleoauth, "store") as store:
            found = setup.google_step(VALUES)
        self.assertEqual(found, UNSET)
        store.assert_not_called()

    def test_pair_is_stored(self) -> None:
        """Both fields given: the pair goes through store, once.

        - the status after the store comes back
        """
        with mock.patch.object(googleoauth, "store", return_value=SET) as store:
            found = setup.google_step(replace(VALUES, google_key=CLIENT_ID, google_secret=SECRET))
        self.assertEqual(found, SET)
        store.assert_called_once_with(CLIENT_ID, SECRET)


class RunStepsTests(unittest.TestCase):
    """The steps run in order and make one StepsOutcome.

    Tests script each step and record the order they ran in.

    - test_steps_run_in_order, superuser, link, Google — with what the
      installer's flags handed on
    - test_superuser_failure_propagates, a failing superuser verb is this
      repo's own bug: it propagates
    """

    def test_steps_run_in_order(self) -> None:
        """The superuser, its link and Google steps run in that order.

        - the superuser is created from the flags' details; no one asks first
        """
        order: list[str] = []

        def step(name: str, result: object) -> Callable[..., object]:
            """Return a stand-in that records its name, then answers."""

            def run(*_args: object) -> object:
                order.append(name)
                return result

            return run

        with (
            mock.patch.object(
                superuserloginlink, "create_first", side_effect=step("superuser", JANE)
            ) as create,
            mock.patch.object(
                superuserloginlink, "login_link", side_effect=step("link", LINK)
            ) as mint,
            mock.patch.object(setup, "google_step", side_effect=step("google", UNSET)) as google,
        ):
            found = setup.run_steps(VALUES)
        self.assertEqual(order, ["superuser", "link", "google"])
        create.assert_called_once_with("Jane", "Doe", "jane@example.com")
        mint.assert_called_once_with("jane@example.com")
        google.assert_called_once_with(VALUES)
        self.assertEqual(found, outcome(UNSET))

    def test_superuser_failure_propagates(self) -> None:
        """A failing superuser verb propagates: it is this repo's own bug.

        - Google never starts
        """
        refusal = "createuser failed (exit code 1): database is unreachable"
        with (
            mock.patch.object(
                superuserloginlink,
                "create_first",
                side_effect=superuserloginlink.SetupError(refusal),
            ),
            mock.patch.object(setup, "google_step") as google,
            self.assertRaisesRegex(superuserloginlink.SetupError, r"^createuser failed"),
        ):
            setup.run_steps(VALUES)
        google.assert_not_called()


class PlanPiTests(unittest.TestCase):
    """pi's registry decides which command the report names.

    Tests script pi's registry and read the plan.

    - test_a_listed_provider_is_found, with pi's providers beside it
    - test_an_unknown_provider_is_not_named, the plan names pi's providers
    - test_an_unreachable_registry_is_pi_s_refusal, the plan carries the error
    """

    def test_a_listed_provider_is_found(self) -> None:
        """A provider pi lists comes back with its way of signing in.

        - a key provider keeps --api-key in its command
        """
        with mock.patch.object(piauth, "catalog", mock.AsyncMock(return_value=CATALOG)):
            plan = setup.plan_pi("zai")
        self.assertEqual(plan, PLANNED)
        self.assertEqual(" ".join(piauth.login_command(plan.provider or CODEX)), SIGN_IN)

    def test_an_unknown_provider_is_not_named(self) -> None:
        """A provider pi does not list is not named.

        - the plan names pi's providers, for the report
        """
        with mock.patch.object(piauth, "catalog", mock.AsyncMock(return_value=CATALOG)):
            plan = setup.plan_pi("nope")
        self.assertEqual(
            plan,
            setup.PiPlan(provider_id="nope", provider=None, known=["zai", "openai-codex"]),
        )

    def test_an_unreachable_registry_is_pi_s_refusal(self) -> None:
        """A registry that cannot be read is a plan carrying pi's error.

        - nothing is raised: the report says it
        """
        with mock.patch.object(
            piauth, "catalog", mock.AsyncMock(side_effect=piauth.PiError("auth registry failed"))
        ):
            plan = setup.plan_pi("zai")
        self.assertEqual(
            plan, setup.PiPlan(provider_id="zai", provider=None, error="auth registry failed")
        )


class ReportTests(unittest.TestCase):
    """Three sections under bold headings, coloured or plain.

    Tests build StepsOutcomes, plans and pi's results, and read what
    print_report() writes to stdout.

    - test_the_report_prints_line_by_line_and_ends_with_a_newline
    - test_everything_set, the three sections, two spaces under each heading;
      the Pi section is one line, a green Test: Passed
    - test_a_sign_in_provider_gets_no_browser, and a link where a key
      provider has a paste
    - test_a_failed_prompt_shows_the_result_then_both_commands, the fix
      in order, and that the key is pasted unseen
    - test_a_prompt_that_could_not_run_names_why, the same fix after a reason
    - test_google_left_empty_names_the_by_hand_line, the one command that
      adds Google later
    - test_an_unknown_provider_names_pi_s_providers
    - test_an_unreachable_pi_names_the_error
    - test_color_wraps_headings_and_what_the_operator_acts_on
    """

    def test_the_report_prints_line_by_line_and_ends_with_a_newline(self) -> None:
        """print_report writes to stdout, one line per print, and one newline ends it.

        - both blank lines between the three sections come out
        - the last line is the Pi result, with one newline after it
        """
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            setup.print_report(outcome(SET), PLANNED, GOOD)
        printed = out.getvalue()
        self.assertEqual(printed.count("\n\n"), 2)
        self.assertTrue(printed.endswith("  Test: Passed — pi answered the test prompt\n"))

    def test_everything_set(self) -> None:
        """Everything set prints its three sections, a blank line apart.

        - the link line carries the superuser's full name
        - the Pi section is one line: a green Test: Passed
        """
        self.assertEqual(
            report(SET),
            "Login\n"
            f"  Login link for Jane Doe: {LINK}\n"
            "  Homepage link: https://ribbeans.example\n"
            "\n"
            "Google\n"
            "  Google login is set\n"
            f"    Authorized redirect URL: {CALLBACK}\n"
            "\n"
            "Pi\n"
            "  Test: Passed — pi answered the test prompt",
        )

    def test_a_sign_in_provider_gets_no_browser(self) -> None:
        """A provider that only signs in gets --no-browser; the test is the same prompt.

        - under Sign in: its login command, and a note that pi prints a link, not a key
        - under Test again: the same test prompt as any provider
        """
        plan = setup.PiPlan(provider_id="openai-codex", provider=CODEX)
        self.assertEqual(
            report(UNSET, plan, BAD).split("\n\n")[2],
            "Pi\n  Test: Failed — pi could not answer the test prompt\n"
            "  Sign in:\n"
            "    pi auth login openai-codex --no-browser\n"
            "    pi prints a link and a code: sign in with a browser on any machine.\n"
            "  Test again:\n"
            f"    {CHECK}",
        )

    def test_a_failed_prompt_shows_the_result_then_both_commands(self) -> None:
        """A fail prints the result first, then the two commands that fix it.

        - each command under its own heading, to run in that order
        - for a key provider, that the key is pasted and does not show
        """
        self.assertEqual(
            report(SET, auth=BAD).split("\n\n")[2],
            "Pi\n  Test: Failed — pi could not answer the test prompt\n"
            "  Sign in:\n"
            f"    {SIGN_IN}\n"
            "    pi asks for the key: paste it, then press Enter."
            " The key does not appear on screen as you paste it — that is normal.\n"
            "  Test again:\n"
            f"    {CHECK}",
        )

    def test_a_prompt_that_could_not_run_names_why(self) -> None:
        """A prompt pi could not run shows Failed with the reason in brackets, then the same fix.

        - the reason sits in brackets after Failed
        - the two sections that fix it follow, as for any fail
        """
        self.assertEqual(
            report(SET, auth=LOST).split("\n\n")[2],
            "Pi\n"
            "  Test: Failed (the test prompt did not finish: no pi)"
            " — pi could not answer the test prompt\n"
            "  Sign in:\n"
            f"    {SIGN_IN}\n"
            "    pi asks for the key: paste it, then press Enter."
            " The key does not appear on screen as you paste it — that is normal.\n"
            "  Test again:\n"
            f"    {CHECK}",
        )

    def test_google_left_empty_names_the_by_hand_line(self) -> None:
        """Google left empty prints the one command that adds it later.

        - never this command again: the first run is the only run
        """
        repo = superuserloginlink.REPO_ROOT
        self.assertEqual(
            setup.google_unset_message(),
            "Google login not set. You may run "
            f"`cd {repo} && ./run djangomanage addoauth google <client_id> <secret>`",
        )
        self.assertEqual(
            report(UNSET).split("\n\n")[1],
            f"Google\n  {setup.google_unset_message()}",
        )

    def test_an_unknown_provider_names_pi_s_providers(self) -> None:
        """A provider pi does not list is said so, with pi's own providers, and no command.

        - the unknown id, in quotes
        - pi's own providers, comma-separated
        """
        unknown = setup.PiPlan(provider_id="nope", provider=None, known=["zai", "openai-codex"])
        self.assertEqual(
            report(SET, unknown, setup.PiAuthOutput()).split("\n\n")[2],
            "Pi\n  pi lists no provider 'nope'. Its providers: zai, openai-codex",
        )

    def test_an_unreachable_pi_names_the_error(self) -> None:
        """A registry pi could not read is said so, in pi's own words.

        - its last line, after: pi could not be asked for its providers:
        """
        broken = setup.PiPlan(provider_id="zai", provider=None, error="auth registry failed")
        self.assertEqual(
            report(SET, broken, setup.PiAuthOutput()).split("\n\n")[2],
            "Pi\n  pi could not be asked for its providers: auth registry failed",
        )

    def test_color_wraps_headings_and_what_the_operator_acts_on(self) -> None:
        """With color on, the headings are bold and the acted-on lines are painted.

        - Test: Passed is green and Test: Failed red, whole lines, indent
          included
        - the two commands to run are yellow; the homepage and the prose
          stay plain
        """
        green, yellow, red, bold = setup.GREEN, setup.YELLOW, setup.RED, setup.BOLD
        painted = report(SET, color=True).split("\n")
        self.assertEqual(painted[0], f"{bold}Login{setup.RESET}")
        self.assertEqual(painted[1], f"{green}  Login link for Jane Doe: {LINK}{setup.RESET}")
        self.assertEqual(painted[2], "  Homepage link: https://ribbeans.example")
        self.assertEqual(painted[4], f"{bold}Google{setup.RESET}")
        self.assertEqual(painted[6], f"{green}    Authorized redirect URL: {CALLBACK}{setup.RESET}")
        self.assertEqual(painted[8], f"{bold}Pi{setup.RESET}")
        self.assertEqual(
            painted[9],
            f"{green}  Test: Passed — pi answered the test prompt{setup.RESET}",
        )
        failed = report(SET, auth=BAD, color=True).split("\n")
        self.assertEqual(
            failed[9],
            f"{red}  Test: Failed — pi could not answer the test prompt{setup.RESET}",
        )
        self.assertEqual(failed[10], "  Sign in:")
        self.assertEqual(failed[11], f"{yellow}    {SIGN_IN}{setup.RESET}")
        self.assertEqual(
            failed[12],
            "    pi asks for the key: paste it, then press Enter."
            " The key does not appear on screen as you paste it — that is normal.",
        )
        self.assertEqual(failed[13], "  Test again:")
        self.assertEqual(failed[14], f"{yellow}    {CHECK}{setup.RESET}")
        broken = setup.PiPlan(provider_id="zai", provider=None, error="auth registry failed")
        painted = report(UNSET, broken, setup.PiAuthOutput(), color=True).split("\n")
        self.assertEqual(painted[5], f"{yellow}  {setup.google_unset_message()}{setup.RESET}")
        self.assertEqual(
            painted[8],
            f"{red}  pi could not be asked for its providers: auth registry failed{setup.RESET}",
        )
        self.assertNotIn("\033[", report(UNSET, broken, setup.PiAuthOutput()))


class PiTestTests(unittest.TestCase):
    """A key goes into pi's file, a sign-in provider's login runs; then the prompt's exit code.

    Tests stand in for stdin, for pi's file, login and prompt.

    - test_a_key_is_stored_then_the_prompt_passes, no login on the terminal
    - test_a_key_that_fails_the_prompt_is_failed
    - test_a_sign_in_provider_runs_its_login_on_the_terminal
    - test_a_sign_in_provider_without_a_terminal_signs_nothing_in
    - test_a_key_provider_without_a_key_signs_nothing_in
    - test_a_key_for_a_provider_without_keys_is_a_note
    - test_a_prompt_that_cannot_run_is_a_note
    """

    def terminal(self, *, isatty: bool) -> mock.Mock:
        """Return a stdin stand-in that answers ``isatty`` as asked."""
        stdin = mock.Mock()
        stdin.isatty.return_value = isatty
        return stdin

    def test_a_key_is_stored_then_the_prompt_passes(self) -> None:
        """A key is written for pi first, then the prompt runs; exit 0 passes.

        - nothing is asked on the terminal
        """
        events: list[str] = []

        def stored(_provider: piauth.Provider, _key: str) -> None:
            """Record the store's place in the order."""
            events.append("store")

        def prompted() -> int:
            """Record the prompt's place in the order."""
            events.append("prompt")
            return 0

        with (
            mock.patch("sys.stdin", self.terminal(isatty=True)),
            mock.patch.object(piauth, "store_key", side_effect=stored) as store,
            mock.patch.object(piauth, "login") as login,
            mock.patch.object(piauth, "test_prompt", side_effect=prompted),
        ):
            found = setup.pi_test(ZAI, "sk-test")
        store.assert_called_once_with(ZAI, "sk-test")
        login.assert_not_called()
        self.assertEqual((events, found), (["store", "prompt"], GOOD))

    def test_a_key_that_fails_the_prompt_is_failed(self) -> None:
        """A stored key the provider refuses is Failed with nothing after it.

        - the prompt's exit code decides; the key is not read again
        - no note
        """
        with (
            mock.patch.object(piauth, "store_key"),
            mock.patch.object(piauth, "test_prompt", return_value=1),
        ):
            self.assertEqual(setup.pi_test(ZAI, "sk-test"), BAD)

    def test_a_sign_in_provider_runs_its_login_on_the_terminal(self) -> None:
        """A sign-in provider with no key runs its login on the terminal, then the prompt.

        - the provider's own login runs once
        - nothing is stored
        - the prompt's exit 0 is Passed
        """
        with (
            mock.patch("sys.stdin", self.terminal(isatty=True)),
            mock.patch.object(piauth, "store_key") as store,
            mock.patch.object(piauth, "login") as login,
            mock.patch.object(piauth, "test_prompt", return_value=0),
        ):
            found = setup.pi_test(CODEX)
        login.assert_called_once_with(CODEX)
        store.assert_not_called()
        self.assertEqual(found, GOOD)

    def test_a_sign_in_provider_without_a_terminal_signs_nothing_in(self) -> None:
        """Without a terminal the login is skipped, and the prompt alone decides.

        - no login runs
        - the prompt's exit 1 is Failed
        """
        with (
            mock.patch("sys.stdin", self.terminal(isatty=False)),
            mock.patch.object(piauth, "login") as login,
            mock.patch.object(piauth, "test_prompt", return_value=1),
        ):
            self.assertEqual(setup.pi_test(CODEX), BAD)
        login.assert_not_called()

    def test_a_key_provider_without_a_key_signs_nothing_in(self) -> None:
        """A key provider with no key gets no login and no store; the prompt alone decides.

        - nothing is stored, no login runs
        - the prompt's exit 1 is Failed
        """
        with (
            mock.patch("sys.stdin", self.terminal(isatty=True)),
            mock.patch.object(piauth, "store_key") as store,
            mock.patch.object(piauth, "login") as login,
            mock.patch.object(piauth, "test_prompt", return_value=1),
        ):
            self.assertEqual(setup.pi_test(ZAI), BAD)
        store.assert_not_called()
        login.assert_not_called()

    def test_a_key_for_a_provider_without_keys_is_a_note(self) -> None:
        """A key for a provider that takes none is refused before anything runs.

        - the note names the provider
        - passed stays False
        - nothing is stored or run
        """
        with (
            mock.patch.object(piauth, "store_key") as store,
            mock.patch.object(piauth, "test_prompt") as prompted,
        ):
            found = setup.pi_test(CODEX, "sk-test")
        self.assertEqual(found.note, "openai-codex takes no API key")
        self.assertFalse(found.passed)
        store.assert_not_called()
        prompted.assert_not_called()

    def test_a_prompt_that_cannot_run_is_a_note(self) -> None:
        """A pi that cannot run is Failed with the reason; nothing raises.

        - the note carries the reason
        - passed stays False
        """
        with (
            mock.patch("sys.stdin", self.terminal(isatty=False)),
            mock.patch.object(
                piauth,
                "test_prompt",
                side_effect=piauth.PiError("the test prompt did not finish: no pi"),
            ),
        ):
            self.assertEqual(setup.pi_test(ZAI), LOST)


class MainTests(unittest.TestCase):
    """One way through: steps, pi's test, report; a crash propagates.

    Tests script the steps, the plan and the test, then read what
    run_first() prints.

    - test_the_steps_then_the_test_then_the_report, in that order; exit 0
    - test_a_key_on_the_command_line_reaches_the_test
    - test_an_unknown_provider_prints_the_report_and_tests_nothing
    - test_ctrl_c_is_ignored_through_the_run
    - test_crash_propagates, a failing step is Python's own traceback
    """

    def setUp(self) -> None:
        """Put ctrl+c back after each test: the run leaves SIGINT ignored.

        - so no later test, in this module or another, inherits a dead ctrl+c
        """
        self.addCleanup(signal.signal, signal.SIGINT, signal.getsignal(signal.SIGINT))

    def run_first(
        self,
        args: setup.InstallArgs = ARGS,
        *,
        plan: setup.PiPlan = PLANNED,
        google: googleoauth.GoogleStatus = UNSET,
        seen: list[object] | None = None,
    ) -> tuple[int, str, mock.Mock]:
        """Call setup.run_first() on scripted steps.

        Returns the exit code, stdout, and the test stand-in; ``seen``
        collects the SIGINT dispositions seen while the run went.
        """
        events: list[str] = []

        def planned(_provider_id: str) -> setup.PiPlan:
            """Record the registry lookup's place in the order, and the SIGINT disposition then."""
            events.append("plan")
            if seen is not None:
                seen.append(signal.getsignal(signal.SIGINT))
            return plan

        def tested(_provider: piauth.Provider, _key: str = "") -> setup.PiAuthOutput:
            """Record the test's place in the order."""
            events.append("test")
            return GOOD

        def reported(
            _outcome: setup.StepsOutcome,
            _plan: setup.PiPlan,
            _auth: setup.PiAuthOutput,
            **_kwargs: object,
        ) -> None:
            """Record the report's place in the order, and print a stand-in."""
            events.append("report")
            print("<<report>>")

        out = io.StringIO()
        with (
            mock.patch.object(superuserloginlink, "create_first", return_value=JANE),
            mock.patch.object(superuserloginlink, "login_link", return_value=LINK),
            mock.patch.object(setup, "google_step", return_value=google) as google_step,
            mock.patch.object(setup, "plan_pi", side_effect=planned) as planned_pi,
            mock.patch.object(setup, "pi_test", side_effect=tested) as pi_test,
            mock.patch.object(setup, "print_report", side_effect=reported),
            contextlib.redirect_stdout(out),
        ):
            code = setup.run_first(args)
        planned_pi.assert_called_once_with(args.pi_provider)
        google_step.assert_called_once_with(setup.values_of(args))
        self.events = events
        return code, out.getvalue(), pi_test

    def test_the_steps_then_the_test_then_the_report(self) -> None:
        """The steps run, pi is tested, the report prints, in that order.

        - the test gets the planned provider and the key
        - exit 0, with the report on stdout
        """
        code, out, pi_test = self.run_first()
        self.assertEqual((code, self.events), (0, ["plan", "test", "report"]))
        pi_test.assert_called_once_with(ZAI, "")
        self.assertEqual(out, "<<report>>\n")

    def test_a_key_on_the_command_line_reaches_the_test(self) -> None:
        """A --pi-key given rides to pi's test as given; nothing else changes.

        - exit 0
        - pi's test gets the flag's key
        """
        code, _out, pi_test = self.run_first(replace(ARGS, pi_key="flag-key"))
        self.assertEqual(code, 0)
        pi_test.assert_called_once_with(ZAI, "flag-key")

    def test_an_unknown_provider_prints_the_report_and_tests_nothing(self) -> None:
        """With no provider to name, the report prints and nothing is tested.

        - exit 0: the report is the whole outcome
        """
        unknown = setup.PiPlan(provider_id="nope", provider=None, known=["zai"])
        code, out, pi_test = self.run_first(plan=unknown)
        self.assertEqual((code, self.events, out), (0, ["plan", "report"], "<<report>>\n"))
        pi_test.assert_not_called()

    def test_ctrl_c_is_ignored_through_the_run(self) -> None:
        """ctrl+c cannot end the run: a half-made superuser is worse than a late one.

        - SIGINT is ignored by the time the registry is asked
        """
        seen: list[object] = []
        code, _out, _tested = self.run_first(seen=seen)
        self.assertEqual((code, seen), (0, [signal.SIG_IGN]))

    def test_crash_propagates(self) -> None:
        """A failing step is Python's own traceback: it propagates.

        - nothing is printed or tested
        """
        refusal = "createuser failed (exit code 1): database is unreachable"
        out = io.StringIO()
        with (
            mock.patch.object(
                superuserloginlink,
                "create_first",
                side_effect=superuserloginlink.SetupError(refusal),
            ),
            mock.patch.object(setup, "plan_pi") as planned,
            mock.patch.object(setup, "pi_test") as tested,
            contextlib.redirect_stdout(out),
            self.assertRaisesRegex(superuserloginlink.SetupError, r"^createuser failed"),
        ):
            setup.main(argv())
        self.assertEqual(out.getvalue(), "")
        planned.assert_not_called()
        tested.assert_not_called()


class ArgsTests(unittest.TestCase):
    """The installer's eight flags, each checked for shape.

    Tests parse argument lists and read what comes back, or what refuses.

    - test_the_flags_parse, the origin drops its spaces and trailing slash
    - test_a_key_flag_parses, --pi-key arrives; absent, it is empty
    - test_a_placeholder_is_refused, brackets or an ellipsis in any value
    - test_a_bad_origin_is_refused
    - test_a_bad_name_is_refused, a space, a digit first, an underscore, 51 letters
    - test_a_bad_email_is_refused, no at-sign, or too long
    - test_a_bad_provider_is_refused
    - test_a_half_google_pair_is_refused
    - test_a_bad_google_pair_is_refused
    - test_a_missing_flag_is_argparse_s_own_refusal, a usage text and code 2
    """

    def refusal(self, flags: list[str]) -> str:
        """Return the message parse_args() refuses ``flags`` with."""
        # Every refusal starts with its flag; argparse's own exits carry a code, not that.
        with self.assertRaisesRegex(SystemExit, r"^--") as raised:
            setup.parse_args(flags)
        return str(raised.exception.code)

    def test_the_flags_parse(self) -> None:
        """Every flag comes through; the origin loses its spaces and trailing slash.

        - Google's pair arrives whole
        """
        found = setup.parse_args(
            [
                *argv(**{"--base-url": "https://ribbeans.example /"}),
                "--google-key",
                CLIENT_ID,
                "--google-secret",
                SECRET,
            ]
        )
        self.assertEqual(found, WITH_GOOGLE)
        self.assertEqual(setup.parse_args(argv()), ARGS)

    def test_a_key_flag_parses(self) -> None:
        """--pi-key arrives as given; absent, it is empty.

        - given: InstallArgs carries it
        - absent: the empty string
        """
        found = setup.parse_args([*argv(), "--pi-key", "sk-test"])
        self.assertEqual(found, replace(ARGS, pi_key="sk-test"))
        self.assertEqual(setup.parse_args(argv()).pi_key, "")

    def test_a_placeholder_is_refused(self) -> None:
        """A value still carrying brackets or an ellipsis is refused, naming its flag.

        - every flag gets the same line, whichever shape the value otherwise has
        """
        placeholders = (
            ("--base-url", "https://<host>"),
            ("--first-name", "<first>"),
            ("--last-name", "<last>"),
            ("--email", "<jane@example.com>"),
            ("--pi-provider", "<provider>"),
            ("--pi-key", "<key>"),
            ("--google-key", "1234-abc.apps…"),
            ("--google-secret", "GOCSPX-…"),
        )
        for flag, value in placeholders:
            with self.subTest(flag=flag):
                flags = [*argv(**{flag: value})] if flag in FLAGS else [*argv(), flag, value]
                self.assertEqual(
                    self.refusal(flags),
                    f"{flag}: a placeholder is not a value (got: '{value}')",
                )

    def test_a_bad_origin_is_refused(self) -> None:
        """An origin that is not https://host[:port] is refused with its text.

        - the hint names the shape
        """
        for origin in (
            "http://ribbeans.example",
            "ribbeans.example",
            "https://ribbeans.example/path",
        ):
            with self.subTest(origin=origin):
                self.assertEqual(
                    self.refusal(argv(**{"--base-url": origin})),
                    f"--base-url must be {setup.ORIGIN_HINT} (got: '{origin}')",
                )

    def test_a_bad_name_is_refused(self) -> None:
        """A name of the wrong shape is refused for either flag.

        - the hint is the createuser command's own
        """
        for flag in ("--first-name", "--last-name"):
            for name in ("Jane Doe", "3Jane", "Jane_Doe", "J" * 51):
                with self.subTest(flag=flag, name=name):
                    self.assertEqual(
                        self.refusal(argv(**{flag: name})),
                        f"{flag}: {NAME_HINT} (got: '{name}')",
                    )

    def test_a_bad_email_is_refused(self) -> None:
        """An email without an at-sign, or one too long, gets the hint.

        - the limit is the RFC 5321 forward-path length
        """
        for email in ("jane.example.com", "jane@" + "x" * 260 + ".com"):
            with self.subTest(email=email[:12]):
                self.assertEqual(
                    self.refusal(argv(**{"--email": email})),
                    f"--email: {EMAIL_HINT} (got: '{email}')",
                )

    def test_a_bad_provider_is_refused(self) -> None:
        """A provider id of the wrong shape is refused with the hint.

        - a stray character, a space, and the empty id: the hint, then the value
        """
        for provider in ("zai%", "openai codex", ""):
            with self.subTest(provider=provider):
                self.assertEqual(
                    self.refusal(argv(**{"--pi-provider": provider})),
                    f"--pi-provider: {setup.PROVIDER_HINT} (got: '{provider}')",
                )

    def test_a_half_google_pair_is_refused(self) -> None:
        """One Google flag of the pair is refused.

        - the key alone, and the secret alone
        - both say the same: GOOGLE_PAIR_HINT
        """
        self.assertEqual(self.refusal([*argv(), "--google-key", CLIENT_ID]), setup.GOOGLE_PAIR_HINT)
        self.assertEqual(self.refusal([*argv(), "--google-secret", SECRET]), setup.GOOGLE_PAIR_HINT)

    def test_a_bad_google_pair_is_refused(self) -> None:
        """A pair of the wrong shape names the wrong flag with its hint.

        - a bad client id names --google-key
        - a bad secret names --google-secret
        """
        self.assertEqual(
            self.refusal([*argv(), "--google-key", "ribbeans.example", "--google-secret", SECRET]),
            f"--google-key: {googleoauth.CLIENT_ID_HINT}",
        )
        self.assertEqual(
            self.refusal([*argv(), "--google-key", CLIENT_ID, "--google-secret", "short"]),
            f"--google-secret: {googleoauth.SECRET_HINT}",
        )

    def test_a_missing_flag_is_argparse_s_own_refusal(self) -> None:
        """A missing or an unknown flag is argparse's refusal: a usage text, code 2.

        - nothing of the first run starts
        """
        missing = ["--base-url", "https://ribbeans.example"]
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaisesRegex(SystemExit, r"^2$"):
            setup.parse_args(missing)
        unknown = [*argv(), "--token", "abc123"]
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaisesRegex(SystemExit, r"^2$"):
            setup.parse_args(unknown)


class CommandTests(unittest.TestCase):
    """The command behind ``./run ribbeanssetup``.

    Tests parse flags with the command's own parser and stand in for the first run.

    - test_help_lists_the_eight_flags, the dispatcher's parser carries them
    - test_the_flags_reach_the_first_run, checked, from the dispatcher's flags
    - test_an_unknown_argument_is_refused, a leftover argument names itself
    """

    FLAGS = (
        "--base-url",
        "--first-name",
        "--last-name",
        "--email",
        "--pi-provider",
        "--pi-key",
        "--google-key",
        "--google-secret",
    )

    def parser(self) -> argparse.ArgumentParser:
        """Return the parser the dispatcher builds for the command."""
        return setup.SetupCommand().build_parser()

    def test_help_lists_the_eight_flags(self) -> None:
        """The command's help carries the installer's eight flags.

        - the dispatcher's parser is the one ``./run ribbeanssetup --help`` prints
        """
        out = io.StringIO()
        with (
            contextlib.redirect_stdout(out),
            self.assertRaisesRegex(SystemExit, r"^0$"),
        ):
            self.parser().parse_args(["--help"])
        for flag in self.FLAGS:
            self.assertIn(flag, out.getvalue())

    def test_the_flags_reach_the_first_run(self) -> None:
        """The flags the dispatcher parsed reach the first run as InstallArgs.

        - Google's pair and pi's key ride along; a bad shape is still refused
        """
        google = ["--google-key", CLIENT_ID, "--google-secret", SECRET, "--pi-key", "sk-test"]
        with (
            mock.patch("ops.setup.run_first", return_value=0) as first,
            self.assertRaisesRegex(SystemExit, r"^0$"),
        ):
            setup.SetupCommand.run(self.parser().parse_args([*argv(), *google]), [])
        first.assert_called_once_with(replace(WITH_GOOGLE, pi_key="sk-test"))
        bad = argv(**{"--first-name": "Jane Doe"})
        with self.assertRaisesRegex(SystemExit, rf"^--first-name: {NAME_HINT}"):
            setup.SetupCommand.run(self.parser().parse_args(bad), [])

    def test_an_unknown_argument_is_refused(self) -> None:
        """A leftover argument is a usage error naming itself.

        - a SystemExit whose message is: unknown argument: --token
        """
        args = self.parser().parse_args(argv())
        with self.assertRaisesRegex(SystemExit, r"^unknown argument: --token$"):
            setup.SetupCommand.run(args, ["--token", "abc123"])


if __name__ == "__main__":
    unittest.main()
