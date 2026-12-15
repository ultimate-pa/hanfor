from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass
from typing import Any

from pysmt.environment import Environment
from pysmt.fnode import FNode
from pysmt.rewritings import conjunctive_partition

from lib_core.data import Requirement, Formalization
from lib_pea.config import SOLVER_NAME
from lib_pea.countertrace_to_pea import PeaBuilder
from lib_pea.location import PhaseSetsLocation
from lib_pea.pea import PhaseSetsPea
from lib_pea.transition import PhaseSetsTransition
from req_simulator.scenario import Scenario
from req_simulator.utils import num_zeros


class Simulator:
    @dataclass
    class SatResult:
        transitions: PhaseSetsTransition
        model: dict[FNode, FNode]
        guard: FNode

    def __init__(
        self,
        simulator_id: str,
        smt_env: Environment,
        peas: list[PhaseSetsPea],
        scenario: Scenario | None = None,
        name: str = "unnamed",
        test: bool = False,
    ) -> None:
        self.simulator_id = simulator_id
        self.name: str = name
        self.scenario: Scenario | None = scenario

        self.__smt_env: Environment = smt_env
        self.__fmgr = self.__smt_env.formula_manager
        self.__tmgr = self.__smt_env.type_manager
        self.__solver = self.__smt_env.factory.get_solver(name=SOLVER_NAME)

        self.times: list[float] = [0.0]  # history
        self.time_steps: list[float] = [1.0]  # history

        self.peas: list[PhaseSetsPea] = peas
        self.current_phases: list[list[PhaseSetsLocation | None]] = [[None] * len(self.peas)]  # history
        self.clocks: list[dict[str, float]] = [{vv: 0.0 for v in self.peas for vv in v.clocks}]  # history
        self.sat_results: list[Simulator.SatResult] = []
        self.sat_error: str | None = None
        self.max_results: int = -1

        self.variables: dict[FNode, list[FNode | None]] = {
            v: [None] for p in self.peas for v in p.countertrace.extract_variables()
        }  # history
        self.models: dict[FNode, list[FNode | None]] = {k: [None] for k in self.variables}  # history

        if self.scenario is not None:
            if not test:
                self.scenario.remove_variables(self.scenario.difference(list(self.variables.keys())))

                if len(self.scenario.variables) != len(self.variables):
                    diff = [k for k in self.variables if k not in self.scenario.variables]
                    raise ValueError("Missing variables in scenario: %s" % diff)

            self.time_steps[-1] = self.scenario.times[len(self.times)] - self.scenario.times[len(self.times) - 1]
            for k, v in self.variables.items():
                v[-1] = self.scenario.variables[k][len(self.times)]

    def scenario_error(self, scenario: Any) -> str | None:
        """Returns why the scenario (in the format of Scenario.to_object) does not fit this simulator, or None."""
        error = Scenario.format_error(scenario)
        if error is not None:
            return error

        missing = [str(v) for v in self.variables if str(v) not in scenario["data"]]
        if missing:
            return f"The scenario has no values for: {', '.join(missing)}"

        # A name that is already a symbol of another type cannot be redefined.
        symbols = {s.symbol_name(): s for s in self.__fmgr.get_all_symbols()}
        for name, variable in scenario["data"].items():
            if name in symbols and str(symbols[name].symbol_type()) != variable["type"]:
                return f"Variable {name} is {symbols[name].symbol_type()}, not {variable['type']}."

        return None

    @staticmethod
    def value_to_json(value: FNode | None) -> bool | int | float | None:
        """Converts a constant (or None for "no value") into the matching JSON value."""
        if value is None:
            return None
        if value.is_bool_constant():
            return bool(value.constant_value())
        if value.is_int_constant():
            return int(value.constant_value())
        if value.is_real_constant():
            return float(value.constant_value())
        raise ValueError(f"Not a constant: {value}")

    def history_to_json(self, history: dict[FNode, list[FNode | None]]) -> dict[str, list[bool | int | float | None]]:
        return {str(k): [self.value_to_json(v_) for v_ in v] for k, v in history.items()}

    def get_json_data(self) -> dict[str, Any]:
        """The state for the REST API, with JSON numbers and booleans instead of strings."""
        return {
            "simulator_id": self.simulator_id,
            "simulator_name": self.name,
            "scenario": self.get_scenario(),
            "cartesian_size": self.get_cartesian_size(),
            "time_step": self.time_steps[-1],
            "times": self.get_times(),
            "transitions": self.get_transitions(),
            "variables": self.get_variables(),
            "active_dc_phases": self.get_active_dc_phases(),
            "models": self.get_models(),
            "types": self.get_types(),
            "max_results": self.max_results,
        }

    def all_vars_are_None(self) -> bool:
        return len(self.variables) == len([k for k, v in self.variables.items() if v[-1] is None])

    def get_cartesian_size(self) -> int:
        return math.prod(len(self.peas[i].transitions[v]) for i, v in enumerate(self.current_phases[-1]))

    def get_times(self) -> list[float]:
        return self.times.copy()

    def get_times_str(self) -> list[str]:
        return [str(v) for v in self.times]

    def get_types(self) -> dict[str, str]:
        return {str(k): str(k.symbol_type()) for k in self.variables}

    def get_variables(self) -> dict[str, list[bool | int | float | None]]:
        return self.history_to_json(self.variables)

    def get_variables_str(self) -> dict[str, list[str]]:
        return {str(k): [str(v_) for v_ in v] for k, v in self.variables.items()}

    def get_scenario(self) -> dict[str, Any] | None:
        if self.scenario is None:
            return None

        return {
            "times": [float(t) for t in self.scenario.times],
            "variables": self.history_to_json(self.scenario.variables),
        }

    def get_scenario_str(self) -> dict[str, Any] | None:
        if self.scenario is None:
            return None

        return {
            "times": [str(v) for v in self.scenario.times],
            "variables": {str(k): [str(v_) for v_ in v] for k, v in self.scenario.variables.items()},
        }

    def get_models(self) -> dict[str, list[bool | int | float | None]]:
        return self.history_to_json(self.models)

    def get_models_str(self) -> dict[str, list[str]]:
        return {str(k): [str(v_) for v_ in v] for k, v in self.models.items()}

    def get_active_dc_phases(self) -> dict[str, list[str]]:
        result = {"complete": [], "waiting": [], "exceeded": []}

        if not self.current_phases[-1] or not self.current_phases[-1][0]:
            return result

        clock_assertions = self.build_clocks_assertion(self.clocks[-1])

        for i, current_phase in enumerate(self.current_phases[-1]):
            prefix = f"{self.peas[i].requirement.rid}_{self.peas[i].formalization.id}_{self.peas[i].countertrace_id}_"

            for v in current_phase.label.active:
                is_complete = self.__solver.is_sat(
                    self.__fmgr.And(
                        PeaBuilder(self.__smt_env).complete(
                            self.peas[i].countertrace, current_phase.label, v, "c_" + prefix
                        ),
                        clock_assertions,
                    )
                )

                if is_complete:
                    result["complete"].append(prefix + str(v))
                    continue

                if v not in current_phase.label.less:
                    result["waiting"].append(prefix + str(v))
                    continue

                result["exceeded"].append(prefix + str(v))

        return result

    def get_transitions(self) -> list[dict[str, Any]]:
        results = []

        for r in self.sat_results:
            results.append({str(k): self.value_to_json(v) for k, v in r.model.items() if self.variables[k][-1] is None})

        return results

    def get_transitions_str(self):
        results = []

        for sat_result in self.sat_results:
            model = "; ".join([f"{k} = {v}" for k, v in sat_result.model.items() if self.variables[k][-1] is None])
            results.append(model if model != "" else "True")

        return results

    def get_pea_mapping(self) -> dict[Requirement, dict[Formalization, dict[str, PhaseSetsPea]]]:
        result = defaultdict(lambda: defaultdict(dict))

        for pea in self.peas:
            result[pea.requirement][pea.formalization][pea.countertrace_id] = pea

        return result

    @staticmethod
    def load_scenario_from_file(simulator: Simulator, path: str) -> Simulator:
        return Simulator(simulator.peas, Scenario.load_from_file(path))

    def save_scenario_to_file(self, path: str) -> None:
        Scenario.save_to_file(self.scenario, path)

    def update_variables(self, variables: dict[FNode, FNode | None] = None) -> None:
        # TODO: fix scenario
        if variables is None and self.scenario is not None:
            variables = self.scenario.valuations.get(self.times[-1]).values

        if variables is not None:
            for k, v in variables.items():
                self.variables[k][-1] = v

    @staticmethod
    def update_clocks(clocks: dict[str, float], resets: frozenset[str], time_step: float) -> dict[str, float]:
        result = clocks.copy()

        for k, v in result.items():
            result[k] = time_step if k in resets else v + time_step

        return result

    def build_variables_assertion(self, variables: dict[FNode, FNode]) -> FNode:
        return self.__fmgr.And(self.__fmgr.EqualsOrIff(k, v) for k, v in variables.items() if v is not None)

    def build_clocks_assertion(self, clocks: dict[str, float]) -> FNode:
        return self.__fmgr.And(
            self.__fmgr.Equals(self.__fmgr.Symbol(k, self.__tmgr.REAL()), self.__fmgr.Real(v))
            for k, v in clocks.items()
        )

    def calculate_max_time_step(self, transition: PhaseSetsTransition, clocks: dict[str, float], time_step: float):
        k, v = transition.dst.get_min_clock_bound()

        if k is not None and v is not None:
            delta = v - clocks[k]
            time_step = time_step if delta <= 0 else min(time_step, delta)

        return time_step

    def compute_max_duration(self, transition) -> float:
        result = self.time_steps[-1]

        # transitions_list = [v.phases[self.current_phases[-1][i]] for i, v in enumerate(self.peas)]

        # for transitions in transitions_list:
        # for transition in transitions:
        min_bound = transition.dst.get_min_clock_bound()

        if min_bound is None:
            return result

        clock, bound, is_lt_bound = min_bound
        diff = bound - self.clocks[-1][clock]
        result_ = bound if clock in transition.resets else round(diff, num_zeros(diff) + 1)

        # if is_lt_bound:
        #    num_zeros = -math.floor(math.log10(result_)) - 1
        #    result_ = result_ - 0.1 if result_ >= 1 else round(result_ - pow(10, -num_zeros - 1), num_zeros + 1)

        # if result_ < result:
        #    result = result_

        return min(result_, result)

    def pre_check(
        self, phases: list[PhaseSetsLocation], var_asserts: FNode, clock_asserts: FNode
    ) -> list[list[PhaseSetsTransition]]:
        result = []

        for i, transitions in enumerate(phases):
            result_ = []
            last_fail = None

            for e in transitions:
                # Check the guard with var and clock asserts.
                if not self.__solver.is_sat(self.__fmgr.And(e.guard, var_asserts, clock_asserts)):
                    last_fail = self.__fmgr.And(e.guard, var_asserts, clock_asserts)
                    continue

                # Compute duration to the closest bound, update clocks and build clock asserts.
                self.time_steps[-1] = self.compute_max_duration(e)
                updated_clocks = self.update_clocks(self.clocks[-1], e.resets, self.time_steps[-1])
                updated_clocks_assert = self.build_clocks_assertion(updated_clocks)

                # Check the clock invariant of p'. (special case: last non-true phase has bound type '<=')
                if not self.__solver.is_sat(self.__fmgr.And(e.dst.clock_invariant, updated_clocks_assert)):
                    continue

                result_.append(e)

            # Check whether at least one transition is enabled.
            # If not store an error message.
            if len(result_) <= 0:
                reason = ""
                if len(transitions) <= 0:
                    reason += "inconsistency"
                else:
                    reason += "unrealizable input, " + self.describe_unsat_core(last_fail)

                self.sat_error = "Requirement violation: %s, Formalization: %s, Countertrace: %s\nReason: %s" % (
                    self.peas[i].requirement.rid,
                    self.peas[i].formalization.id,
                    self.peas[i].countertrace_id,
                    reason,
                )

                break

            result.append(result_)

        return result

    def check_sat(self) -> bool:
        self.sat_results = []
        self.sat_error = None

        if not self.time_steps[-1] > 0.0:
            self.sat_error = "Time step must be greater than zero."
            # raise ValueError('Time step must be greater than zero.')
            return False

        var_asserts = self.build_variables_assertion({k: v[-1] for k, v in self.variables.items()})
        clock_asserts = self.build_clocks_assertion(self.clocks[-1])

        inputs = self.pre_check(
            [v.transitions[self.current_phases[-1][i]] for i, v in enumerate(self.peas)], var_asserts, clock_asserts
        )

        if self.sat_error is not None:
            return False

        self.sat_results = self.cartesian_check(inputs, var_asserts, clock_asserts)
        return len(self.sat_results) != 0

    def cartesian_check(
        self,
        phases: list[list[PhaseSetsTransition]],
        var_asserts,
        clock_asserts,
        i: int = 0,
        guard=None,
        trs=(),
        max_results=20,
        num_transitions=1,
    ) -> list[SatResult]:

        # Terminate if tuple of transitions is complete.
        if i >= len(phases):
            self.__solver.is_sat(self.__fmgr.And(guard, var_asserts, clock_asserts))
            model = self.__solver.get_model()
            values = model.get_values(self.variables.keys())
            values.update({k: v[-1] for k, v in self.variables.items() if v[-1] is not None})

            return [Simulator.SatResult(trs, values, None)]

        result = []
        num_transitions *= len(phases[i])

        for transition in phases[i]:
            # Check conjunction of guards including the one of this transition with var and clock asserts.
            guard_ = (
                self.__fmgr.And(guard, transition.guard) if guard is not None else self.__fmgr.And(transition.guard)
            )

            if not self.__solver.is_sat(self.__fmgr.And(guard_, var_asserts, clock_asserts)):
                self.last_fail = guard_
                continue

            # Call again to check transitions of next location.
            result.extend(
                self.cartesian_check(
                    phases, var_asserts, clock_asserts, i + 1, guard_, trs + (transition,), max_results, num_transitions
                )
            )

            if self.max_results > 0 and num_transitions >= self.max_results and len(result) >= 1:
                break

        # Check whether at least one transition is enabled.
        # If not store an error message.
        if i == 0 and len(result) == 0:
            reason = ""

            if self.__solver.is_sat(self.__fmgr.And(self.last_fail, clock_asserts)):
                reason += "unrealizable input"
            else:
                reason += "inconsistency" if self.current_phases[-1][0] == None else "rt-inconsistency"

            unsat_core = self.describe_unsat_core(self.last_fail)

            self.sat_error = "Requirement violation: %s, Formalization: %s, Countertrace: %s\nReason: %s, %s" % (
                self.peas[i].requirement.rid,
                self.peas[i].formalization.id,
                self.peas[i].countertrace_id,
                reason,
                unsat_core,
            )

        return result

    def describe_unsat_core(self, formula: FNode) -> str:
        """The conjuncts of the unsatisfiable formula that contradict each other, for the error messages."""
        # Not self.__solver.get_unsat_core(): that returns the core of the assertions added to that solver beforehand.
        # A list, not the generator of conjunctive_partition: get_unsat_core iterates the clauses twice.
        clauses = list(conjunctive_partition(formula))
        unsat_core = self.__smt_env.factory.get_unsat_core(clauses, solver_name=SOLVER_NAME)
        return "Unknown" if not unsat_core else "\n" + ", ".join(f.serialize() for f in unsat_core)

    def step_next(self, enabled_transition_index: int) -> str | None:
        """Takes the transition and returns None, or returns why it is not possible and changes nothing."""
        if not 0 <= enabled_transition_index < len(self.sat_results):
            return (
                f"Transition {enabled_transition_index} does not exist, "
                f"there are {len(self.sat_results)} transitions. Run a check first."
            )

        if self.scenario is not None and self.times[-1] >= self.scenario.times[-1]:
            return "Scenario end reached."

        if self.time_steps[-1] < 1e-5:
            return "Timestep is too small."

        sat_result = self.sat_results[enabled_transition_index]

        # Save state
        self.times.append(self.times[-1])
        self.time_steps.append(self.time_steps[-1])
        self.current_phases.append(self.current_phases[-1].copy())
        self.clocks.append(self.clocks[-1].copy())

        for k, v in self.models.items():
            v.append(v[-1])

        for k, v in self.variables.items():
            v.append(v[-1])

        # step
        for k, v in self.models.items():
            v[-1] = sat_result.model[k]

        resets = frozenset()
        for i, transition in enumerate(sat_result.transitions):
            self.current_phases[-1][i] = transition.dst
            resets |= transition.resets

        self.clocks[-1] = self.update_clocks(self.clocks[-1], resets, self.time_steps[-1])

        self.sat_results = []
        self.times[-1] += self.time_steps[-1]

        if self.scenario is None:
            return

        configuration = self.scenario.get_configuration(self.times[-1])

        if configuration is None:
            return

        self.time_steps[-1] = configuration.time - self.times[-1]

        for k, v in self.variables.items():
            v[-1] = configuration.variables[k]

    def step_back(self) -> bool:
        if len(self.times) < 2:
            return False

        self.times.pop()
        self.time_steps.pop()
        self.current_phases.pop()
        self.clocks.pop()

        for k, v in self.models.items():
            v.pop()

        for k, v in self.variables.items():
            v.pop()

        return True

    def variable_constraints(self):
        # TODO: Do not modify existing member variables ;-)
        print("Called function variable constraints ...")

    def inconsistency_pre_check(self):
        # TODO: Do not modify existing member variables ;-)
        print("Called function inconsistency pre check ...")

    @property
    def smt_env(self):
        return self.__smt_env
