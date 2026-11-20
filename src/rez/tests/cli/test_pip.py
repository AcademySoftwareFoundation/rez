# SPDX-License-Identifier: Apache-2.0
# Copyright Contributors to the Rez Project


"""Unit tests for rez.cli.pip."""
from __future__ import annotations

import argparse
import contextlib
import io
import logging
from unittest.mock import patch

from rez.cli import pip as cli_pip
from rez.config import config
from rez.tests.util import TestBase


def _make_parser(module, completions: bool = False) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="rez-test")
    parser.add_argument("-v", "--verbose", action="count", default=0)
    module.setup_parser(parser, completions=completions)
    return parser


class TestCliPip(TestBase):
    def test_missing_install_flag_errors(self) -> None:
        parser = _make_parser(cli_pip)
        opts = parser.parse_args(["requests"])
        rez_logger = logging.getLogger("rez")
        orig_level = rez_logger.level
        try:
            with contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as cm:
                    cli_pip.command(opts, parser)
            self.assertEqual(cm.exception.code, 2)
            self.assertEqual(rez_logger.level, logging.INFO)
        finally:
            rez_logger.setLevel(orig_level)

    def test_install_invokes_pip_install_package(self) -> None:
        parser = _make_parser(cli_pip)
        opts = parser.parse_args([
            "-v", "-i", "-r", "--python-version", "3.11", "-p", "/custom", "requests", "-e", "--no-deps",
        ])
        rez_logger = logging.getLogger("rez")
        orig_level = rez_logger.level
        try:
            with patch("rez.pip.pip_install_package") as mock_pip:
                cli_pip.command(opts, parser)
            mock_pip.assert_called_once_with(
                "requests",
                python_version="3.11",
                release=True,
                prefix="/custom",
                extra_args=["--no-deps"],
            )
            self.assertTrue(config.debug_package_release)
        finally:
            rez_logger.setLevel(orig_level)
