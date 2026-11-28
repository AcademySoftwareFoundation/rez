# SPDX-License-Identifier: Apache-2.0
# Copyright Contributors to the Rez Project


"""Unit tests for rez.cli.plugins."""
from __future__ import annotations

import argparse
import contextlib
import io
import os
from unittest.mock import patch

from rez.cli import plugins as cli_plugins
from rez.cli._complete_util import PackageFamilyCompleter
from rez.tests.util import TestBase


def _make_parser(module, completions: bool = False) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="rez-test")
    parser.add_argument("-v", "--verbose", action="count", default=0)
    module.setup_parser(parser, completions=completions)
    return parser


def _actions_by_dest(parser: argparse.ArgumentParser) -> dict[str, argparse.Action]:
    return {action.dest: action for action in parser._actions}


class TestCliPlugins(TestBase):
    def test_setup_parser_completions(self) -> None:
        parser_on = _make_parser(cli_plugins, completions=True)
        actions_on = _actions_by_dest(parser_on)
        self.assertIs(getattr(actions_on["PKG"], "completer", None), PackageFamilyCompleter)

        parser_off = _make_parser(cli_plugins, completions=False)
        actions_off = _actions_by_dest(parser_off)
        self.assertIsNone(getattr(actions_off["PKG"], "completer", None))

        opts = parser_on.parse_args(["foo"])
        self.assertEqual(opts.PKG, "foo")

    def test_plugins_found_and_none_found(self) -> None:
        parser = _make_parser(cli_plugins)
        opts = parser.parse_args(["--paths", "~/p1" + os.pathsep, "foo"])
        buf = io.StringIO()
        with patch("rez.package_search.get_plugins", return_value=["plug_a", "plug_b"]) as mock_get:
            with contextlib.redirect_stdout(buf):
                cli_plugins.command(opts, parser)
        self.assertEqual(mock_get.call_args.kwargs["paths"], [os.path.expanduser("~/p1")])
        self.assertEqual(buf.getvalue().splitlines(), ["plug_a", "plug_b"])

        opts_none = parser.parse_args(["foo"])
        err = io.StringIO()
        with patch("rez.package_search.get_plugins", return_value=[]):
            with contextlib.redirect_stderr(err):
                cli_plugins.command(opts_none, parser)
        self.assertIn("package 'foo' has no plugins.", err.getvalue())
