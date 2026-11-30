"""Tests for ops/piauth.py — pi's providers, its credentials and the test prompt.

Tests script the one node call, read the argv a command builds, write to
a temporary credentials file, or stand in for the pi commands themselves.

Class inventory:

- CatalogTests, every provider comes back with how it authenticates
- LoginCommandTests, pi's own login command per provider
- CheckCommandTests, the test prompt that proves the credential
- LoginTests, a sign-in provider's login on this terminal, ctrl+c kept
- StoreKeyTests, a key written into pi's credentials file
- TestPromptTests, the prompt's exit code back, or why it could not run
"""

from __future__ import annotations

import asyncio
import json
import signal
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ops import piauth

# What pi 1.6.1's registry prints on a machine with a zai key and an
# OpenAI account (Nov 26): the shape, not the whole list.
REGISTRY_JSON = json.dumps(
    {
        "zai": {"oauth": False, "api_key": True},
        "openai": {"oauth": True, "api_key": True},
    }
)


def completed(
    exit_code: int = 0, stdout_bytes: bytes = b"", stderr_bytes: bytes = b""
) -> mock.AsyncMock:
    """Return a finished subprocess: communicate() → (out, err), rc set."""
    proc = mock.AsyncMock()
    proc.communicate.return_value = (stdout_bytes, stderr_bytes)
    proc.returncode = exit_code
    return proc


class CatalogTests(unittest.TestCase):
    """Every provider comes back with how it authenticates.

    Tests script the one node call and compare the whole catalog.

    - test_catalog, ids and capabilities from the registry at its
      hardcoded path, in one call
    - test_registry_failure_raises, an unreadable registry raises with its
      own last line
    - test_registry_bad_json_propagates, a registry that prints no JSON
      raises the raw decoder error
    """

    def test_catalog(self) -> None:
        """The catalog carries both ways to authenticate per provider.

        - zai takes a key only; openai takes a key and a sign-in
        - one node call imports pi's library entry at its hardcoded path
        """
        exec_mock = mock.AsyncMock(return_value=completed(stdout_bytes=REGISTRY_JSON.encode()))
        with mock.patch("ops.piauth.asyncio.create_subprocess_exec", exec_mock) as spawn:
            self.assertEqual(
                asyncio.run(piauth.catalog()),
                [
                    piauth.Provider(id="zai", uses_oauth=False, uses_api_key=True),
                    piauth.Provider(id="openai", uses_oauth=True, uses_api_key=True),
                ],
            )
        self.assertEqual(len(spawn.await_args_list), 1)
        assert spawn.await_args is not None
        self.assertEqual(spawn.await_args.args[:3], ("node", "--input-type=module", "-e"))
        self.assertIn(f'import * as pi from "{piauth.PI_ENTRY}";', spawn.await_args.args[3])

    def test_registry_failure_raises(self) -> None:
        """A failing node registry raises — defaulting would print the wrong way in.

        - the message is the registry command's own failure line
        """
        exec_mock = mock.AsyncMock(
            return_value=completed(exit_code=1, stderr_bytes=b"node: no module")
        )
        with (
            mock.patch("ops.piauth.asyncio.create_subprocess_exec", exec_mock),
            self.assertRaisesRegex(
                piauth.PiError, r"^auth registry failed \(exit code 1\): node: no module$"
            ),
        ):
            asyncio.run(piauth.catalog())

    def test_registry_bad_json_propagates(self) -> None:
        """A registry that prints no JSON raises the raw decoder error.

        - nothing wraps it
        """
        exec_mock = mock.AsyncMock(return_value=completed(stdout_bytes=b"not json"))
        with (
            mock.patch("ops.piauth.asyncio.create_subprocess_exec", exec_mock),
            self.assertRaisesRegex(json.JSONDecodeError, r"^Expecting value"),
        ):
            asyncio.run(piauth.catalog())


class LoginCommandTests(unittest.TestCase):
    """pi's own login command per provider.

    Tests read the argv each provider builds.

    - test_key_provider_gets_api_key, a provider that takes a key gets
      --api-key, so pi asks for it itself
    - test_provider_with_both_starts_with_the_key, key and sign-in both
      offered still starts with --api-key
    - test_sign_in_only_provider_gets_no_browser, a provider with only a
      sign-in gets --no-browser
    """

    def test_key_provider_gets_api_key(self) -> None:
        """A key-only provider gets --api-key.

        - the command is pi auth login <provider> --api-key
        """
        provider = piauth.Provider(id="zai", uses_api_key=True)
        self.assertEqual(
            piauth.login_command(provider), ["pi", "auth", "login", "zai", "--api-key"]
        )

    def test_provider_with_both_starts_with_the_key(self) -> None:
        """A provider offering both a key and a sign-in starts with the key.

        - --api-key, not --no-browser
        """
        provider = piauth.Provider(id="openai", uses_oauth=True, uses_api_key=True)
        self.assertEqual(
            piauth.login_command(provider),
            ["pi", "auth", "login", "openai", "--api-key"],
        )

    def test_sign_in_only_provider_gets_no_browser(self) -> None:
        """A sign-in-only provider gets --no-browser.

        - the remote machine has no browser to open
        """
        provider = piauth.Provider(id="github-copilot", uses_oauth=True)
        self.assertEqual(
            piauth.login_command(provider),
            ["pi", "auth", "login", "github-copilot", "--no-browser"],
        )


