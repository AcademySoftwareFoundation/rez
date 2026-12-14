"""Test plugin that selects the last candidate of a single leaf request."""
from rez.solver import SolverPlugin, SolverStatus
from rez.vendor.pygraph.classes.digraph import digraph


class BazSolver(SolverPlugin):
    status = SolverStatus.unsolved
    resolved_packages = None
    resolved_ephemerals = None

    def solve(self):
        request, = self.request_list
        candidates = list(self.package_cache.iter_candidates(request.name, request.range))
        if not candidates:
            self.status = SolverStatus.failed
            return
        self.resolved_packages = candidates[-1:]
        self.resolved_ephemerals = []
        self.status = SolverStatus.solved

    def get_graph(self):
        graph = digraph()
        if self.resolved_packages:
            graph.add_nodes(self.finalise(self.resolved_packages, []))
        return graph

    def failure_description(self):
        return "No matching candidate"


def register_plugin():
    return BazSolver
