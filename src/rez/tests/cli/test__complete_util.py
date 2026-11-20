# SPDX-License-Identifier: Apache-2.0
# Copyright Contributors to the Rez Project


"""Unit tests for rez.cli._complete_util."""
from __future__ import annotations

import argparse
import os
import unittest
from unittest.mock import patch

from rez.tests.util import TestBase, TempdirMixin, restore_os_environ
from rez.utils.platform_ import platform_


class TestCliCompleteUtil(TestBase, TempdirMixin):
    """Tests for rez.cli._complete_util."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        TempdirMixin.setUpClass()

    @classmethod
    def tearDownClass(cls):
        TempdirMixin.tearDownClass()
        super().tearDownClass()

    def test_config_and_package_completers(self):
        from rez.cli._complete_util import (
            ConfigCompleter,
            PackageCompleter,
            PackageFamilyCompleter,
        )

        with patch("rez.config.config.get_completions", return_value=["packages_path"]) as mock_cfg:
            self.assertEqual(ConfigCompleter("pack"), ["packages_path"])
        mock_cfg.assert_called_once_with("pack")

        with patch("rez.packages.get_completions", return_value=["foo-1.0"]) as mock_pkg:
            self.assertEqual(PackageCompleter("foo"), ["foo-1.0"])
        mock_pkg.assert_called_once_with("foo")

        with patch("rez.packages.get_completions", return_value=["foo"]) as mock_fam:
            self.assertEqual(PackageFamilyCompleter("fo"), ["foo"])
        mock_fam.assert_called_once_with("fo", family_only=True)

    @unittest.skipIf(platform_.name == "windows", "POSIX execute bits not supported on Windows")
    def test_executables_completer(self):
        from rez.cli._complete_util import ExecutablesCompleter

        bindir = os.path.join(self.root, "bin")
        os.makedirs(bindir, exist_ok=True)
        exe_path = os.path.join(bindir, "mytool")
        non_exe_path = os.path.join(bindir, "mydoc")
        with open(exe_path, "w") as f:
            f.write("#!/bin/sh\n")
        os.chmod(exe_path, 0o755)
        with open(non_exe_path, "w") as f:
            f.write("text\n")
        os.chmod(non_exe_path, 0o644)

        with restore_os_environ():
            os.environ["PATH"] = bindir + os.pathsep + os.path.join(self.root, "missing")
            res = ExecutablesCompleter("my")
        self.assertEqual(res, {"mytool"})

    def test_files_completer(self):
        from rez.cli._complete_util import FilesCompleter

        fdir = os.path.join(self.root, "files")
        sub = os.path.join(fdir, "subdir")
        os.makedirs(sub, exist_ok=True)
        with open(os.path.join(fdir, "alpha.rxt"), "w") as f:
            f.write("")
        with open(os.path.join(fdir, "alpha.txt"), "w") as f:
            f.write("")

        # Relative path with file_patterns and dirs=False
        with patch("os.getcwd", return_value=fdir):
            res = list(FilesCompleter(files=True, dirs=False, file_patterns=["*.rxt"])("a"))
        self.assertEqual(res, ["alpha.rxt"])

        # files=False, dirs=True (with empty prefix so files are skipped too)
        with patch("os.getcwd", return_value=fdir):
            res_dirs = list(FilesCompleter(files=False, dirs=True)(""))
        self.assertIn("subdir" + os.path.sep, res_dirs)
        self.assertIn("subdir", res_dirs)

        # Absolute prefix
        res_abs = list(FilesCompleter()(os.path.join(fdir, "alpha.r")))
        self.assertEqual(res_abs, [os.path.join(fdir, "alpha.rxt")])

        # Nonexistent path -> []
        self.assertEqual(list(FilesCompleter()("/nonexistent_dir_xyz/foo")), [])

    def test_and_and_sequenced_completers(self):
        from rez.cli._complete_util import AndCompleter, SequencedCompleter

        def c1(p, **kw):
            return [p + "1"]

        def c2(p, **kw):
            return [p + "2"]

        and_c = AndCompleter(c1, c2)
        self.assertEqual(and_c("x"), {"x1", "x2"})

        seq = SequencedCompleter("extra_0", c1, c2)
        self.assertEqual(seq("p", parsed_args=argparse.Namespace(extra_0=[])), ["p1"])
        self.assertEqual(seq("p", parsed_args=argparse.Namespace(extra_0=["a"])), ["p2"])
        self.assertEqual(seq("p", parsed_args=argparse.Namespace(extra_0=["a", "b", "c"])), ["p2"])
        self.assertEqual(seq("p", parsed_args=argparse.Namespace()), [])


if __name__ == "__main__":
    unittest.main()
