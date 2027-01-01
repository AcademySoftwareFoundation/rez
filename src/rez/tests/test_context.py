# SPDX-License-Identifier: Apache-2.0
# Copyright Contributors to the Rez Project


"""
test resolved contexts
"""
from rez.tests.util import restore_os_environ, restore_sys_path, TempdirMixin, \
    TestBase
from rez.resolved_context import ResolvedContext
from rez.resolver import ResolverStatus
from rez.bundle_context import bundle_context
from rez.bind import hello_world
from rez.utils.platform_ import platform_
from rez.utils.filesystem import is_subdirectory
from rez.version import Requirement
import unittest
import subprocess
import platform
import shutil
import os.path
import os
import textwrap


class TestContext(TestBase, TempdirMixin):
    @classmethod
    def setUpClass(cls) -> None:
        TempdirMixin.setUpClass()

        cls.packages_path = os.path.join(cls.root, "packages")
        os.makedirs(cls.packages_path)
        hello_world.bind(cls.packages_path)

        cls.settings = dict(
            packages_path=[cls.packages_path],
            package_filter=None,
            implicit_packages=[],
            warn_untimestamped=False,
            resolve_caching=False)

    @classmethod
    def tearDownClass(cls) -> None:
        TempdirMixin.tearDownClass()

    def test_create_context(self) -> None:
        """Test creation of context."""
        r = ResolvedContext([])
        r.print_info()

        r = ResolvedContext(["hello_world"])
        r.print_info()

    def test_apply(self) -> None:
        """Test apply() function."""
        # Isolate our changes to os.environ and sys.path and return to the
        # original state to not mess with our test environment.
        with restore_os_environ(), restore_sys_path():
            r = ResolvedContext(["hello_world"])
            r.apply()
            self.assertEqual(os.environ.get("OH_HAI_WORLD"), "hello")

    # TODO make shell-dependent (wait until port to pytest)
    def test_execute_command(self) -> None:
        """Test command execution in context."""
        if platform_.name == "windows":
            self.skipTest("This test does not run on Windows due to problems"
                          " with the automated binding of the 'hello_world'"
                          " executable.")

        r = ResolvedContext(["hello_world"])
        p = r.execute_command(["hello_world"], stdout=subprocess.PIPE, text=True)
        stdout, _ = p.communicate()
        stdout = stdout.strip()
        self.assertEqual(stdout, "Hello Rez World!")

    def test_resolved_packages_testing_environ(self) -> None:
        """Test resolving packages within a testing environment behaves correctly"""
        packages_path = self.data_path("builds", "packages")

        # Note how we use testing=True
        r = ResolvedContext(["testing_obj"], testing=True, package_paths=[packages_path])
        resolvedPackages = [x.qualified_package_name for x in r.resolved_packages]
        self.assertEqual(resolvedPackages, ["floob", "testing_obj-1.0.0"])

    def test_execute_command_testing_environ(self) -> None:
        """Test that execute_command properly sets test specific environ dict"""
        self.inject_python_repo()
        packages_path = self.data_path("builds", "packages")
        r = ResolvedContext(
            ["testing_obj", "python"],
            testing=True,
            package_paths=[packages_path] + self.settings["packages_path"]
        )
        self.assertEqual(r.get_environ().get("CAR_IDEA"), "STURDY STEERING WHEEL")

    def test_execute_command_environ(self) -> None:
        """Test that execute_command properly sets environ dict."""
        self.inject_python_repo()
        r = ResolvedContext(["hello_world", "python"])
        self._test_execute_command_environ(r)

    def _test_execute_command_environ(self, r) -> None:
        pycode = ("import os; "
                  "print(os.getenv(\"BIGLY\")); "
                  "print(os.getenv(\"OH_HAI_WORLD\"))")

        args = ["python", "-c", pycode]

        parent_environ = {"BIGLY": "covfefe"}
        p = r.execute_command(args, parent_environ=parent_environ,
                              stdout=subprocess.PIPE)
        stdout, _ = p.communicate()
        stdout = stdout.strip()
        parts = [x.strip() for x in stdout.decode("utf-8").split('\n')]

        self.assertEqual(parts, ["covfefe", "hello"])

    def test_serialize(self) -> None:
        """Test context serialization."""

        # save
        file = os.path.join(self.root, "test.rxt")
        r = ResolvedContext(["hello_world"])
        r.save(file)

        # load
        r2 = ResolvedContext.load(file)
        self.assertEqual(r.resolved_packages, r2.resolved_packages)

        # verify
        env = r2.get_environ()
        self.assertEqual(env.get("OH_HAI_WORLD"), "hello")

    def test_deserialize_older_versions(self) -> None:
        """Test deserialization of older contexts."""
        baked_contexts_path = self.data_path("contexts")

        for context_file in os.listdir(baked_contexts_path):
            # load
            _ = ResolvedContext.load(os.path.join(baked_contexts_path, context_file))

    def test_retarget(self) -> None:
        """Test that a retargeted context behaves identically."""
        self.inject_python_repo()

        # make a copy of the pkg repo
        packages_path2 = os.path.join(self.root, "packages2")
        shutil.copytree(self.packages_path, packages_path2)

        # create a context, retarget to pkg repo copy
        r = ResolvedContext(["hello_world", "python"])
        r2 = r.retargeted(package_paths=[packages_path2, os.environ["__REZ_SELFTEST_PYTHON_REPO"]])

        # check the pkg we contain is in the copied pkg repo
        variant = r2.resolved_packages[0]
        self.assertTrue(is_subdirectory(variant.root, packages_path2))

        self._test_execute_command_environ(r2)

    def test_bundling_serialises_location_inside_bundle(self) -> None:
        # Regression (bundling through an alias): with
        # resolve_links_on_windows enabled on Windows, the containment check
        # canonicalised (resolved) both paths, but the relative location was
        # computed over alias-preserving abspaths - so a junctioned bundle
        # path serialised "../physical/packages" instead of "packages",
        # escaping the bundle on reload. relpath must be computed over the
        # same canonical forms containment was judged on.
        #
        # Simulation: patch real_path to its Windows semantic
        # (alias-preserving abspath); the canonicalising helpers are left
        # native, matching Windows with the setting enabled.
        import unittest.mock

        physical = os.path.join(self.root, self._testMethodName,
                                "bundle_phys")
        # MIXED-CASE directory name: the serialised relative location must
        # preserve casing (a 'packages' serialization would fail to resolve
        # on a case-sensitive filesystem when the bundle is moved there).
        os.makedirs(os.path.join(physical, "Packages"))
        alias = os.path.join(self.root, self._testMethodName, "bundle_alias")
        os.symlink(physical, alias)

        handle = {"variables": {"repository_type": "filesystem",
                                "location": os.path.join(physical,
                                                         "Packages")}}
        ResolvedContext.local.bundle_path = alias
        try:
            # create=True: the fix removed real_path from this code path
            # entirely (relpath is computed over canonical forms). The patch
            # is a no-op now, but if the code ever regresses back to
            # real_path-based relpath, the Windows semantic (abspath) makes
            # the alias-mismatch failure resurface and this test catches it.
            #
            # The scenario modelled here is Windows with link resolution
            # ENABLED (that is where containment canonicalisation and the
            # relpath forms diverged). Activate the setting explicitly -
            # with it off, native Windows does not resolve the alias and
            # containment fails before the code under test is even reached.
            self.update_settings({"resolve_links_on_windows": True})
            with unittest.mock.patch("rez.resolved_context.real_path",
                                     os.path.abspath, create=True):
                ResolvedContext._adjust_variant_for_bundling(handle, out=True)
        finally:
            ResolvedContext.local.bundle_path = None

        # the serialised location must be relative AND case-preserving
        self.assertEqual(handle["variables"]["location"], "Packages")

    def test_bundled(self) -> None:
        """Test that a bundled context behaves identically."""

        self.inject_python_repo()

        def _test_bundle(path) -> None:
            # load the bundled context
            r2 = ResolvedContext.load(os.path.join(path, "context.rxt"))

            # check the pkg we contain is in the bundled pkg repo
            variant = r2.resolved_packages[0]
            self.assertTrue(
                is_subdirectory(variant.root, path),
                "Expected variant root %r of variant %r to be a subdirectory of %r"
                % (variant.root, variant.uri, path)
            )

            self._test_execute_command_environ(r2)

        bundle_path = os.path.join(self.root, "bundle")

        # create context and bundle it
        r = ResolvedContext(["hello_world", "python"])
        bundle_context(
            context=r,
            dest_dir=bundle_path,
            force=True,
            verbose=True
        )

        # test the bundle
        _test_bundle(bundle_path)

        # copy the bundle and test the copy
        bundle_path2 = os.path.join(self.root, "bundle2")
        shutil.copytree(bundle_path, bundle_path2)
        _test_bundle(bundle_path2)

        # Create a bundle in a symlinked dest path. Bugs can arise where the
        # real path is used in some places and not others.
        #
        if platform.system().lower() in ("linux", "darwin"):
            hard_path = os.path.join(self.root, "foo")
            bundles_path = os.path.join(self.root, "bundles")
            bundle_path3 = os.path.join(bundles_path, "bundle3")

            os.mkdir(hard_path)
            os.symlink(hard_path, bundles_path)

            r = ResolvedContext(["hello_world", "python"])
            bundle_context(
                context=r,
                dest_dir=bundle_path3,
                force=True,
                verbose=True
            )

            _test_bundle(bundle_path3)

    def test_orderer_variants(self) -> None:
        """Test that package orderers apply to the variants of packages, not just requires."""
        from rez.plugin_managers import plugin_manager
        from rez.version import Version

        PerFamilyOrder = plugin_manager.get_plugin_class("package_order", "per_family")
        VersionSplitPackageOrder = plugin_manager.get_plugin_class("package_order", "version_split")

        packages_path = self.data_path("solver", "packages")

        # Verify that we get the latest python without an orderer
        r = ResolvedContext(
            ["pyvariants", "!nada"],
            package_paths=[packages_path],
        )
        resolved = [x.qualified_package_name for x in r.resolved_packages]
        self.assertEqual(resolved, ['python-2.7.0', 'pyvariants-2'])

        # Now verify that we correctly get python-2.6.8 when the orderer demands it.
        orderers = [PerFamilyOrder({
            "python": VersionSplitPackageOrder(Version("2.6.8")),
        })]
        r = ResolvedContext(
            ["pyvariants", "!nada"],
            package_orderers=orderers,
            package_paths=[packages_path],
        )
        resolved = [x.qualified_package_name for x in r.resolved_packages]
        self.assertEqual(resolved, ['python-2.6.8', 'pyvariants-2'])

    def test_orderer_package_argument(self) -> None:
        """Test that the packages argument to an orderer gives expected results."""
        from rez.plugin_managers import plugin_manager
        from rez.version import Version

        VersionSplitPackageOrder = plugin_manager.get_plugin_class("package_order", "version_split")

        packages_path = self.data_path("solver", "packages")

        # Verify that the orderer applies to all packages.
        orderers = [VersionSplitPackageOrder(Version("2.6.8"))]
        r = ResolvedContext(
            ["python"],
            package_orderers=orderers,
            package_paths=[packages_path],
        )
        resolved = [x.qualified_package_name for x in r.resolved_packages]
        self.assertEqual(resolved, ['python-2.6.8'])

        # Verify that the orderer applies to a specified package.
        orderers = [VersionSplitPackageOrder(Version("2.6.8"), packages="python")]
        r = ResolvedContext(
            ["python"],
            package_orderers=orderers,
            package_paths=[packages_path],
        )
        resolved = [x.qualified_package_name for x in r.resolved_packages]
        self.assertEqual(resolved, ['python-2.6.8'])

        # Verify that the orderer does not apply to a packages that are not requested.
        orderers = [VersionSplitPackageOrder(Version("2.6.8"), packages="pyfoo")]
        r = ResolvedContext(
            ["python"],
            package_orderers=orderers,
            package_paths=[packages_path],
        )
        resolved = [x.qualified_package_name for x in r.resolved_packages]
        self.assertEqual(resolved, ['python-2.7.0'])

    def test_serialize_roundtrip_with_extra_settings(self):
        from rez.plugin_managers import plugin_manager
        from rez.version import Version

        VersionSplitPackageOrder = plugin_manager.get_plugin_class("package_order", "version_split")

        packages_path = self.data_path("solver", "packages")

        file = os.path.join(self.root, "roundtrip.rxt")
        orderers = [VersionSplitPackageOrder(Version("2.6.8"))]
        r1 = ResolvedContext(
            ["python"],
            package_orderers=orderers,
            package_paths=[packages_path],
        )
        r1.save(file)
        r2 = ResolvedContext.load(file)

        self.assertEqual(r1, r2)

        ignored_properties = [
            'load_path',
            'graph_string',
            'graph_'
        ]
        for k, v in r1.__dict__.items():
            if k in ignored_properties:
                continue
            # check types here, as not all type instances are comparable
            self.assertIs(type(v), type(r2.__dict__.get(k)))

    def test_ephemerals_update_during_resolution(self):
        packages_path = os.path.join(self.root, "ephemeral_packages")
        package_version = os.path.join(packages_path, "package", "1.0.0")
        package_definition = os.path.join(package_version, "package.py")

        package_contents = textwrap.dedent("""
            name = "package"
            version = "1.0.0"

            def commands():
                if "myeph" in ephemerals:
                    env.EPH_SEEN_IN_COMMANDS = "1"
                else:
                    env.EPH_SEEN_IN_COMMANDS = "0"
        """)

        os.makedirs(package_version)

        with open(package_definition, "w") as fh:
            fh.write(package_contents)

        r = ResolvedContext(["package", ".myeph-1"], package_paths=[packages_path])
        self.assertEqual(r.status, ResolverStatus.solved)

        self.assertEqual(r.resolved_ephemerals, [Requirement(".myeph-1")])

        environ = r.get_environ()
        self.assertEqual(environ.get("EPH_SEEN_IN_COMMANDS"), "1")

    def test_ephemerals_update_during_resolution_with_late_function(self):
        packages_path = os.path.join(self.root, "ephemeral_packages_with_late_function")
        package_version = os.path.join(packages_path, "package", "1.0.0")
        package_definition = os.path.join(package_version, "package.py")

        package_contents = textwrap.dedent("""
            name = "package"
            version = "1.0.0"

            # This late function will trigger the ephemeral binding before the end of
            # the resolution.
            @late()
            def requires():
                return []

            def commands():
                if "myeph" in ephemerals:
                    env.EPH_SEEN_IN_COMMANDS = "1"
                else:
                    env.EPH_SEEN_IN_COMMANDS = "0"
        """)

        os.makedirs(package_version)

        with open(package_definition, "w") as fh:
            fh.write(package_contents)

        r = ResolvedContext(["package", ".myeph-1"], package_paths=[packages_path])
        self.assertEqual(r.status, ResolverStatus.solved)

        self.assertEqual(r.resolved_ephemerals, [Requirement(".myeph-1")])

        environ = r.get_environ()
        self.assertEqual(environ.get("EPH_SEEN_IN_COMMANDS"), "1")


if __name__ == '__main__':
    unittest.main()
