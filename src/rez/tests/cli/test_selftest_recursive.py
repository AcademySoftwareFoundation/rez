# SPDX-License-Identifier: Apache-2.0
# Copyright Contributors to the Rez Project


"""Unit tests for recursive subpackage test discovery in rez.cli.selftest."""

import argparse
import os
import sys
import types
from unittest.mock import MagicMock, patch

from rez.cli import selftest
from rez.tests.util import TestBase


class TestSelftestRecursiveDiscovery(TestBase):
    """Verify setup_parser, run_unittest, and run_pytest handle subpackages."""

    @staticmethod
    def _make_fake_module(doc):
        mod = types.ModuleType("test_fake")
        mod.__doc__ = doc
        mod.__file__ = "/fake/test_fake.py"
        return mod

    def test_setup_parser_discovers_subpackage_via_import_module(self):
        fake_top = self._make_fake_module("Top-level tests.")
        fake_sub = self._make_fake_module("Subpackage tests.")

        def fake_iter_modules(paths):
            if paths == [selftest.tests_dir]:
                return [
                    (MagicMock(), "__pycache__", True),
                    (MagicMock(), "test_top", False),
                    (MagicMock(), "test_subpkg", True),
                    (MagicMock(), "helper", False),
                ]
            return [(MagicMock(), "test_item", False)]

        parser = argparse.ArgumentParser()
        fake_all = []
        fake_map = {}

        imported = []

        def fake_import_module(name):
            imported.append(name)
            if name == "rez.tests.test_top":
                return fake_top
            if name == "rez.tests.test_subpkg.test_item":
                return fake_sub
            raise ImportError(name)

        with patch("rez.cli.selftest.iter_modules", side_effect=fake_iter_modules):
            with patch("rez.cli.selftest.all_module_tests", fake_all):
                with patch("rez.cli.selftest.test_modules_map", fake_map):
                    with patch(
                        "rez.cli.selftest.importlib.import_module",
                        side_effect=fake_import_module,
                    ):
                        selftest.setup_parser(parser)

        self.assertEqual(
            imported,
            ["rez.tests.test_top", "rez.tests.test_subpkg.test_item"],
        )
        self.assertEqual(fake_all, ["top", "subpkg-item"])
        self.assertEqual(
            fake_map["top"],
            ("rez.tests.test_top", "test_top.py"),
        )
        self.assertEqual(
            fake_map["subpkg-item"],
            ("rez.tests.test_subpkg.test_item", os.path.join("test_subpkg", "test_item.py")),
        )
        # Verify CLI flags were registered for both top-level and subpackage modules
        opts = parser.parse_args(["--top", "--subpkg-item"])
        self.assertEqual(opts.module_tests, ["top", "subpkg-item"])

    def test_runners_resolve_subpackage_from_test_modules_map(self):
        fake_map = {
            "cli-bench": (
                "rez.tests.cli.test_bench",
                os.path.join("cli", "test_bench.py"),
            )
        }
        fake_unittest_main = MagicMock()
        fake_pytest = types.ModuleType("pytest")
        fake_pytest.main = MagicMock(return_value=0)

        with patch("rez.cli.selftest.test_modules_map", fake_map):
            with patch.dict(
                sys.modules,
                {"unittest.main": types.SimpleNamespace(main=fake_unittest_main)},
            ):
                selftest.run_unittest(["cli-bench"], [], 1)
            fake_unittest_main.assert_called_once_with(
                module=None,
                argv=[sys.argv[0], "rez.tests.cli.test_bench"],
                verbosity=1,
            )

            with patch.dict(sys.modules, {"pytest": fake_pytest}):
                with self.assertRaises(SystemExit) as cm:
                    selftest.run_pytest(["cli-bench"], [], 0, None)
            self.assertEqual(cm.exception.code, 0)
            fake_pytest.main.assert_called_once_with(
                args=[os.path.join(selftest.tests_dir, "cli", "test_bench.py")]
            )
