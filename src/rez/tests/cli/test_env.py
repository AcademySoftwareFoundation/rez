# SPDX-License-Identifier: Apache-2.0
# Copyright Contributors to the Rez Project


"""Unit tests for rez.cli.env."""
from __future__ import annotations

import argparse
import contextlib
import io
import os
import select
import sys
import unittest
from unittest.mock import MagicMock, patch

from rez.tests.util import TestBase


def _make_parser(setup_fn, completions=False):
    parser = argparse.ArgumentParser(prog="rez-test")
    parser.add_argument("-v", "--verbose", action="count", default=0)
    setup_fn(parser, completions=completions)
    return parser


class TestCliEnv(TestBase):
    """Tests for rez.cli.env."""

    def test_command_arg_validation_errors(self):
        from rez.cli.env import command, setup_parser

        parser = _make_parser(setup_parser, completions=True)

        # -c and extra_arg_groups together
        opts = parser.parse_args(["-c", "echo hi"])
        with self.assertRaises(SystemExit) as cm:
            with contextlib.redirect_stderr(io.StringIO()):
                command(opts, parser, extra_arg_groups=[["ls"]])
        self.assertEqual(cm.exception.code, 2)

        # --input and PKG without --patch
        opts = parser.parse_args(["-i", "ctx.rxt", "foo"])
        with self.assertRaises(SystemExit) as cm:
            with contextlib.redirect_stderr(io.StringIO()):
                command(opts, parser)
        self.assertEqual(cm.exception.code, 2)

    def test_command_patch_outside_context_fails(self):
        from rez.cli.env import command, setup_parser

        parser = _make_parser(setup_parser)
        opts = parser.parse_args(["-p", "foo"])
        err = io.StringIO()
        with patch("rez.status.status") as mock_status, \
                contextlib.redirect_stderr(err):
            mock_status.context = None
            with self.assertRaises(SystemExit) as cm:
                command(opts, parser)
        self.assertEqual(cm.exception.code, 1)
        self.assertIn("cannot patch", err.getvalue())

    def test_command_output_success_and_failure(self):
        from rez.cli.env import command, setup_parser
        from rez.package_filter import PackageFilterList
        from rez.resolver import ResolverStatus

        parser = _make_parser(setup_parser)
        fake_copy = PackageFilterList()
        fake_singleton = MagicMock()
        fake_singleton.copy.return_value = fake_copy

        # Solved context written to stdout ('-') with --no-filters
        mock_ctx = MagicMock()
        mock_ctx.status = ResolverStatus.solved
        opts = parser.parse_args(["-o", "-", "--no-filters", "--exclude", "*.beta",
                                  "--include", "foo", "--pkg-cache-mode", "async", "foo"])
        with patch.object(PackageFilterList, "singleton", fake_singleton), \
                patch("rez.resolved_context.ResolvedContext", return_value=mock_ctx) as mock_rc:
            with self.assertRaises(SystemExit) as cm:
                command(opts, parser)
        self.assertEqual(cm.exception.code, 0)
        fake_singleton.copy.assert_not_called()
        self.assertIsNot(mock_rc.call_args[1]["package_filter"], fake_copy)
        self.assertTrue(mock_rc.call_args[1]["add_implicit_packages"])
        mock_ctx.write_to_buffer.assert_called_once_with(sys.stdout)

        # Failed context with --fail-graph and output file (default filters, --ni)
        mock_fail_ctx = MagicMock()
        mock_fail_ctx.status = ResolverStatus.failed
        mock_fail_ctx.graph.return_value = "digraph {}"
        opts = parser.parse_args(["-o", "/tmp/out.rxt", "--fail-graph", "--ni",
                                  "--pkg-cache-mode", "sync", "--nl", "foo"])
        with patch.object(PackageFilterList, "singleton", fake_singleton), \
                patch("rez.resolved_context.ResolvedContext", return_value=mock_fail_ctx) as mock_rc, \
                patch("rez.utils.graph_utils.view_graph") as mock_view, \
                contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as cm:
                command(opts, parser)
        self.assertEqual(cm.exception.code, 1)
        fake_singleton.copy.assert_called_once()
        self.assertIs(mock_rc.call_args[1]["package_filter"], fake_copy)
        self.assertFalse(mock_rc.call_args[1]["add_implicit_packages"])
        mock_view.assert_called_once_with("digraph {}")
        mock_fail_ctx.save.assert_called_once_with("/tmp/out.rxt")

    @unittest.expectedFailure
    def test_command_fail_graph_no_graph(self):
        # Bug at src/rez/cli/env.py:240: checks `if context.graph:` (bound
        # method, always truthy) instead of `if context.has_graph:`.
        from rez.cli.env import command, setup_parser
        from rez.resolved_context import ResolvedContext
        from rez.resolver import ResolverStatus

        parser = _make_parser(setup_parser)
        mock_fail_no_graph = MagicMock(spec=ResolvedContext)
        mock_fail_no_graph.status = ResolverStatus.failed
        mock_fail_no_graph.has_graph = False
        mock_fail_no_graph.graph.return_value = None
        opts = parser.parse_args(["--fail-graph", "foo"])
        err = io.StringIO()
        with patch("rez.resolved_context.ResolvedContext", return_value=mock_fail_no_graph), \
                patch("rez.utils.graph_utils.view_graph") as mock_view, \
                contextlib.redirect_stderr(err):
            with self.assertRaises(SystemExit) as cm:
                command(opts, parser)
        self.assertEqual(cm.exception.code, 1)
        mock_view.assert_not_called()
        self.assertIn("did not generate a graph", err.getvalue())

    def test_command_input_patch_and_execute_shell(self):
        from rez.cli.env import command, setup_parser
        from rez.resolver import ResolverStatus

        parser = _make_parser(setup_parser)
        loaded_ctx = MagicMock()
        loaded_ctx.get_patched_request.return_value = ["foo-1.0", "bar"]
        solved_ctx = MagicMock()
        solved_ctx.status = ResolverStatus.solved
        solved_ctx.execute_shell.return_value = (7, None, None)

        opts = parser.parse_args([
            "-i", "in.rxt", "-p", "-s", "-t", "1000", "--paths", "/p1" + os.pathsep, "bar",
        ])
        with patch("rez.resolved_context.ResolvedContext.load", return_value=loaded_ctx), \
                patch("rez.resolved_context.ResolvedContext", return_value=solved_ctx), \
                patch("select.select", return_value=([], [], [])):
            with self.assertRaises(SystemExit) as cm:
                command(opts, parser, extra_arg_groups=[["echo", "ok"]])
        self.assertEqual(cm.exception.code, 7)
        solved_ctx.execute_shell.assert_called_once()
        self.assertFalse(solved_ctx.execute_shell.call_args[1]["stdin"])
        self.assertEqual(solved_ctx.execute_shell.call_args[1]["command"], ["echo", "ok"])
        self.assertTrue(solved_ctx.execute_shell.call_args[1]["quiet"])

        # select.error is swallowed cleanly
        opts2 = parser.parse_args(["-i", "in.rxt", "-s"])
        loaded_ctx.status = ResolverStatus.solved
        loaded_ctx.execute_shell.return_value = (0, None, None)
        with patch("rez.resolved_context.ResolvedContext.load", return_value=loaded_ctx), \
                patch("select.select", side_effect=select.error("win")):
            with self.assertRaises(SystemExit) as cm:
                command(opts2, parser)
        self.assertEqual(cm.exception.code, 0)
        self.assertFalse(loaded_ctx.execute_shell.call_args[1]["quiet"])


if __name__ == "__main__":
    unittest.main()
