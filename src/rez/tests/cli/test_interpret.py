# SPDX-License-Identifier: Apache-2.0
# Copyright Contributors to the Rez Project


"""Unit tests for rez.cli.interpret."""
from __future__ import annotations

import argparse
import contextlib
import io
import os
import unittest
from unittest.mock import patch

from rez.cli import interpret as cli_interpret
from rez.cli._complete_util import FilesCompleter
from rez.tests.util import TempdirMixin, TestBase
from rez.vendor.argcomplete.completers import EnvironCompleter


def _make_parser(module, completions: bool = False) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="rez-test")
    parser.add_argument("-v", "--verbose", action="count", default=0)
    module.setup_parser(parser, completions=completions)
    return parser


def _actions_by_dest(parser: argparse.ArgumentParser) -> dict[str, argparse.Action]:
    return {action.dest: action for action in parser._actions}


class TestCliInterpret(TestBase, TempdirMixin):
    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        TempdirMixin.setUpClass()

    @classmethod
    def tearDownClass(cls) -> None:
        TempdirMixin.tearDownClass()
        super().tearDownClass()

    def test_setup_parser_completions(self) -> None:
        parser_on = _make_parser(cli_interpret, completions=True)
        actions_on = _actions_by_dest(parser_on)
        self.assertIs(getattr(actions_on["parent_vars"], "completer", None), EnvironCompleter)
        self.assertIsInstance(getattr(actions_on["FILE"], "completer", None), FilesCompleter)

        parser_off = _make_parser(cli_interpret, completions=False)
        actions_off = _actions_by_dest(parser_off)
        self.assertIsNone(getattr(actions_off["parent_vars"], "completer", None))
        self.assertIsNone(getattr(actions_off["FILE"], "completer", None))

        opts = parser_on.parse_args(["-c", "env.FOO = 'bar'"])
        self.assertTrue(opts.command)

    def test_command_dict_and_table_and_no_env(self) -> None:
        parser = _make_parser(cli_interpret)
        with patch.dict(os.environ, {"REZ_TEST_HOST_SENTINEL": "1"}):
            opts_dict = parser.parse_args([
                "-c", "-f", "dict", "--no-env",
                "env.FOO = '1'\nenv.BAR = '2'\nenv.REZ_TEST_HOST_SENTINEL.append('2')",
                "--pv", "REZ_TEST_HOST_SENTINEL",
            ])
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                cli_interpret.command(opts_dict, parser)
            self.assertIn("'BAR': '2'", buf.getvalue())
            self.assertIn("'FOO': '1'", buf.getvalue())
            self.assertIn(f"'REZ_TEST_HOST_SENTINEL': '{os.pathsep}2'", buf.getvalue())

        with patch.dict(os.environ, {"REZ_TEST_HOST_SENTINEL": "1"}):
            opts_env = parser.parse_args([
                "-c", "-f", "dict",
                "env.FOO = '1'\nenv.REZ_TEST_HOST_SENTINEL.append('2')",
                "--pv", "REZ_TEST_HOST_SENTINEL",
            ])
            buf_env = io.StringIO()
            with contextlib.redirect_stdout(buf_env):
                cli_interpret.command(opts_env, parser)
            self.assertIn(f"'REZ_TEST_HOST_SENTINEL': '1{os.pathsep}2'", buf_env.getvalue())

        opts_table = parser.parse_args(["-c", "-f", "table", "--no-env", "env.FOO = '1'\nenv.BAR = '2'"])
        buf_table = io.StringIO()
        with contextlib.redirect_stdout(buf_table):
            cli_interpret.command(opts_table, parser)
        self.assertIn("BAR", buf_table.getvalue())
        self.assertIn("FOO", buf_table.getvalue())

    def test_command_file_and_shell_formats(self) -> None:
        from rez.shells import create_shell
        from rez.utils.platform_ import platform_

        shell_name = "cmd" if platform_.name == "windows" else "sh"
        rex_file = os.path.join(self.root, "script.rex")
        with open(rex_file, "w") as f:
            f.write("env.MY_VAR = 'hello'\n")

        target_shell = create_shell(shell_name)
        parser = _make_parser(cli_interpret)
        opts_default = parser.parse_args([rex_file, "--pv", "MY_VAR"])
        buf = io.StringIO()
        with patch("rez.shells.create_shell", return_value=target_shell) as mock_shell:
            with contextlib.redirect_stdout(buf):
                cli_interpret.command(opts_default, parser)
        mock_shell.assert_called_once_with()
        self.assertIn("MY_VAR", buf.getvalue())

        opts_explicit = parser.parse_args(["-c", "-f", shell_name, "env.X = '1'"])
        buf2 = io.StringIO()
        with patch("rez.shells.create_shell", wraps=create_shell) as mock_shell2:
            with contextlib.redirect_stdout(buf2):
                cli_interpret.command(opts_explicit, parser)
        mock_shell2.assert_called_once_with(shell_name)
        self.assertIn("X", buf2.getvalue())

    @unittest.expectedFailure
    def test_parent_vars_all_cli_arg(self) -> None:
        # Bug in src/rez/cli/interpret.py:69: --pv has nargs='+', so "--pv all"
        # parses as ["all"] rather than "all", making `opts.parent_vars == "all"`
        # unreachable via the CLI parser and passing ["all"] instead of True.
        parser = _make_parser(cli_interpret)
        opts = parser.parse_args(["-c", "-f", "sh", "env.X.append('1')", "--pv", "all"])
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            cli_interpret.command(opts, parser)
        self.assertIn("${X}:1", buf.getvalue())
