# SPDX-License-Identifier: Apache-2.0
# Copyright Contributors to the Rez Project


"""Unit tests for rez.cli.test."""
from __future__ import annotations

import argparse
import contextlib
import io
import os
import unittest
from unittest.mock import MagicMock, patch

from rez.tests.util import TestBase


def _make_parser(setup_fn, completions=False):
    parser = argparse.ArgumentParser(prog="rez-test")
    parser.add_argument("-v", "--verbose", action="count", default=0)
    setup_fn(parser, completions=completions)
    return parser


class TestCliTest(TestBase):
    """Tests for rez.cli.test."""

    def test_setup_parser_completions(self):
        from rez.cli.test import setup_parser

        parser = _make_parser(setup_parser, completions=True)
        opts = parser.parse_args(["-l", "--dry-run", "-s", "foo-1.0", "unit"])
        self.assertTrue(opts.list)
        self.assertTrue(opts.dry_run)
        self.assertTrue(opts.stop_on_fail)
        self.assertEqual(opts.PKG, "foo-1.0")
        self.assertEqual(opts.TEST, ["unit"])

    def test_command_validation_errors(self):
        from rez.cli.test import command, setup_parser

        parser = _make_parser(setup_parser)

        # --inplace with --no-local
        opts = parser.parse_args(["--inplace", "--nl", "foo"])
        with self.assertRaises(SystemExit) as cm:
            with contextlib.redirect_stderr(io.StringIO()):
                command(opts, parser)
        self.assertEqual(cm.exception.code, 2)

        # extra_arg_groups with multiple tests
        opts = parser.parse_args(["foo", "t1", "t2"])
        with self.assertRaises(SystemExit) as cm:
            with contextlib.redirect_stderr(io.StringIO()):
                command(opts, parser, extra_arg_groups=[["--flag"]])
        self.assertEqual(cm.exception.code, 2)

    def test_command_no_tests_list_and_no_default_tests(self):
        from rez.cli.test import command, setup_parser

        parser = _make_parser(setup_parser)
        runner = MagicMock()
        runner.get_package.return_value = MagicMock(uri="/pkg")

        # No tests found
        runner.get_test_names.return_value = []
        opts = parser.parse_args(["foo"])
        err = io.StringIO()
        with patch("rez.package_test.PackageTestRunner", return_value=runner), \
                contextlib.redirect_stderr(err):
            with self.assertRaises(SystemExit) as cm:
                command(opts, parser)
        self.assertEqual(cm.exception.code, 0)
        self.assertIn("No tests found", err.getvalue())

        # --list with tty stdout
        runner.get_test_names.return_value = ["unit", "lint"]
        opts = parser.parse_args(["-l", "foo"])
        out = io.StringIO()
        with patch("rez.package_test.PackageTestRunner", return_value=runner), \
                patch("sys.stdout", out), \
                patch.object(out, "isatty", return_value=True):
            with self.assertRaises(SystemExit) as cm:
                command(opts, parser)
        self.assertEqual(cm.exception.code, 0)
        self.assertIn("Tests defined in /pkg:", out.getvalue())
        self.assertIn("unit\nlint", out.getvalue())

        # No tests with default run_on tag
        runner.find_requested_test_names.return_value = []
        opts = parser.parse_args(["--paths", "/p1" + os.pathsep, "foo"])
        err = io.StringIO()
        with patch("rez.package_test.PackageTestRunner", return_value=runner), \
                contextlib.redirect_stderr(err):
            with self.assertRaises(SystemExit) as cm:
                command(opts, parser)
        self.assertEqual(cm.exception.code, 0)
        self.assertIn("default", err.getvalue())

    def test_command_runs_tests_and_returns_exitcode(self):
        from rez.cli.test import command, setup_parser

        parser = _make_parser(setup_parser)
        runner = MagicMock()
        runner.get_package.return_value = MagicMock(uri="/pkg")
        runner.get_test_names.return_value = ["unit"]
        runner.find_requested_test_names.return_value = ["unit"]
        runner.stopped_on_fail = False
        runner.run_test.return_value = 3

        opts = parser.parse_args(["--nl", "foo", "unit"])
        with patch("rez.package_test.PackageTestRunner", return_value=runner) as mock_runner_cls, \
                contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit) as cm:
                command(opts, parser, extra_arg_groups=[["-k", "fast"]])
        self.assertEqual(cm.exception.code, 3)
        self.assertFalse(mock_runner_cls.call_args[1]["dry_run"])
        runner.run_test.assert_called_once_with("unit", extra_test_args=["-k", "fast"])
        runner.print_summary.assert_called_once()

        # --dry-run passes dry_run=True
        runner.reset_mock()
        opts_dry = parser.parse_args(["--dry-run", "foo", "unit"])
        with patch("rez.package_test.PackageTestRunner", return_value=runner) as mock_runner_cls, \
                contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit) as cm:
                command(opts_dry, parser)
        self.assertEqual(cm.exception.code, 3)
        self.assertTrue(mock_runner_cls.call_args[1]["dry_run"])


if __name__ == "__main__":
    unittest.main()
