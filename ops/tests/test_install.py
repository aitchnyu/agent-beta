"""Tests for deploy/install.sh's argument check — the installer refuses before it changes anything.

No VM and no network: the check-only mode parses the flags, checks them
and exits ahead of the root guard. Every refusal is compared with
ribbeanssetup's own message for the same flags (ops/setup.py), so the two
checks cannot drift.

Class inventory:

- CheckArgsTests, the flags through ``install.sh --check-args``, with
  and without a terminal
"""

from __future__ import annotations

import os
import pty
import subprocess
import unittest
from pathlib import Path

from ops import setup

INSTALL_SH = Path(__file__).resolve().parents[2] / "deploy" / "install.sh"
ARGPARSE_REFUSAL = 2  # argparse's own exit code for a missing or an unknown flag
GOOD = [
    "--base-url",
    "https://ribbeans.example",
    "--first-name",
    "O'Brien",
    "--last-name",
    "Doe",
    "--email",
    "jane@example.com",
    "--pi-provider",
    "zai",
]
GOOGLE_KEY = ["--google-key", "1234567890-abc123.apps.googleusercontent.com"]
GOOGLE_SECRET = ["--google-secret", "GOCSPX-" + "x" * 30]


def check(flags: list[str], *, terminal: bool = False) -> tuple[int, str]:
    """Run ``install.sh --check-args``; return its exit code and what it said.

    ``terminal`` runs it with a pty on stdout, as the operator's shell has.
    """
    command = ["bash", str(INSTALL_SH), "--check-args", *flags]
    if not terminal:
        done = subprocess.run(command, capture_output=True, text=True, check=False)
        return done.returncode, (done.stdout + done.stderr).replace("\r", "")
    master, slave = pty.openpty()
    try:
        driven = subprocess.run(
            command, stdout=slave, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, check=False
        )
    finally:
        os.close(slave)
    said = b""
    while True:
        try:
            chunk = os.read(master, 4096)
        except OSError:  # every writer is gone: Linux answers EIO once the pty is drained
            break
        if not chunk:
            break
        said += chunk
    os.close(master)
    return driven.returncode, said.decode(errors="replace").replace("\r", "")


def last_line(said: str) -> str:
    """Return the last line a refusal printed: usage comes first, the reason last."""
    return said.strip().splitlines()[-1].strip()


def ribbeanssetup_says(flags: list[str]) -> str | None:
    """Return what parse_args() refuses these flags with; None when it takes them."""
    try:
        setup.parse_args(flags)
    except SystemExit as error:
        return None if error.code == ARGPARSE_REFUSAL else str(error.code)
    return None


def with_value(flag: str, value: str) -> list[str]:
    """Return GOOD with the flag's value replaced, or the pair appended when GOOD lacks it."""
    flags = list(GOOD)
    if flag in flags:
        flags[flags.index(flag) + 1] = value
    else:
        flags += [flag, value]
    return flags


