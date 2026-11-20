# SPDX-License-Identifier: Apache-2.0
# Copyright Contributors to the Rez Project


"""Unit tests for rez.cli.help."""
from __future__ import annotations

import argparse
import contextlib
import io
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from rez.cli import help as cli_help
from rez.cli._complete_util import PackageCompleter
from rez.tests.util import TestBase


def _make_parser(module, completions: bool = False) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="rez-test")
    parser.add_argument("-v", "--verbose", action="count", default=0)
    module.setup_parser(parser, completions=completions)
    return parser


def _actions_by_dest(parser: argparse.ArgumentParser) -> dict[str, argparse.Action]:
    return {action.dest: action for action in parser._actions}


class TestCliHelp(TestBase):
    def test_setup_parser_completions(self) -> None:
        parser_on = _make_parser(cli_help, completions=True)
        actions_on = _actions_by_dest(parser_on)
        self.assertIs(getattr(actions_on["PKG"], "completer", None), PackageCompleter)

        parser_off = _make_parser(cli_help, completions=False)
        actions_off = _actions_by_dest(parser_off)
        self.assertIsNone(getattr(actions_off["PKG"], "completer", None))

        opts = parser_on.parse_args(["foo", "2"])
        self.assertEqual(opts.PKG, "foo")
        self.assertEqual(opts.SECTION, 2)

    def test_manual_or_no_pkg(self) -> None:
        parser = _make_parser(cli_help)
        for args in (["-m"], []):
            opts = parser.parse_args(args)
            with patch("rez.package_help.PackageHelp.open_rez_manual") as mock_open:
                with self.assertRaises(SystemExit) as cm:
                    cli_help.command(opts, parser)
            self.assertEqual(cm.exception.code, 0)
            mock_open.assert_called_once()

    def test_conflict_and_not_found(self) -> None:
        parser = _make_parser(cli_help)
        opts_conflict = parser.parse_args(["!foo"])
        with self.assertRaises(ValueError):
            cli_help.command(opts_conflict, parser)

        opts_missing = parser.parse_args(["foo"])
        fake_help = MagicMock(success=False)
        with patch("rez.package_help.PackageHelp", return_value=fake_help):
            with contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as cm:
                    cli_help.command(opts_missing, parser)
        self.assertEqual(cm.exception.code, 1)

    def test_entries_open_and_index_error(self) -> None:
        parser = _make_parser(cli_help)
        pkg = SimpleNamespace(uri="/repo/foo/1.0", description="  A test package  ")
        fake_help = MagicMock(success=True, package=pkg)

        opts_entries = parser.parse_args(["-e", "foo"])
        buf = io.StringIO()
        with patch("rez.package_help.PackageHelp", return_value=fake_help):
            with contextlib.redirect_stdout(buf):
                cli_help.command(opts_entries, parser)
        self.assertIn("Description:\nA test package", buf.getvalue())
        fake_help.print_info.assert_called_once()

        pkg_nodesc = SimpleNamespace(uri="/repo/foo/1.0", description="")
        fake_help2 = MagicMock(success=True, package=pkg_nodesc)
        opts_open = parser.parse_args(["foo", "2"])
        with patch("rez.package_help.PackageHelp", return_value=fake_help2):
            with contextlib.redirect_stdout(io.StringIO()):
                cli_help.command(opts_open, parser)
        fake_help2.open.assert_called_once_with(1)

        fake_help2.open.side_effect = IndexError("out of range")
        with patch("rez.package_help.PackageHelp", return_value=fake_help2):
            with contextlib.redirect_stdout(io.StringIO()):
                with contextlib.redirect_stderr(io.StringIO()):
                    with self.assertRaises(SystemExit) as cm:
                        cli_help.command(opts_open, parser)
        self.assertEqual(cm.exception.code, 2)
