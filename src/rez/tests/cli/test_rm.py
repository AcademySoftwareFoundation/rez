# SPDX-License-Identifier: Apache-2.0
# Copyright Contributors to the Rez Project


"""Unit tests for rez.cli.rm."""
from __future__ import annotations

import argparse
import contextlib
import io
import unittest
from unittest.mock import patch

from rez.tests.util import TestBase


def _make_parser(setup_fn, completions=False):
    parser = argparse.ArgumentParser(prog="rez-test")
    parser.add_argument("-v", "--verbose", action="count", default=0)
    setup_fn(parser, completions=completions)
    return parser


class TestCliRm(TestBase):
    """Tests for rez.cli.rm."""

    def test_command_no_action_errors(self):
        from rez.cli.rm import command, setup_parser

        parser = _make_parser(setup_parser)
        opts = parser.parse_args([])
        with self.assertRaises(SystemExit) as cm:
            with contextlib.redirect_stderr(io.StringIO()):
                command(opts, parser)
        self.assertEqual(cm.exception.code, 2)

    def test_remove_package_paths(self):
        from rez.cli.rm import command, setup_parser

        parser = _make_parser(setup_parser)

        # --dry-run not supported with --package
        opts = parser.parse_args(["-p", "foo-1.0", "--dry-run", "/repo"])
        with self.assertRaises(SystemExit) as cm:
            with contextlib.redirect_stderr(io.StringIO()):
                command(opts, parser)
        self.assertEqual(cm.exception.code, 2)

        # Missing PATH
        opts = parser.parse_args(["-p", "foo-1.0"])
        with self.assertRaises(SystemExit) as cm:
            with contextlib.redirect_stderr(io.StringIO()):
                command(opts, parser)
        self.assertEqual(cm.exception.code, 2)

        # Found -> prints Package removed.
        opts = parser.parse_args(["-p", "foo-1.0", "/repo"])
        out = io.StringIO()
        with patch("rez.package_remove.remove_package", return_value=True) as mock_rm, \
                contextlib.redirect_stdout(out):
            command(opts, parser)
        self.assertIn("Package removed.", out.getvalue())
        mock_rm.assert_called_once()

        # Not found -> prints to stderr and exits 1
        err = io.StringIO()
        with patch("rez.package_remove.remove_package", return_value=False), \
                contextlib.redirect_stderr(err):
            with self.assertRaises(SystemExit) as cm:
                command(opts, parser)
        self.assertEqual(cm.exception.code, 1)
        self.assertIn("Package not found.", err.getvalue())

    def test_remove_package_family_paths(self):
        from rez.cli.rm import command, setup_parser
        from rez.exceptions import PackageRepositoryError

        parser = _make_parser(setup_parser)

        # --dry-run not supported
        opts = parser.parse_args(["-f", "foo", "--dry-run", "/repo"])
        with self.assertRaises(SystemExit) as cm:
            with contextlib.redirect_stderr(io.StringIO()):
                command(opts, parser)
        self.assertEqual(cm.exception.code, 2)

        # Missing PATH
        opts = parser.parse_args(["-f", "foo"])
        with self.assertRaises(SystemExit) as cm:
            with contextlib.redirect_stderr(io.StringIO()):
                command(opts, parser)
        self.assertEqual(cm.exception.code, 2)

        # Version provided -> error
        opts = parser.parse_args(["-f", "foo-1.0", "/repo"])
        with self.assertRaises(SystemExit) as cm:
            with contextlib.redirect_stderr(io.StringIO()):
                command(opts, parser)
        self.assertEqual(cm.exception.code, 2)

        # PackageRepositoryError -> stderr + exit 1
        opts = parser.parse_args(["-f", "foo", "/repo"])
        err = io.StringIO()
        with patch("rez.package_remove.remove_package_family", side_effect=PackageRepositoryError("not empty")), \
                contextlib.redirect_stderr(err):
            with self.assertRaises(SystemExit) as cm:
                command(opts, parser)
        self.assertEqual(cm.exception.code, 1)
        self.assertIn("not empty", err.getvalue())

        # Success
        out = io.StringIO()
        with patch("rez.package_remove.remove_package_family", return_value=True) as mock_rm_fam, \
                contextlib.redirect_stdout(out):
            command(opts, parser)
        self.assertIn("Package family removed.", out.getvalue())
        mock_rm_fam.assert_called_once_with("foo", "/repo", force=False)

        # --force-family passes force=True
        opts_force = parser.parse_args(["--force-family", "/repo"])
        out = io.StringIO()
        with patch("rez.package_remove.remove_package_family", return_value=True) as mock_rm_fam, \
                contextlib.redirect_stdout(out):
            command(opts_force, parser)
        self.assertIn("Package family removed.", out.getvalue())
        mock_rm_fam.assert_called_once_with(None, "/repo", force=True)

        # Not found
        err = io.StringIO()
        with patch("rez.package_remove.remove_package_family", return_value=False), \
                contextlib.redirect_stderr(err):
            with self.assertRaises(SystemExit) as cm:
                command(opts, parser)
        self.assertEqual(cm.exception.code, 1)
        self.assertIn("Package family not found.", err.getvalue())

    def test_remove_ignored_since_paths(self):
        from rez.cli.rm import command, setup_parser

        parser = _make_parser(setup_parser)

        # Dry run with PATH and count > 0
        opts = parser.parse_args(["-i", "7", "--dry-run", "/repo"])
        out = io.StringIO()
        with patch("rez.package_remove.remove_packages_ignored_since", return_value=3) as mock_fn, \
                contextlib.redirect_stdout(out):
            command(opts, parser)
        self.assertIn("3 packages would be removed.", out.getvalue())
        mock_fn.assert_called_once_with(days=7, paths=["/repo"], dry_run=True, verbose=0)

        # Real run without PATH and count > 0
        opts = parser.parse_args(["-i", "7"])
        out = io.StringIO()
        with patch("rez.package_remove.remove_packages_ignored_since", return_value=2) as mock_fn, \
                contextlib.redirect_stdout(out):
            command(opts, parser)
        self.assertIn("2 packages were removed.", out.getvalue())
        mock_fn.assert_called_once_with(days=7, paths=None, dry_run=False, verbose=0)

        # Zero removed
        out = io.StringIO()
        with patch("rez.package_remove.remove_packages_ignored_since", return_value=0), \
                contextlib.redirect_stdout(out):
            command(opts, parser)
        self.assertIn("No packages were removed.", out.getvalue())


if __name__ == "__main__":
    unittest.main()
