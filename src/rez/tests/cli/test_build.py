# SPDX-License-Identifier: Apache-2.0
# Copyright Contributors to the Rez Project


"""Unit tests for rez.cli.build."""
from __future__ import annotations

import argparse
import contextlib
import io
import unittest
from unittest.mock import MagicMock, patch

from rez.tests.util import TestBase


def _make_parser(setup_fn, completions=False):
    parser = argparse.ArgumentParser(prog="rez-test")
    parser.add_argument("-v", "--verbose", action="count", default=0)
    setup_fn(parser, completions=completions)
    return parser


class TestCliBuild(TestBase):
    """Tests for rez.cli.build."""

    def setUp(self):
        super().setUp()
        import rez.cli.build as build_cli
        self._orig_pkg = build_cli._package
        build_cli._package = None

    def tearDown(self):
        import rez.cli.build as build_cli
        build_cli._package = self._orig_pkg
        super().tearDown()

    def test_get_current_developer_package_caches(self):
        import rez.cli.build as build_cli

        mock_pkg = MagicMock()
        with patch("rez.packages.get_developer_package", return_value=mock_pkg) as mock_get:
            p1 = build_cli.get_current_developer_package()
            p2 = build_cli.get_current_developer_package()
        self.assertIs(p1, mock_pkg)
        self.assertIs(p2, mock_pkg)
        mock_get.assert_called_once()

    def test_setup_parser_variants(self):
        from rez.cli.build import setup_parser
        from rez.exceptions import PackageMetadataError

        # PackageMetadataError + single build system binds CLI
        cls1 = MagicMock()
        cls1.name.return_value = "cmake"
        with patch("rez.cli.build.get_current_developer_package", side_effect=PackageMetadataError("bad")), \
                patch("rez.build_system.get_valid_build_systems", return_value=[cls1]):
            parser = _make_parser(setup_parser)
        cls1.bind_cli.assert_called_once()
        opts = parser.parse_args(["-c", "-i", "-p", "/dst", "--fail-graph", "-s"])
        self.assertTrue(opts.clean)
        self.assertTrue(opts.install)
        self.assertEqual(opts.prefix, "/dst")
        self.assertTrue(opts.fail_graph)
        self.assertTrue(opts.scripts)

        # Multiple build systems -> choices list
        cls2 = MagicMock()
        cls2.name.return_value = "make"
        with patch("rez.cli.build.get_current_developer_package", return_value=MagicMock()), \
                patch("rez.build_system.get_valid_build_systems", return_value=[cls1, cls2]):
            parser2 = _make_parser(setup_parser)
        opts2 = parser2.parse_args(["-b", "make"])
        self.assertEqual(opts2.buildsys, "make")

    def test_get_build_args(self):
        from rez.cli.build import get_build_args, setup_parser

        with patch("rez.cli.build.get_current_developer_package", return_value=None), \
                patch("rez.build_system.get_valid_build_systems", return_value=[]):
            parser = _make_parser(setup_parser)

        # Option strings split into args
        opts = parser.parse_args(["--ba", "-j4 -v", "--cba", "--target foo"])
        ba, cba = get_build_args(opts, parser, None)
        self.assertEqual(ba, ["-j4", "-v"])
        self.assertEqual(cba, ["--target", "foo"])

        # Conflict with extra_arg_groups triggers parser.error
        opts = parser.parse_args(["--ba=-j4"])
        with self.assertRaises(SystemExit) as cm:
            with contextlib.redirect_stderr(io.StringIO()):
                get_build_args(opts, parser, [["-k"]])
        self.assertEqual(cm.exception.code, 2)

    def test_command_view_pre_build_and_resolve_error(self):
        from rez.cli.build import command, setup_parser
        from rez.exceptions import BuildContextResolveError

        mock_pkg = MagicMock()
        with patch("rez.cli.build.get_current_developer_package", return_value=mock_pkg), \
                patch("rez.build_system.get_valid_build_systems", return_value=[]):
            parser = _make_parser(setup_parser)

        # --view-pre exits 0
        opts = parser.parse_args(["--view-pre"])
        with patch("rez.cli.build.get_current_developer_package", return_value=mock_pkg):
            with self.assertRaises(SystemExit) as cm:
                command(opts, parser)
        self.assertEqual(cm.exception.code, 0)
        mock_pkg.print_info.assert_called_once()

        # Normal build
        mock_builder = MagicMock()
        opts = parser.parse_args(["-c", "-i", "-p", "/out"])
        with patch("rez.cli.build.get_current_developer_package", return_value=mock_pkg), \
                patch("rez.build_system.create_build_system", return_value=MagicMock()) as mock_create_bs, \
                patch("rez.build_process.create_build_process", return_value=mock_builder):
            command(opts, parser)
        self.assertFalse(mock_create_bs.call_args[1]["write_build_scripts"])
        mock_builder.build.assert_called_once_with(
            install_path="/out", clean=True, install=True, variants=None
        )

        # Build with -s/--scripts passes write_build_scripts=True
        opts_scripts = parser.parse_args(["-s"])
        with patch("rez.cli.build.get_current_developer_package", return_value=mock_pkg), \
                patch("rez.build_system.create_build_system", return_value=MagicMock()) as mock_create_bs, \
                patch("rez.build_process.create_build_process", return_value=mock_builder):
            command(opts_scripts, parser)
        self.assertTrue(mock_create_bs.call_args[1]["write_build_scripts"])

        # BuildContextResolveError with --fail-graph and graph present
        ctx_with_graph = MagicMock()
        ctx_with_graph.graph.return_value = "digraph {}"
        err_with_graph = BuildContextResolveError(ctx_with_graph)
        mock_builder.build.side_effect = err_with_graph
        opts = parser.parse_args(["--fail-graph"])
        with patch("rez.cli.build.get_current_developer_package", return_value=mock_pkg), \
                patch("rez.build_system.create_build_system", return_value=MagicMock()), \
                patch("rez.build_process.create_build_process", return_value=mock_builder), \
                patch("rez.utils.graph_utils.view_graph") as mock_view, \
                contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as cm:
                command(opts, parser)
        self.assertEqual(cm.exception.code, 1)
        mock_view.assert_called_once_with("digraph {}")

    @unittest.expectedFailure
    def test_command_resolve_error_fail_graph_no_graph(self):
        # Bug at src/rez/cli/build.py:173: checks `if e.context.graph:` (bound
        # method, always truthy) instead of `if e.context.has_graph:`.
        from rez.cli.build import command, setup_parser
        from rez.exceptions import BuildContextResolveError
        from rez.resolved_context import ResolvedContext

        mock_pkg = MagicMock()
        with patch("rez.cli.build.get_current_developer_package", return_value=mock_pkg), \
                patch("rez.build_system.get_valid_build_systems", return_value=[]):
            parser = _make_parser(setup_parser)

        ctx_no_graph = MagicMock(spec=ResolvedContext)
        ctx_no_graph.has_graph = False
        ctx_no_graph.graph.return_value = None
        mock_builder = MagicMock()
        mock_builder.build.side_effect = BuildContextResolveError(ctx_no_graph)
        opts = parser.parse_args(["--fail-graph"])
        stderr = io.StringIO()
        with patch("rez.cli.build.get_current_developer_package", return_value=mock_pkg), \
                patch("rez.build_system.create_build_system", return_value=MagicMock()), \
                patch("rez.build_process.create_build_process", return_value=mock_builder), \
                patch("rez.utils.graph_utils.view_graph") as mock_view, \
                contextlib.redirect_stderr(stderr):
            with self.assertRaises(SystemExit) as cm:
                command(opts, parser)
        self.assertEqual(cm.exception.code, 1)
        mock_view.assert_not_called()
        self.assertIn("did not generate a graph", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
