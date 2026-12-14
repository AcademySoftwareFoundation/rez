# SPDX-License-Identifier: Apache-2.0
# Copyright Contributors to the Rez Project


"""Rez's original dependency solver."""
from rez.solver import Solver


def register_plugin():
    return Solver
