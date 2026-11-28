# SPDX-License-Identifier: Apache-2.0
# Copyright Contributors to the Rez Project


"""Unit tests for rez.cli.diff."""
from __future__ import annotations

import argparse
from unittest.mock import MagicMock, patch

from rez.cli import diff as cli_diff
from rez.cli._complete_util import PackageCompleter
from rez.tests.util import TestBase


def _make_parser(module, completions: bool = False) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="rez-test")
    parser.add_argument("-v", "--verbose", action="count", default=0)
    module.setup_parser(parser, completions=completions)
    return parser


def _actions_by_dest(parser: argparse.ArgumentParser) -> dict[str, argparse.Action]:
    return {action.dest: action for action in parser._actions}


class TestCliDiff(TestBase):
    def test_setup_parser_completions(self) -> None:
        parser_on = _make_parser(cli_diff, completions=True)
        actions_on = _actions_by_dest(parser_on)
        self.assertIs(getattr(actions_on["PKG1"], "completer", None), PackageCompleter)
        self.assertIs(getattr(actions_on["PKG2"], "completer", None), PackageCompleter)

        parser_off = _make_parser(cli_diff, completions=False)
        actions_off = _actions_by_dest(parser_off)
        self.assertIsNone(getattr(actions_off["PKG1"], "completer", None))
        self.assertIsNone(getattr(actions_off["PKG2"], "completer", None))

        opts = parser_on.parse_args(["foo-1.0", "foo-2.0"])
        self.assertEqual(opts.PKG1, "foo-1.0")
        self.assertEqual(opts.PKG2, "foo-2.0")

    def test_diff_one_and_two_packages(self) -> None:
        parser = _make_parser(cli_diff)
        pkg1 = MagicMock()
        pkg2 = MagicMock()

        opts_one = parser.parse_args(["foo-1.0"])
        with patch("rez.packages.get_package_from_string", return_value=pkg1):
            with patch("rez.utils.diff_packages.diff_packages") as mock_diff:
                cli_diff.command(opts_one, parser)
        mock_diff.assert_called_once_with(pkg1, None)

        opts_two = parser.parse_args(["foo-1.0", "foo-2.0"])
        with patch("rez.packages.get_package_from_string", side_effect=[pkg1, pkg2]):
            with patch("rez.utils.diff_packages.diff_packages") as mock_diff2:
                cli_diff.command(opts_two, parser)
        mock_diff2.assert_called_once_with(pkg1, pkg2)
