# SPDX-License-Identifier: Apache-2.0
# Copyright Contributors to the Rez Project


"""Unit tests for rez.cli._util."""
from __future__ import annotations

import argparse
import contextlib
import io
import os
import signal
import types
import unittest
from unittest.mock import MagicMock, patch

from rez.tests.util import TestBase, restore_os_environ


class TestCliUtil(TestBase):
    """Tests for rez.cli._util."""

    def test_env_var_true(self):
        from rez.cli._util import _env_var_true

        with restore_os_environ():
            for val in ("1", "true", "TRUE", "on", "yes"):
                os.environ["_REZ_TEST_FLAG"] = val
                self.assertTrue(_env_var_true("_REZ_TEST_FLAG"))
            for val in ("0", "false", "", "no"):
                os.environ["_REZ_TEST_FLAG"] = val
                self.assertFalse(_env_var_true("_REZ_TEST_FLAG"))

    def test_print_items(self):
        from rez.cli._util import print_items

        # Non-tty stream -> one item per line
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            print_items(["a", "b"], stream=buf)
        self.assertEqual(buf.getvalue().splitlines(), ["a", "b"])

        # TTY stream -> space-separated
        tty_stream = MagicMock()
        tty_stream.isatty.return_value = True
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            print_items(["a", "b"], stream=tty_stream)
        self.assertEqual(buf.getvalue().strip(), "a b")

        # isatty raises -> falls back to one item per line
        bad_stream = MagicMock()
        bad_stream.isatty.side_effect = RuntimeError("broken")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            print_items(["x", "y"], stream=bad_stream)
        self.assertEqual(buf.getvalue().splitlines(), ["x", "y"])

    def test_lazy_argument_parser_and_subparsers(self):
        from rez.cli._util import LazyArgumentParser

        root = LazyArgumentParser(prog="rez")
        subs = root.add_subparsers(dest="cmd")

        def setup_foo(name, parser):
            parser.add_argument("--flag", action="store_true")
            return "foo help text"

        def setup_hidden(name, parser):
            return argparse.SUPPRESS

        subs.add_parser("foo", help="placeholder", setup_subparser=setup_foo)
        subs.add_parser("hidden", help="placeholder", setup_subparser=setup_hidden)

        # Unknown parser raises ArgumentError
        with self.assertRaises(argparse.ArgumentError):
            subs(root, argparse.Namespace(), ["nonexistent"])

        # format_help triggers _setup_all_subparsers and sets help / suppresses hidden
        help_text = root.format_help()
        self.assertIn("foo help text", help_text)
        self.assertEqual([a.dest for a in subs._choices_actions], ["foo"])

        # Parsing foo works
        ns = root.parse_args(["foo", "--flag"])
        self.assertTrue(ns.flag)

    def test_load_plugin_cmd(self):
        from rez.cli._util import load_plugin_cmd

        mod_ok = types.SimpleNamespace(__name__="plugin_ok")
        mod_bad = types.SimpleNamespace(__name__="plugin_bad", command_behavior="not_a_dict")

        fake_pm = MagicMock()
        fake_pm.get_plugins.return_value = ["ok", "bad"]
        fake_pm.get_plugin_module.side_effect = lambda _t, name: mod_ok if name == "ok" else mod_bad

        self.update_settings({"debug_plugins": True})
        with patch("rez.plugin_managers.plugin_manager", fake_pm), \
                patch("rez.utils.logging_.print_debug"):
            result = load_plugin_cmd()

        self.assertEqual(result, {"ok": {"module_name": "plugin_ok"}})

    def test_signal_handlers(self):
        import rez.cli._util as cli_util

        orig_int = cli_util._handled_int
        orig_term = cli_util._handled_term
        try:
            with restore_os_environ():
                os.environ.pop("_REZ_NO_KILLPG", None)
                os.environ.pop("_REZ_QUIET_ON_SIG", None)

                # sigint_handler (posix)
                cli_util._handled_int = False
                err = io.StringIO()
                out = io.StringIO()
                with patch("os.name", "posix"), \
                        patch("os.getpgid", return_value=123, create=True), \
                        patch("os.killpg", create=True) as mock_killpg, \
                        contextlib.redirect_stderr(err), \
                        contextlib.redirect_stdout(out):
                    with self.assertRaises(SystemExit) as cm:
                        cli_util.sigint_handler(signal.SIGINT, None)
                self.assertEqual(cm.exception.code, 1)
                self.assertIn("Interrupted by user", err.getvalue())
                mock_killpg.assert_called_once_with(123, signal.SIGINT)

                # Second call when _handled_int is already True is a no-op
                cli_util.sigint_handler(signal.SIGINT, None)

                # sigterm_handler with _REZ_NO_KILLPG=1 and _REZ_QUIET_ON_SIG=1
                os.environ["_REZ_NO_KILLPG"] = "1"
                os.environ["_REZ_QUIET_ON_SIG"] = "1"
                cli_util._handled_term = False
                err = io.StringIO()
                with contextlib.redirect_stderr(err), \
                        contextlib.redirect_stdout(io.StringIO()):
                    with self.assertRaises(SystemExit) as cm:
                        cli_util.sigterm_handler(signal.SIGTERM, None)
                self.assertEqual(cm.exception.code, 1)
                self.assertEqual(err.getvalue(), "")

                # sigbase_handler Windows branch
                os.environ.pop("_REZ_NO_KILLPG", None)
                with patch("os.name", "nt"), \
                        patch("os.kill") as mock_kill, \
                        patch.object(signal, "CTRL_C_EVENT", 0, create=True), \
                        contextlib.redirect_stdout(io.StringIO()):
                    with self.assertRaises(SystemExit) as cm:
                        cli_util.sigbase_handler(signal.SIGINT, None)
                self.assertEqual(cm.exception.code, 1)
                mock_kill.assert_called_once()
        finally:
            cli_util._handled_int = orig_int
            cli_util._handled_term = orig_term


if __name__ == "__main__":
    unittest.main()
