# SPDX-License-Identifier: Apache-2.0
# Copyright Contributors to the Rez Project


"""Unit tests for rez.cli.bind."""
from __future__ import annotations

import argparse
import contextlib
import io
from unittest.mock import patch

from rez.cli import bind as cli_bind
from rez.tests.util import TestBase


def _make_parser(module, completions: bool = False) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="rez-test")
    parser.add_argument("-v", "--verbose", action="count", default=0)
    module.setup_parser(parser, completions=completions)
    return parser


class TestCliBind(TestBase):
    def test_list(self) -> None:
        parser = _make_parser(cli_bind)
        opts = parser.parse_args(["--list"])
        buf = io.StringIO()
        with patch("rez.package_bind.get_bind_modules", return_value={"foo": "/a/foo.py", "bar": "/b/bar.py"}):
            with contextlib.redirect_stdout(buf):
                cli_bind.command(opts, parser)
        out = buf.getvalue()
        self.assertIn("PACKAGE", out)
        self.assertIn("bar", out)
        self.assertIn("foo", out)
        self.assertLess(out.index("bar"), out.index("foo"))

    def test_quickstart_with_and_without_variants(self) -> None:
        parser = _make_parser(cli_bind)
        opts = parser.parse_args(["--quickstart", "--release"])
        self.update_settings({"release_packages_path": "/tmp/rel_pkgs"})

        buf = io.StringIO()
        with patch("rez.package_bind.bind_package", return_value=["v1"]) as mock_bind:
            with patch("rez.package_bind._print_package_list") as mock_print:
                with contextlib.redirect_stdout(buf):
                    cli_bind.command(opts, parser)
        self.assertEqual(mock_bind.call_count, 8)
        self.assertEqual(mock_bind.call_args.kwargs["path"], "/tmp/rel_pkgs")
        self.assertTrue(mock_bind.call_args.kwargs["no_deps"])
        mock_print.assert_called_once()
        self.assertIn("Successfully converted", buf.getvalue())

        buf2 = io.StringIO()
        with patch("rez.package_bind.bind_package", return_value=[]):
            with patch("rez.package_bind._print_package_list") as mock_print2:
                with contextlib.redirect_stdout(buf2):
                    cli_bind.command(opts, parser)
        mock_print2.assert_not_called()
        self.assertNotIn("Successfully converted", buf2.getvalue())
        self.assertIn("To bind other software", buf2.getvalue())

    def test_missing_pkg_errors(self) -> None:
        parser = _make_parser(cli_bind)
        opts = parser.parse_args([])
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as cm:
                cli_bind.command(opts, parser)
        self.assertEqual(cm.exception.code, 2)

    def test_search_and_bind_package(self) -> None:
        parser = _make_parser(cli_bind)
        opts_search = parser.parse_args(["--search", "python"])
        with patch("rez.package_bind.find_bind_module") as mock_find:
            cli_bind.command(opts_search, parser)
        mock_find.assert_called_once_with("python", verbose=True)

        opts_bind = parser.parse_args(["-i", "/custom/path", "--no-deps", "python-3.10+", "--extra"])
        with patch("rez.package_bind.bind_package") as mock_bind:
            cli_bind.command(opts_bind, parser)
        mock_bind.assert_called_once()
        kwargs = mock_bind.call_args.kwargs
        self.assertEqual(mock_bind.call_args.args[0], "python")
        self.assertEqual(kwargs["path"], "/custom/path")
        self.assertIsNotNone(kwargs["version_range"])
        self.assertTrue(kwargs["no_deps"])
        self.assertEqual(kwargs["bind_args"], ["--extra"])

        opts_local = parser.parse_args(["python"])
        self.update_settings({"local_packages_path": "/local/pkgs"})
        with patch("rez.package_bind.bind_package") as mock_bind2:
            cli_bind.command(opts_local, parser)
        self.assertEqual(mock_bind2.call_args.kwargs["path"], "/local/pkgs")
        self.assertIsNone(mock_bind2.call_args.kwargs["version_range"])