class CheckArgsTests(unittest.TestCase):
    """The installer's flags through ``install.sh --check-args``.

    Tests run the real script; the terminal cases run it under a pty.

    - test_good_flags_pass, without and with a terminal
    - test_a_pi_key_passes, the key needs no shape of its own
    - test_a_whole_google_pair_passes
    - test_the_origin_is_needed_and_checked
    - test_names_and_the_email_are_checked, with ribbeanssetup's own messages
    - test_the_provider_is_checked, with ribbeanssetup's own message
    - test_an_empty_value_is_a_missing_one, for every flag
    - test_a_placeholder_is_refused, for every flag, with ribbeanssetup's own message
    - test_a_terminal_needs_the_first_run_s_flags, and a driven run does not
    - test_google_is_both_or_neither, with ribbeanssetup's own messages
    - test_release_and_branch_clash, and an unknown flag is refused, without
      saying a --flag=value value back
    """

    def test_good_flags_pass(self) -> None:
        """The flags pass the check, terminal or not.

        - an apostrophe in a name is taken as is
        - nothing installs: the check exits with "args ok"
        """
        for terminal in (False, True):
            with self.subTest(terminal=terminal):
                code, said = check(GOOD, terminal=terminal)
                self.assertEqual(code, 0)
                self.assertEqual(said.strip(), "args ok")
                self.assertNotIn("REFUSING", said)

    def test_a_pi_key_passes(self) -> None:
        """A pi key passes the check; it needs no shape of its own.

        - exit 0, with: args ok
        """
        code, said = check([*GOOD, "--pi-key", "sk-test"])
        self.assertEqual((code, said.strip()), (0, "args ok"))

    def test_a_whole_google_pair_passes(self) -> None:
        """Both Google flags pass the check.

        - exit 0, with: args ok
        """
        code, said = check([*GOOD, *GOOGLE_KEY, *GOOGLE_SECRET])
        self.assertEqual((code, said.strip()), (0, "args ok"))

    def test_the_origin_is_needed_and_checked(self) -> None:
        """No origin, or one of the wrong shape, is refused.

        - the shape's message is ribbeanssetup's own
        """
        without = GOOD[2:]
        code, said = check(without)
        self.assertEqual(code, 1)
        self.assertEqual(last_line(said), "--base-url is needed: https://host[:port]")
        for origin in (
            "http://ribbeans.example",
            "ribbeans.example",
            "https://ribbeans.example/path",
        ):
            with self.subTest(origin=origin):
                flags = with_value("--base-url", origin)
                code, said = check(flags)
                self.assertEqual(code, 1)
                self.assertEqual(last_line(said), ribbeanssetup_says(flags))
                self.assertIsNotNone(ribbeanssetup_says(flags))

    def test_names_and_the_email_are_checked(self) -> None:
        """A name or an email of the wrong shape is refused.

        - the message is ribbeanssetup's own, so the two checks agree
        """
        for flag, value in (
            ("--first-name", "Jane Doe"),
            ("--first-name", "3Jane"),
            ("--last-name", "Jane_Doe"),
            ("--email", "jane.example.com"),
            ("--email", "jane@" + "x" * 260 + ".com"),
        ):
            with self.subTest(flag=flag, value=value[:16]):
                flags = with_value(flag, value)
                code, said = check(flags)
                self.assertEqual(code, 1)
                self.assertEqual(last_line(said), ribbeanssetup_says(flags))

    def test_the_provider_is_checked(self) -> None:
        """A provider id of the wrong shape is refused, in ribbeanssetup's words.

        - a stray character, and a space
        - exit 1, the same last line ribbeanssetup gives
        """
        for provider in ("zai%", "openai codex"):
            with self.subTest(provider=provider):
                flags = with_value("--pi-provider", provider)
                code, said = check(flags)
                self.assertEqual(code, 1)
                self.assertEqual(last_line(said), ribbeanssetup_says(flags))

    def test_an_empty_value_is_a_missing_one(self) -> None:
        """An empty value is refused as a missing one, for every flag that takes a value.

        - six flags, one after the other
        - exit 1, the same last line ribbeanssetup gives
        """
        for flag in (
            "--base-url",
            "--first-name",
            "--pi-provider",
            "--pi-key",
            "--google-key",
            "--release",
        ):
            with self.subTest(flag=flag):
                code, said = check(with_value(flag, ""))
                self.assertEqual((code, last_line(said)), (1, f"{flag} needs a value"))

    def test_a_placeholder_is_refused(self) -> None:
        """A value still carrying brackets or an ellipsis is refused for every flag.

        - the message is ribbeanssetup's own, so the two checks agree
        """
        placeholders = (
            ("--base-url", "https://<host>"),
            ("--first-name", "<first>"),
            ("--last-name", "<last>"),
            ("--email", "<jane@example.com>"),
            ("--pi-provider", "<provider>"),
            ("--pi-key", "<key>"),
            ("--google-key", "1234567890-abc123.apps…"),
            ("--google-secret", "GOCSPX-…"),
        )
        for flag, value in placeholders:
            with self.subTest(flag=flag):
                flags = with_value(flag, value)
                code, said = check(flags)
                self.assertEqual(code, 1)
                self.assertEqual(last_line(said), ribbeanssetup_says(flags))

    def test_a_terminal_needs_the_first_run_s_flags(self) -> None:
        """With a terminal the first run follows, so its flags are needed.

        - a driven run (no terminal) passes without them
        - each missing flag is named
        """
        origin_only = GOOD[:2]
        code, said = check(origin_only)
        self.assertEqual((code, said.strip()), (0, "args ok"))
        for missing in ("--first-name", "--last-name", "--email", "--pi-provider"):
            with self.subTest(missing=missing):
                kept = list(GOOD)
                at = kept.index(missing)
                del kept[at : at + 2]
                code, said = check(kept, terminal=True)
                self.assertEqual(code, 1)
                self.assertEqual(last_line(said), f"{missing} is needed")

    def test_google_is_both_or_neither(self) -> None:
        """One Google flag, or a pair of the wrong shape, is refused.

        - the message is ribbeanssetup's own
        """
        pairs = (
            GOOGLE_KEY,
            GOOGLE_SECRET,
            ["--google-key", "ribbeans.example", *GOOGLE_SECRET],
            [*GOOGLE_KEY, "--google-secret", "short"],
        )
        for pair in pairs:
            with self.subTest(pair=pair):
                flags = [*GOOD, *pair]
                code, said = check(flags)
                self.assertEqual(code, 1)
                self.assertEqual(last_line(said), ribbeanssetup_says(flags))

    def test_release_and_branch_clash(self) -> None:
        """Both a release and a branch is refused; so is an unknown flag.

        - both at once: the mutual-exclusion line
        - an unknown flag: unknown flag: --token, then how flags are written
        - --pi-key=value is refused without the value ever being said back
        - each exits 1
        """
        code, said = check([*GOOD, "--release", "v1", "--branch", "main"])
        self.assertEqual(
            (code, last_line(said)), (1, "--branch and --release are mutually exclusive")
        )
        how = "(write each flag and its value as two words)"
        code, said = check([*GOOD, "--token", "abc123"])
        self.assertEqual((code, last_line(said)), (1, f"unknown flag: --token {how}"))
        code, said = check([*GOOD, "--pi-key=sk-test"])
        self.assertEqual((code, last_line(said)), (1, f"unknown flag: --pi-key {how}"))
        self.assertNotIn("sk-test", said)


if __name__ == "__main__":
    unittest.main()
