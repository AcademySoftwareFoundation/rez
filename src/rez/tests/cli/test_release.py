# SPDX-License-Identifier: Apache-2.0
# Copyright Contributors to the Rez Project


"""Unit tests for rez.cli.release."""
from __future__ import annotations

import argparse
import contextlib
import io
import os
import unittest
from unittest.mock import MagicMock, patch

from rez.tests.util import TestBase


def _make_parser(setup_fn, completions=False):
    parser = argparse.ArgumentParser(prog="rez-test")
    parser.add_argument("-v", "--verbose", action="count", default=0)
    setup_fn(parser, completions=completions)
    return parser


class TestCliRelease(TestBase):
    """Tests for rez.cli.release."""

    def setUp(self):
        super().setUp()
        import rez.cli.build as build_cli
        self._orig_pkg = build_cli._package
        build_cli._package = None

    def tearDown(self):
        import rez.cli.build as build_cli
        build_cli._package = self._orig_pkg
        super().tearDown()

    def test_setup_parser(self):
        from rez.cli.release import setup_parser

        with patch("rez.cli.build.get_current_developer_package", return_value=None), \
                patch("rez.build_system.get_valid_build_systems", return_value=[]):
            parser = _make_parser(setup_parser)
            opts = parser.parse_args([
                "-m", "rel msg", "--no-latest",
                "--ignore-existing-tag", "--skip-repo-errors", "--no-message",
            ])
        self.assertEqual(opts.message, "rel msg")
        self.assertTrue(opts.no_latest)
        self.assertTrue(opts.ignore_existing_tag)
        self.assertTrue(opts.skip_repo_errors)
        self.assertTrue(opts.no_message)

    def test_command_with_message_flag(self):
        from rez.cli.release import command, setup_parser

        mock_pkg = MagicMock()
        mock_vcs = MagicMock()
        mock_buildsys = MagicMock()
        mock_builder = MagicMock()

        with patch("rez.cli.build.get_current_developer_package", return_value=mock_pkg), \
                patch("rez.build_system.get_valid_build_systems", return_value=[]):
            parser = _make_parser(setup_parser)
            opts = parser.parse_args(["-m", "v1.0 release"])

        with patch("rez.cli.build.get_current_developer_package", return_value=mock_pkg), \
                patch("rez.release_vcs.create_release_vcs", return_value=mock_vcs), \
                patch("rez.build_system.create_build_system", return_value=mock_buildsys), \
                patch("rez.build_process.create_build_process", return_value=mock_builder) as mock_create_bp:
            command(opts, parser)

        self.assertTrue(mock_create_bp.call_args[1]["ensure_latest"])
        mock_builder.release.assert_called_once_with(
            release_message="v1.0 release",
            variants=None,
        )

        # --no-latest sets ensure_latest=False
        mock_builder.reset_mock()
        with patch("rez.cli.build.get_current_developer_package", return_value=mock_pkg), \
                patch("rez.build_system.get_valid_build_systems", return_value=[]):
            opts_nl = parser.parse_args(["-m", "v1.0 release", "--no-latest"])
        with patch("rez.cli.build.get_current_developer_package", return_value=mock_pkg), \
                patch("rez.release_vcs.create_release_vcs", return_value=mock_vcs), \
                patch("rez.build_system.create_build_system", return_value=mock_buildsys), \
                patch("rez.build_process.create_build_process", return_value=mock_builder) as mock_create_bp:
            command(opts_nl, parser)

        self.assertFalse(mock_create_bp.call_args[1]["ensure_latest"])

    def test_command_prompt_release_message_with_changelog(self):
        from rez.cli.release import command, setup_parser
        from rez.config import config
        from hashlib import sha1

        self.update_settings({"prompt_release_message": True, "editor": "true"})
        h = sha1(os.getcwd().encode("utf8")).hexdigest()
        filepath = os.path.join(config.tmpdir, "rez-release-message-%s.txt" % h)
        if os.path.exists(filepath):
            os.remove(filepath)
        mock_pkg = MagicMock()
        mock_builder = MagicMock()
        mock_builder.get_changelog.return_value = "commit 1: fix bug"

        with patch("rez.cli.build.get_current_developer_package", return_value=mock_pkg), \
                patch("rez.build_system.get_valid_build_systems", return_value=[]):
            parser = _make_parser(setup_parser)
            opts = parser.parse_args([])

        def fake_editor(cmd):
            filepath = cmd[1]
            with open(filepath, "r+") as f:
                content = f.read()
                f.seek(0)
                f.write("My release notes\n" + content)
                f.truncate()
            return 0

        with patch("rez.cli.build.get_current_developer_package", return_value=mock_pkg), \
                patch("rez.release_vcs.create_release_vcs", return_value=MagicMock()), \
                patch("rez.build_system.create_build_system", return_value=MagicMock()), \
                patch("rez.build_process.create_build_process", return_value=mock_builder), \
                patch("rez.cli.release.call", side_effect=fake_editor):
            command(opts, parser)

        mock_builder.release.assert_called_once_with(
            release_message="My release notes",
            variants=None,
        )

    def test_command_prompt_empty_message_abort_and_continue(self):
        from rez.cli.release import command, setup_parser

        self.update_settings({"prompt_release_message": True, "editor": "true"})
        mock_pkg = MagicMock()
        mock_builder = MagicMock()
        mock_builder.get_changelog.side_effect = RuntimeError("no changelog")

        with patch("rez.cli.build.get_current_developer_package", return_value=mock_pkg), \
                patch("rez.build_system.get_valid_build_systems", return_value=[]):
            parser = _make_parser(setup_parser)
            opts = parser.parse_args([])

        def fake_editor_empty(cmd):
            with open(cmd[1], "w") as f:
                f.write("<Enter your release notes here>\n")
            return 0

        # Abort path: invalid input 'x', then 'a'
        buf = io.StringIO()
        with patch("rez.cli.build.get_current_developer_package", return_value=mock_pkg), \
                patch("rez.release_vcs.create_release_vcs", return_value=MagicMock()), \
                patch("rez.build_system.create_build_system", return_value=MagicMock()), \
                patch("rez.build_process.create_build_process", return_value=mock_builder), \
                patch("rez.cli.release.call", side_effect=fake_editor_empty), \
                patch("builtins.input", side_effect=["x", "a"]), \
                contextlib.redirect_stdout(buf):
            with self.assertRaises(SystemExit) as cm:
                command(opts, parser)
        self.assertEqual(cm.exception.code, 1)
        self.assertIn("Release aborted.", buf.getvalue())

        # Continue path: 'c', and os.remove raises (swallowed)
        with patch("rez.cli.build.get_current_developer_package", return_value=mock_pkg), \
                patch("rez.release_vcs.create_release_vcs", return_value=MagicMock()), \
                patch("rez.build_system.create_build_system", return_value=MagicMock()), \
                patch("rez.build_process.create_build_process", return_value=mock_builder), \
                patch("rez.cli.release.call", side_effect=fake_editor_empty), \
                patch("builtins.input", return_value="c"), \
                patch("os.remove", side_effect=OSError("perm")):
            command(opts, parser)
        mock_builder.release.assert_called_with(release_message=None, variants=None)


if __name__ == "__main__":
    unittest.main()