class CheckCommandTests(unittest.TestCase):
    """The test prompt that proves the credential.

    Tests read the argv.

    - test_one_prompt_on_pi_s_own_model, nothing names a model, and no
      session is left behind
    """

    def test_one_prompt_on_pi_s_own_model(self) -> None:
        """The check is one prompt, answered by the model pi has selected.

        - --print runs it and exits; --no-session keeps it out of the session list
        """
        self.assertEqual(
            piauth.VERIFY_COMMAND,
            ["pi", "--print", "Reply with just: ok", "--no-session"],
        )


class LoginTests(unittest.TestCase):
    """pi's login, run on this terminal for the operator.

    Tests stand in for subprocess.run and read the SIGINT disposition.

    - test_pi_s_own_command_runs_on_this_terminal, nothing captured, its
      ctrl+c restored
    - test_unignore_sigint_gives_the_child_its_ctrl_c_back
    """

    def test_pi_s_own_command_runs_on_this_terminal(self) -> None:
        """The command is the one the report prints, with stdio left alone.

        - preexec_fn is unignore_sigint, so the operator can cancel it
        """
        with mock.patch.object(subprocess, "run", return_value=mock.Mock(returncode=1)) as run:
            piauth.login(piauth.Provider(id="zai", uses_api_key=True))
        run.assert_called_once_with(
            ["pi", "auth", "login", "zai", "--api-key"],
            check=False,
            preexec_fn=piauth.unignore_sigint,
        )

    def test_unignore_sigint_gives_the_child_its_ctrl_c_back(self) -> None:
        """A child that runs unignore_sigint first starts with SIGINT at its default.

        - whatever the parent had, here ignored
        """
        self.addCleanup(signal.signal, signal.SIGINT, signal.getsignal(signal.SIGINT))
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        piauth.unignore_sigint()
        self.assertIs(signal.getsignal(signal.SIGINT), signal.SIG_DFL)


