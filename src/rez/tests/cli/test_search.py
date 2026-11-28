# SPDX-License-Identifier: Apache-2.0
# Copyright Contributors to the Rez Project


"""Unit tests for rez.cli.search."""
from __future__ import annotations

import argparse
import contextlib
import io
import os
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from rez.cli import search as cli_search
from rez.cli._complete_util import PackageCompleter
from rez.tests.util import TestBase


def _make_parser(module, completions: bool = False) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="rez-test")
    parser.add_argument("-v", "--verbose", action="count", default=0)
    module.setup_parser(parser, completions=completions)
    return parser


def _actions_by_dest(parser: argparse.ArgumentParser) -> dict[str, argparse.Action]:
    return {action.dest: action for action in parser._actions}


class TestCliSearch(TestBase):
    def test_setup_parser_completions(self) -> None:
        parser_on = _make_parser(cli_search, completions=True)
        actions_on = _actions_by_dest(parser_on)
        self.assertIs(getattr(actions_on["PKG"], "completer", None), PackageCompleter)

        parser_off = _make_parser(cli_search, completions=False)
        actions_off = _actions_by_dest(parser_off)
        self.assertIsNone(getattr(actions_off["PKG"], "completer", None))

        opts = parser_on.parse_args(["foo*"])
        self.assertEqual(opts.PKG, "foo*")

    def test_invalid_time_range(self) -> None:
        parser = _make_parser(cli_search)
        opts = parser.parse_args(["--after", "200", "--before", "100"])
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as cm:
                cli_search.command(opts, parser)
        self.assertEqual(cm.exception.code, 2)

    def test_search_results_and_empty_branches(self) -> None:
        parser = _make_parser(cli_search)
        opts = parser.parse_args(["--nw", "--no-local", "--paths", "/p1" + os.pathsep, "-t", "package", "foo"])

        searcher_inst = MagicMock()
        searcher_inst.search.return_value = ("package", [SimpleNamespace(validation_error=None)])
        formatter_inst = MagicMock()
        with patch("rez.package_search.ResourceSearcher", return_value=searcher_inst) as mock_cls:
            with patch("rez.package_search.ResourceSearchResultFormatter", return_value=formatter_inst):
                cli_search.command(opts, parser)
        self.assertEqual(mock_cls.call_args.kwargs["package_paths"], ["/p1"])
        self.assertEqual(mock_cls.call_args.kwargs["resource_type"], "package")
        self.assertTrue(mock_cls.call_args.kwargs["no_local"])
        formatter_inst.print_search_results.assert_called_once()

        # Empty results without --errors
        searcher_inst.search.return_value = ("package", [])
        opts_plain = parser.parse_args(["foo"])
        with patch("rez.package_search.ResourceSearcher", return_value=searcher_inst):
            with contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as cm:
                    cli_search.command(opts_plain, parser)
        self.assertEqual(cm.exception.code, 1)

        # --errors with no erroneous results
        searcher_inst.search.return_value = ("package", [SimpleNamespace(validation_error=None)])
        opts_err = parser.parse_args(["-e", "foo"])
        with patch("rez.package_search.ResourceSearcher", return_value=searcher_inst):
            with contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as cm2:
                    cli_search.command(opts_err, parser)
        self.assertEqual(cm2.exception.code, 1)

        # --errors with erroneous result
        err_res = SimpleNamespace(validation_error="bad")
        searcher_inst.search.return_value = ("package", [err_res])
        with patch("rez.package_search.ResourceSearcher", return_value=searcher_inst):
            with patch("rez.package_search.ResourceSearchResultFormatter", return_value=formatter_inst):
                cli_search.command(opts_err, parser)
        formatter_inst.print_search_results.assert_called_with([err_res])
