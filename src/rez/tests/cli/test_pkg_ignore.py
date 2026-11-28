# SPDX-License-Identifier: Apache-2.0
# Copyright Contributors to the Rez Project


"""Unit tests for rez.cli.pkg-ignore."""
from __future__ import annotations

import argparse
import contextlib
import importlib
import io
import unittest
from unittest.mock import MagicMock, patch

from rez.tests.util import TestBase


def _make_parser(setup_fn, completions=False):
    parser = argparse.ArgumentParser(prog="rez-test")
    parser.add_argument("-v", "--verbose", action="count", default=0)
    setup_fn(parser, completions=completions)
    return parser


class TestCliPkgIgnore(TestBase):
    """Tests for rez.cli.pkg-ignore."""

    def test_setup_parser_with_completions(self):
        pkg_ignore = importlib.import_module("rez.cli.pkg-ignore")
        parser = _make_parser(pkg_ignore.setup_parser, completions=True)
        opts = parser.parse_args(["-u", "-a", "foo-1.0", "/repo"])
        self.assertTrue(opts.unignore)
        self.assertTrue(opts.allow_missing)
        self.assertEqual(opts.PKG, "foo-1.0")
        self.assertEqual(opts.PATH, "/repo")

    def test_command_no_path_allow_missing(self):
        pkg_ignore = importlib.import_module("rez.cli.pkg-ignore")
        self.update_settings({"packages_path": ["/repo1", "/repo2"]})

        parser = _make_parser(pkg_ignore.setup_parser)
        opts = parser.parse_args(["-a", "foo-1.0"])

        out = io.StringIO()
        with patch("rez.package_repository.package_repository_manager.get_repository",
                   side_effect=lambda p: "repo:" + p), \
                contextlib.redirect_stdout(out):
            with self.assertRaises(SystemExit) as cm:
                pkg_ignore.command(opts, parser)
        self.assertEqual(cm.exception.code, 0)
        self.assertIn("repo:/repo1", out.getvalue())
        self.assertIn("repo:/repo2", out.getvalue())

    def test_command_no_path_finds_and_missing(self):
        pkg_ignore = importlib.import_module("rez.cli.pkg-ignore")
        self.update_settings({"packages_path": ["/repo1"]})

        parser = _make_parser(pkg_ignore.setup_parser)
        opts = parser.parse_args(["foo-1.0"])

        # Found in repo1
        repo_hit = MagicMock()
        repo_hit.__str__ = lambda self: "repo1"
        repo_hit.get_package.return_value = MagicMock()
        out = io.StringIO()
        with patch("rez.package_repository.package_repository_manager.get_repository", return_value=repo_hit), \
                contextlib.redirect_stdout(out):
            with self.assertRaises(SystemExit) as cm:
                pkg_ignore.command(opts, parser)
        self.assertEqual(cm.exception.code, 0)
        self.assertIn("repo1", out.getvalue())

        # Not found in any repo
        repo_miss = MagicMock()
        repo_miss.get_package.return_value = None
        err = io.StringIO()
        with patch("rez.package_repository.package_repository_manager.get_repository", return_value=repo_miss), \
                contextlib.redirect_stderr(err):
            with self.assertRaises(SystemExit) as cm:
                pkg_ignore.command(opts, parser)
        self.assertEqual(cm.exception.code, 1)
        self.assertIn("Package not found.", err.getvalue())

    def test_command_ignore_and_unignore_outcomes(self):
        pkg_ignore = importlib.import_module("rez.cli.pkg-ignore")
        parser = _make_parser(pkg_ignore.setup_parser)

        cases = [
            (["foo-1.0", "/repo"], "ignore_package", 1, "now ignored", None),
            (["-a", "foo-1.0", "/repo"], "ignore_package", 1, "now ignored", None),
            (["foo-1.0", "/repo"], "ignore_package", 0, "already ignored", None),
            (["foo-1.0", "/repo"], "ignore_package", -1, "Package not found", 1),
            (["-u", "foo-1.0", "/repo"], "unignore_package", 1, "now visible", None),
            (["-u", "foo-1.0", "/repo"], "unignore_package", 0, "already visible", None),
            (["-u", "foo-1.0", "/repo"], "unignore_package", -1, "Package not found", 1),
        ]
        for args, method_name, ret_val, expected_msg, exit_code in cases:
            opts = parser.parse_args(args)
            repo = MagicMock()
            getattr(repo, method_name).return_value = ret_val
            out = io.StringIO()
            err = io.StringIO()
            with patch("rez.package_repository.package_repository_manager.get_repository", return_value=repo), \
                    contextlib.redirect_stdout(out), \
                    contextlib.redirect_stderr(err):
                if exit_code is not None:
                    with self.assertRaises(SystemExit) as cm:
                        pkg_ignore.command(opts, parser)
                    self.assertEqual(cm.exception.code, exit_code)
                    self.assertIn(expected_msg, err.getvalue())
                else:
                    pkg_ignore.command(opts, parser)
                    self.assertIn(expected_msg, out.getvalue())
            if method_name == "ignore_package":
                self.assertEqual(
                    repo.ignore_package.call_args[1]["allow_missing"],
                    "-a" in args,
                )


if __name__ == "__main__":
    unittest.main()
