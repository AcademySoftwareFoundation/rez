# SPDX-License-Identifier: Apache-2.0
# Copyright Contributors to the Rez Project


"""Unit tests for rez.cli.view."""
from __future__ import annotations

import argparse
import contextlib
import io
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from rez.cli import view as cli_view
from rez.cli._complete_util import PackageCompleter
from rez.serialise import FileFormat
from rez.tests.util import TestBase


def _make_parser(module, completions: bool = False) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="rez-test")
    parser.add_argument("-v", "--verbose", action="count", default=0)
    module.setup_parser(parser, completions=completions)
    return parser


def _actions_by_dest(parser: argparse.ArgumentParser) -> dict[str, argparse.Action]:
    return {action.dest: action for action in parser._actions}


class TestCliView(TestBase):
    def test_setup_parser_completions(self) -> None:
        parser_on = _make_parser(cli_view, completions=True)
        actions_on = _actions_by_dest(parser_on)
        self.assertIs(getattr(actions_on["PKG"], "completer", None), PackageCompleter)

        parser_off = _make_parser(cli_view, completions=False)
        actions_off = _actions_by_dest(parser_off)
        self.assertIsNone(getattr(actions_off["PKG"], "completer", None))

        opts = parser_on.parse_args(["foo"])
        self.assertEqual(opts.PKG, "foo")

    def test_current_context_errors_and_success(self) -> None:
        parser = _make_parser(cli_view)
        opts = parser.parse_args(["-c", "foo"])

        with patch("rez.status.status", SimpleNamespace(context=None)):
            with contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as cm:
                    cli_view.command(opts, parser)
        self.assertEqual(cm.exception.code, 1)

        ctx_missing = MagicMock()
        ctx_missing.get_resolved_package.return_value = None
        with patch("rez.status.status", SimpleNamespace(context=ctx_missing)):
            with contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as cm2:
                    cli_view.command(opts, parser)
        self.assertEqual(cm2.exception.code, 1)

        pkg = MagicMock()
        pkg.uri = "/repo/foo/1.0/package.py"
        variant = SimpleNamespace(parent=pkg)
        ctx_ok = MagicMock()
        ctx_ok.get_resolved_package.return_value = variant
        opts_py = parser.parse_args(["-c", "-f", "py", "-a", "-b", "foo"])
        buf = io.StringIO()
        with patch("rez.status.status", SimpleNamespace(context=ctx_ok)):
            with contextlib.redirect_stdout(buf):
                cli_view.command(opts_py, parser)
        self.assertNotIn("URI:", buf.getvalue())
        self.assertNotIn("CONTENTS:", buf.getvalue())
        pkg.print_info.assert_called_once_with(format_=FileFormat.py, include_release=True)

    def test_iter_packages_not_found_and_found(self) -> None:
        parser = _make_parser(cli_view)
        opts = parser.parse_args(["foo"])

        with patch("rez.packages.iter_packages", return_value=[]):
            with contextlib.redirect_stdout(io.StringIO()):
                with self.assertRaises(SystemExit) as cm:
                    cli_view.command(opts, parser)
        self.assertEqual(cm.exception.code, 1)

        pkg1 = MagicMock(version="1.0", uri="/repo/foo/1.0/package.py")
        pkg2 = MagicMock(version="2.0", uri="/repo/foo/2.0/package.py")
        buf = io.StringIO()
        with patch("rez.packages.iter_packages", return_value=[pkg2, pkg1]):
            with contextlib.redirect_stdout(buf):
                cli_view.command(opts, parser)
        self.assertIn("URI:\n/repo/foo/2.0/package.py", buf.getvalue())
        self.assertIn("CONTENTS:", buf.getvalue())
        pkg2.print_info.assert_called_once_with(format_=FileFormat.yaml, include_release=False)
