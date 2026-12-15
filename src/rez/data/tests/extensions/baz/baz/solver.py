"""Test plugin that selects the oldest version of a single leaf request."""
from rez.packages import iter_packages
from rez.solver import PackageVariant, SolverPlugin, SolverStatus
from rez.vendor.pygraph.classes.digraph import digraph


class BazSolver(SolverPlugin):
    status = SolverStatus.unsolved
    resolved_packages = None
    resolved_ephemerals = None

    @classmethod
    def name(cls):
        return "baz"

    def solve(self):
        request, = self.request_list
        packages = iter_packages(request.name, request.range, paths=self.package_paths)
        oldest = min(packages, key=lambda package: package.version, default=None)
        if oldest is None:
            self.status = SolverStatus.failed
            return
        self.resolved_packages = [PackageVariant(next(oldest.iter_variants()), self.building)]
        self.resolved_ephemerals = []
        self.status = SolverStatus.solved

    def get_graph(self):
        graph = digraph()
        if self.resolved_packages:
            graph.add_node(self.resolved_packages[0].name)
        return graph

    def failure_description(self):
        return "No matching candidate"


def register_plugin():
    return BazSolver