class StoreKeyTests(unittest.TestCase):
    """A key stored in pi's credentials file, the way pi's own login writes it.

    Tests point AUTH_FILE into a temporary directory, removed after each.

    - test_the_key_lands_under_the_provider_s_name, with pi's two fields,
      and nothing left beside the file
    - test_another_provider_s_login_stays
    - test_the_file_is_private_to_the_user
    - test_an_unwritable_file_raises
    - test_a_broken_file_raises
    - test_a_failed_write_leaves_the_old_file_whole
    """

    def setUp(self) -> None:
        """Point pi's credentials file into a temporary directory.

        - removed again after each test
        """
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        directory = Path(temporary.name) / ".pi" / "agent"
        patcher = mock.patch.object(piauth, "AUTH_FILE", directory / "auth.json")
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_the_key_lands_under_the_provider_s_name(self) -> None:
        """The file maps the provider to type and key, and nothing else.

        - exactly pi's two fields, under the provider's name
        - nothing is left beside the file
        """
        piauth.store_key(piauth.Provider(id="zai", uses_api_key=True), "sk-test")
        self.assertEqual(
            piauth.AUTH_FILE.read_text(encoding="utf-8"),
            '{\n  "zai": {\n    "type": "api_key",\n    "key": "sk-test"\n  }\n}\n',
        )
        self.assertEqual([entry.name for entry in piauth.AUTH_FILE.parent.iterdir()], ["auth.json"])

    def test_another_provider_s_login_stays(self) -> None:
        """A provider already in the file keeps its login.

        - the other provider's entry is untouched
        - the new one is added beside it
        """
        piauth.AUTH_FILE.parent.mkdir(parents=True)
        piauth.AUTH_FILE.write_text(
            '{"openai-codex": {"type": "oauth", "access": "a"}}', encoding="utf-8"
        )
        piauth.store_key(piauth.Provider(id="zai", uses_api_key=True), "sk-test")
        held = json.loads(piauth.AUTH_FILE.read_text(encoding="utf-8"))
        self.assertEqual(
            held,
            {
                "openai-codex": {"type": "oauth", "access": "a"},
                "zai": {"type": "api_key", "key": "sk-test"},
            },
        )

    def test_the_file_is_private_to_the_user(self) -> None:
        """The file is created 0600, and an older wider one is tightened.

        - created 0600, in a 0700 directory
        - an older 0644 one comes back 0600
        """
        piauth.store_key(piauth.Provider(id="zai", uses_api_key=True), "sk-test")
        self.assertEqual(stat.S_IMODE(piauth.AUTH_FILE.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(piauth.AUTH_FILE.parent.stat().st_mode), 0o700)
        piauth.AUTH_FILE.chmod(0o644)
        piauth.store_key(piauth.Provider(id="zai", uses_api_key=True), "sk-again")
        self.assertEqual(stat.S_IMODE(piauth.AUTH_FILE.stat().st_mode), 0o600)

    def test_an_unwritable_file_raises(self) -> None:
        """A path that cannot hold the file raises PiError naming the cause.

        - the message starts with: pi's key could not be stored:
        """
        piauth.AUTH_FILE.parent.parent.mkdir()
        piauth.AUTH_FILE.parent.write_text("in the way", encoding="utf-8")  # a file, not a dir
        with self.assertRaisesRegex(piauth.PiError, r"^pi's key could not be stored: "):
            piauth.store_key(piauth.Provider(id="zai", uses_api_key=True), "sk-test")

    def test_a_broken_file_raises(self) -> None:
        """A file that is not JSON raises PiError; nothing replaces it.

        - the message starts with: pi's key could not be stored:
        - the broken file is left as it was
        """
        piauth.AUTH_FILE.parent.mkdir(parents=True)
        piauth.AUTH_FILE.write_text("{not json", encoding="utf-8")
        with self.assertRaisesRegex(piauth.PiError, r"^pi's key could not be stored: "):
            piauth.store_key(piauth.Provider(id="zai", uses_api_key=True), "sk-test")
        self.assertEqual(piauth.AUTH_FILE.read_text(encoding="utf-8"), "{not json")

    def test_a_failed_write_leaves_the_old_file_whole(self) -> None:
        """A write that fails raises PiError and changes nothing on disk.

        - the file keeps what it held
        - nothing is left beside it
        """
        piauth.AUTH_FILE.parent.mkdir(parents=True)
        old = '{"zai": {"type": "api_key", "key": "old"}}'
        piauth.AUTH_FILE.write_text(old, encoding="utf-8")
        with (
            mock.patch.object(Path, "write_text", side_effect=OSError("disk full")),
            self.assertRaisesRegex(piauth.PiError, r"^pi's key could not be stored: disk full$"),
        ):
            piauth.store_key(piauth.Provider(id="zai", uses_api_key=True), "sk-test")
        self.assertEqual(piauth.AUTH_FILE.read_text(encoding="utf-8"), old)
        self.assertEqual([entry.name for entry in piauth.AUTH_FILE.parent.iterdir()], ["auth.json"])


class TestPromptTests(unittest.TestCase):
    """The test prompt, run once; only its exit code comes back.

    Tests stand in for subprocess.run.

    - test_pi_s_exit_code_comes_back_as_is, 0 and anything else
    - test_what_pi_prints_is_never_read
    - test_no_pi_raises, a pi that cannot start
    - test_a_timeout_raises_too
    """

    def test_pi_s_exit_code_comes_back_as_is(self) -> None:
        """Exit 0 comes back as 0, which is the pass; exit 1 as 1.

        - 0, the pass
        - 1, a fail
        """
        for code in (0, 1):
            with (
                self.subTest(code=code),
                mock.patch.object(subprocess, "run", return_value=mock.Mock(returncode=code)),
            ):
                self.assertEqual(piauth.test_prompt(), code)

    def test_what_pi_prints_is_never_read(self) -> None:
        """What pi prints goes to /dev/null; the command is the test prompt.

        - stdout and stderr are DEVNULL, nothing is captured
        - the argv is VERIFY_COMMAND
        """
        with mock.patch.object(subprocess, "run", return_value=mock.Mock(returncode=0)) as run:
            piauth.test_prompt()
        self.assertEqual(run.call_args.args[0], piauth.VERIFY_COMMAND)
        self.assertIs(run.call_args.kwargs["stdout"], subprocess.DEVNULL)
        self.assertIs(run.call_args.kwargs["stderr"], subprocess.DEVNULL)
        self.assertNotIn("capture_output", run.call_args.kwargs)

    def test_no_pi_raises(self) -> None:
        """A pi that cannot start raises PiError with the reason.

        - the message is: the test prompt did not finish: <reason>
        """
        with (
            mock.patch.object(subprocess, "run", side_effect=OSError("no pi")),
            self.assertRaisesRegex(piauth.PiError, r"^the test prompt did not finish: no pi$"),
        ):
            piauth.test_prompt()

    def test_a_timeout_raises_too(self) -> None:
        """A provider that never answers raises PiError naming the timeout.

        - the message says timed out
        """
        timeout = subprocess.TimeoutExpired(["pi"], piauth.TIMEOUT)
        with (
            mock.patch.object(subprocess, "run", side_effect=timeout),
            self.assertRaisesRegex(piauth.PiError, r"timed out"),
        ):
            piauth.test_prompt()


if __name__ == "__main__":
    unittest.main()
