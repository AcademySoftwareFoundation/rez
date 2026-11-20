# SPDX-License-Identifier: Apache-2.0
# Copyright Contributors to the Rez Project


"""Unit tests for rez.cli.depends."""
from __future__ import annotations

import argparse
import contextlib
import io
import os
from unittest.mock import patch

from rez.cli import depends as cli_depends
from rez.cli._complete_util import PackageFamilyCompleter
from rez.config import config
from rez.tests.util import TestBase


def _make_parser(module, completions: bool = False) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="rez-test")
    parser.add_argument("-v", "--verbose", action="count", default=0)
    module.setup_parser(parser, completions=completions)
    return parser


def _actions_by_dest(parser: argparse.ArgumentParser) -> dict[str, argparse.Action]:
    return {action.dest: action for action in parser._actions}


class TestCliDepends(TestBase):
    def test_setup_parser_completions(self) -> None:
        parser_on = _make_parser(cli_depends, completions=True)
        actions_on = _actions_by_dest(parser_on)
        self.assertIs(getattr(actions_on["PKG"], "completer", None), PackageFamilyCompleter)

        parser_off = _make_parser(cli_depends, completions=False)
        actions_off = _actions_by_dest(parser_off)
        self.assertIsNone(getattr(actions_off["PKG"], "completer", None))

        opts = parser_on.parse_args(["foo"])
        self.assertEqual(opts.PKG, "foo")

    def test_text_output_normal_and_quiet(self) -> None:
        parser = _make_parser(cli_depends)
        opts = parser.parse_args(["--paths", "~/pkgs" + os.pathsep, "foo"])
        buf = io.StringIO()
        with patch(
            "rez.package_search.get_reverse_dependency_tree",
            return_value=([["foo"], ["bar"]], "g"),
        ) as mock_dep:
            with contextlib.redirect_stdout(buf):
                res = cli_depends.command(opts, parser)
        self.assertIsNone(res)
        self.assertTrue(config.show_progress)
        self.assertEqual(mock_dep.call_args.kwargs["paths"], [os.path.expanduser("~/pkgs")])
        self.assertFalse(mock_dep.call_args.kwargs["build_requires"])
        self.assertEqual(buf.getvalue().splitlines(), ["#0: foo", "#1: bar"])

        opts_q = parser.parse_args(["-q", "foo"])
        buf_q = io.StringIO()
        with patch("rez.package_search.get_reverse_dependency_tree", return_value=([["foo"], ["bar"]], "g")):
            with contextlib.redirect_stdout(buf_q):
                cli_depends.command(opts_q, parser)
        self.assertFalse(config.show_progress)
        self.assertEqual(buf_q.getvalue().splitlines(), ["foo", "bar"])

        opts_b = parser.parse_args(["-b", "foo"])
        with patch("rez.package_search.get_reverse_dependency_tree", return_value=([["foo"]], "g")) as mock_dep_b:
            with contextlib.redirect_stdout(io.StringIO()):
                cli_depends.command(opts_b, parser)
        self.assertTrue(mock_dep_b.call_args.kwargs["build_requires"])

    def test_graph_modes(self) -> None:
        parser = _make_parser(cli_depends)
        with patch("rez.package_search.get_reverse_dependency_tree", return_value=([], "g")):
            with patch("rez.vendor.pygraph.readwrite.dot.write", return_value="digraph {}"):
                opts_pg = parser.parse_args(["--pg", "foo"])
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    self.assertEqual(cli_depends.command(opts_pg, parser), 0)
                self.assertIn("digraph {}", buf.getvalue())

                opts_wg = parser.parse_args(["--wg", "/tmp/out.dot", "foo"])
                with patch("rez.utils.graph_utils.save_graph") as mock_save:
                    self.assertEqual(cli_depends.command(opts_wg, parser), 0)
                mock_save.assert_called_once_with("digraph {}", dest_file="/tmp/out.dot")

                opts_g = parser.parse_args(["-g", "foo"])
                with patch("rez.utils.graph_utils.view_graph") as mock_view:
                    self.assertEqual(cli_depends.command(opts_g, parser), 0)
                mock_view.assert_called_once_with("digraph {}")
