import json
import logging
import threading
import time
import uuid
from contextlib import nullcontext

import yaml
from flask import render_template
from pysmt.environment import Environment

from lib_core.data import Requirement, VariableCollection, Variable
from lib_core.pattern.patterns_basic import APattern
from lib_pea.formal_utils import get_semantics_from_requirement, has_variable_with_unknown_type
from lib_pea.pea import PhaseSetsPea
from lib_pea.req_to_pea import (
    get_pea_from_formalisation,
)
from lib_pea.utils import strtobool
from req_simulator.scenario import Scenario
from req_simulator.simulator import Simulator
from req_simulator.utils import parse_json_or_yaml_string
from ressources import Ressource


class SimulatorRessource(Ressource):
    simulator_cache: dict[str, Simulator] = {}
    simulator_locks: dict[str, threading.Lock] = {}

    def __init__(self, app, request):
        super().__init__(app, request)

    @classmethod
    def simulator_lock(cls, simulator_id: str | None):
        if not simulator_id:
            return nullcontext()
        return cls.simulator_locks.setdefault(simulator_id, threading.Lock())

    def GET(self):
        command = self.request.args.get("command")

        with self.simulator_lock(self.request.args.get("simulator_id")):
            if command == "get_simulators":
                self.get_simulators()

            if command == "get_simulator":
                self.get_simulator()

            if command == "start_simulator":
                self.start_simulator()

            if command == "scenario_save":
                self.scenario_save()

            if command == "get_ct":  # unused?
                self.get_ct()

            if command == "variable_constraints":  # unfunctional
                self.variable_constraints()

            if command == "inconsistency_pre_check":  # unfunctional
                self.inconsistency_pre_check()

    def POST(self):
        command = self.request.form.get("command")

        with self.simulator_lock(self.request.form.get("simulator_id")):
            if command == "create_simulator":
                self.create_simulator()

            if command == "scenario_load":
                self.scenario_load()

            if command == "scenario_exit":
                self.scenario_exit()

            if command == "step_check":
                self.step_check()

            if command == "step_next":
                self.step_next()

            if command == "step_back":
                self.step_back()

    def DELETE(self):
        command = self.request.form.get("command")

        with self.simulator_lock(self.request.form.get("simulator_id")):
            if command == "delete_simulator":
                self.delete_simulator()

    def get_simulators(self) -> None:
        self.response.data = {"simulators": {k: v.name for k, v in self.simulator_cache.copy().items()}}

    def get_simulator(self) -> bool:
        request = self.request.args if len(self.request.args) > 0 else self.request.form
        simulator_id = request.get("simulator_id")

        if simulator_id == "":
            self.response.success = False
            self.response.errormsg = "No simulator id given."
            return False

        simulator = self.simulator_cache[simulator_id]

        self.response.data = {
            "simulator_id": simulator_id,
            "simulator_name": simulator.name,
            "scenario": simulator.get_scenario_str(),
            "cartesian_size": str(simulator.get_cartesian_size()),
            "time_step": str(simulator.time_steps[-1]),
            "times": simulator.get_times_str(),
            "transitions": simulator.get_transitions_str(),
            "variables": simulator.get_variables_str(),
            "active_dc_phases": simulator.get_active_dc_phases(),
            "models": simulator.get_models_str(),
            "types": simulator.get_types(),
            "max_results": str(simulator.max_results),
        }

        return True

    def start_simulator(self) -> None:
        if not self.get_simulator():
            return

        simulator = self.simulator_cache[self.response.data["simulator_id"]]
        tmgr = simulator.smt_env.type_manager
        validation_patterns = {
            tmgr.BOOL(): r"^0|false|False|1|true|True$",
            tmgr.INT(): r"^[+-]?\d+$",
            tmgr.REAL(): r"^[+-]?\d*[.]?\d+$",
        }
        self.response.data["html"] = render_template(
            "simulator/modal.html",
            simulator=simulator,
            valid_patterns=validation_patterns,
        )

    def scenario_save(self) -> None:
        if not self.get_simulator():
            return

        simulator = self.simulator_cache[self.response.data["simulator_id"]]
        scenario = Scenario(simulator.smt_env, simulator.times, {k: v for k, v in simulator.models.items()})
        self.response.data["scenario_str"] = scenario.to_json_string()

    def create_simulator(self) -> None:
        requirement_ids = json.loads(self.request.form.get("requirement_ids"))
        simulator_name = self.request.form.get("simulator_name")
        smt_env = Environment()

        if len(requirement_ids) <= 0:
            self.response.success = False
            self.response.errormsg = "No requirement ids given."
            return

        var_collection = VariableCollection(
            self.app.db.get_objects(Variable).values(), self.app.db.get_objects(Requirement).values()
        )
        requirements = list(self.app.db.get_objects(Requirement).values())

        peas: list[PhaseSetsPea] = []
        for requirement in requirements:
            # filter for selected requirements
            if requirement.rid not in requirement_ids:
                continue
            cts = get_semantics_from_requirement(smt_env, requirement, requirements, var_collection)
            for (f, i), ct in cts.items():
                pea = get_pea_from_formalisation(smt_env, requirement, f, i, ct)
                pea.requirement = requirement
                pea.formalization = f
                pea.countertrace_id = i
                peas.append(pea)

        if len(peas) <= 0:
            self.response.success = False
            self.response.errormsg = "None of the selected requirements has a formalization that can be simulated."
            return

        simulator_id = uuid.uuid4().hex
        self.simulator_cache[simulator_id] = Simulator(simulator_id, smt_env, peas, name=simulator_name)

        self.response.data = {"simulator_id": simulator_id, "simulator_name": simulator_name}

    def get_ct(self):
        request = self.request.args if len(self.request.args) > 0 else self.request.form
        requirement_ids = json.loads(request.get("req"))
        if len(requirement_ids) <= 0:
            self.response.success = False
            self.response.errormsg = "No requirement ids given."
            return

        result = {"requirements": {}, "variables": []}

        var_collection = VariableCollection(
            self.app.db.get_objects(Variable).values(), self.app.db.get_objects(Requirement).values()
        )
        variables = {k: v.type for k, v in var_collection.collection.items()}
        result["variables"] = [
            {"name": k, "type": v.type, "value": v.value} for k, v in var_collection.collection.items()
        ]

        for requirement_id in requirement_ids:
            requirement = self.app.db.get_object(Requirement, requirement_id)
            formalizations = {}
            for formalization in requirement.formalizations.values():
                counter_traces = []
                if not formalization.is_pattern_based():
                    continue
                if not formalization.scoped_pattern.is_instantiatable():
                    return
                if has_variable_with_unknown_type(formalization, variables) or formalization.type_inference_errors:
                    return

                scope = formalization.scoped_pattern.scope.name
                pattern = formalization.scoped_pattern.pattern.name

                if APattern.get_pattern(pattern).has_countertraces(scope):
                    raise ValueError(f"No countertrace given: {scope}, {pattern}")

                expressions = {}
                for k, v in formalization.expressions_mapping.items():
                    expressions[k] = v.raw_expression

                for i, ct_str in enumerate(APattern().get_pattern(pattern).get_countertraces(scope)):
                    counter_traces.append(ct_str)
                formalizations[formalization.id] = {"counter_traces": counter_traces, "expressions": expressions}

            result["requirements"][requirement_id] = formalizations

        self.response.data = result

    def variable_constraints(self) -> None:
        simulator_id = self.request.args.get("simulator_id")

        simulator = self.simulator_cache[simulator_id]
        simulator.variable_constraints()

    def inconsistency_pre_check(self) -> None:
        simulator_id = self.request.args.get("simulator_id")

        simulator = self.simulator_cache[simulator_id]
        simulator.inconsistency_pre_check()

    def scenario_load(self) -> None:
        simulator_id = self.request.form.get("simulator_id")
        scenario_str = self.request.form.get("scenario_str")

        if scenario_str == "":
            self.response.success = False
            self.response.errormsg = "No scenario given."
            return

        try:
            scenario_object = parse_json_or_yaml_string(scenario_str)
        except yaml.YAMLError as e:
            self.response.success = False
            self.response.errormsg = f"The scenario is no valid JSON or YAML: {e}"
            return

        simulator = self.simulator_cache[simulator_id]
        error = simulator.scenario_error(scenario_object)
        if error is not None:
            self.response.success = False
            self.response.errormsg = error
            return

        scenario = Scenario(simulator.smt_env).from_object(scenario_object)
        self.simulator_cache[simulator_id] = Simulator(
            simulator_id, simulator.smt_env, simulator.peas, scenario, simulator.name
        )

        self.get_simulator()

    def scenario_exit(self) -> None:
        self.get_simulator()

        simulator = self.simulator_cache[self.response.data["simulator_id"]]
        simulator.scenario = None
        self.response.data["scenario"] = None

    def step_check(self) -> None:
        simulator_id = self.request.form.get("simulator_id")
        time_step = self.request.form.get("time_step")
        max_results = self.request.form.get("max_results")
        variables = json.loads(self.request.form.get("variables"))

        simulator = self.simulator_cache[simulator_id]
        simulator.time_steps[-1] = float(time_step)
        simulator.max_results = int(max_results)

        var_str_mapping = {str(k): k for k in simulator.variables}
        tmgr = simulator.smt_env.type_manager
        fmgr = simulator.smt_env.formula_manager
        const_mapping = {
            tmgr.BOOL(): lambda v: fmgr.Bool(bool(strtobool(v))),
            tmgr.INT(): lambda v: fmgr.Int(int(v)),
            tmgr.REAL(): lambda v: fmgr.Real(float(v)),
        }

        variables = {
            var_str_mapping[k]: const_mapping[var_str_mapping[k].symbol_type()](v) if v is not None else v
            for k, v in variables.items()
        }

        simulator.update_variables(variables)

        start = time.time()
        if not simulator.check_sat():
            self.response.success = False
            self.response.errormsg = simulator.sat_error
            return
        logging.debug(f"Did sat-check. Took {time.time() - start} sec")

        self.get_simulator()

    def step_next(self) -> None:
        simulator_id = self.request.form.get("simulator_id")
        transition_id = self.request.form.get("transition_id")

        if transition_id is None or transition_id == "":
            self.response.success = False
            self.response.errormsg = "No transition id given."
            return

        simulator = self.simulator_cache[simulator_id]
        error = simulator.step_next(int(transition_id))
        if error is not None:
            self.response.success = False
            self.response.errormsg = error
            return
        self.get_simulator()

    def step_back(self) -> None:
        simulator_id = self.request.form.get("simulator_id")

        simulator = self.simulator_cache[simulator_id]
        if not simulator.step_back():
            self.response.success = False
            self.response.errormsg = "Step back not possible."

        self.get_simulator()

    def delete_simulator(self) -> None:
        simulator_id = self.request.form.get("simulator_id")

        if simulator_id == "":
            self.response.success = False
            self.response.errormsg = "No simulator id given."
            return

        if self.simulator_cache.pop(simulator_id, None) is None:
            self.response.success = False
            self.response.errormsg = "Could not find simulator with given id."

        self.get_simulators()
