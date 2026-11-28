# SPDX-License-Identifier: Apache-2.0
# Copyright Contributors to the Rez Project


"""Unit tests for rez.cli.mv."""
from __future__ import annotations

import argparse
import contextlib
import io
from unittest.mock import MagicMock, patch

from rez.cli import mv as cli_mv
from rez.cli._complete_util import PackageCompleter
from rez.tests.util import TestBase


def _make_parser(module, completions: bool = False) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="rez-test")
    parser.add_argument("-v", "--verbose", action="count", default=0)
    module.setup_parser(parser, completions=completions)
    return parser


def _actions_by_dest(parser: argparse.ArgumentParser) -> dict[str, argparse.Action]:
    return {action.dest: action for action in parser._actions}


class TestCliMv(TestBase):
    def test_setup_parser_completions(self) -> None:
        parser_on = _make_parser(cli_mv, completions=True)
        actions_on = _actions_by_dest(parser_on)
        self.assertIs(getattr(actions_on["PKG"], "completer", None), PackageCompleter)

        parser_off = _make_parser(cli_mv, completions=False)
        actions_off = _actions_by_dest(parser_off)
        self.assertIsNone(getattr(actions_off["PKG"], "completer", None))

        opts = parser_on.parse_args(["-d", "/dest", "foo-1.0"])
        self.assertEqual(opts.PKG, "foo-1.0")

    def test_list_repos_when_path_omitted(self) -> None:
        parser = _make_parser(cli_mv)
        opts = parser.parse_args(["-d", "/dest", "foo-1.0"])
        self.update_settings({"packages_path": ["/repo1", "/repo2"]})

        repo1 = MagicMock()
        repo1.get_package.return_value = MagicMock()
        repo1.__str__.return_value = "filesystem@/repo1"
        repo2 = MagicMock()
        repo2.get_package.return_value = None

        buf = io.StringIO()
        with patch("rez.package_repository.package_repository_manager.get_repository", side_effect=[repo1, repo2]):
            with contextlib.redirect_stdout(buf):
                with self.assertRaises(SystemExit) as cm:
                    cli_mv.command(opts, parser)
        self.assertEqual(cm.exception.code, 0)
        self.assertIn("filesystem@/repo1", buf.getvalue())

        repo_none = MagicMock()
        repo_none.get_package.return_value = None
        with patch("rez.package_repository.package_repository_manager.get_repository", return_value=repo_none):
            with contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as cm2:
                    cli_mv.command(opts, parser)
        self.assertEqual(cm2.exception.code, 1)

    def test_move_package_and_not_found(self) -> None:
        parser = _make_parser(cli_mv)
        opts = parser.parse_args(["-d", "/dest", "-k", "-f", "foo-1.0", "/src"])

        with patch("rez.packages.get_package_from_repository", return_value=None):
            with contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as cm:
                    cli_mv.command(opts, parser)
        self.assertEqual(cm.exception.code, 1)

        src_pkg = MagicMock()
        with patch("rez.packages.get_package_from_repository", return_value=src_pkg):
            with patch("rez.package_move.move_package") as mock_move:
                cli_mv.command(opts, parser)
        mock_move.assert_called_once_with(
            package=src_pkg,
            dest_repository="/dest",
            keep_timestamp=True,
            force=True,
            verbose=0,
        )
