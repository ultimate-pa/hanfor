import uuid
import time
import logging

from flask import Blueprint, request, render_template
from flask_restx import Resource, Namespace
from pysmt.environment import Environment

from lib_core.data import VariableCollection, Variable, Requirement
from lib_pea.formal_utils import get_semantics_from_requirement
from lib_pea.pea import PhaseSetsPea
from lib_pea.req_to_pea import get_pea_from_formalisation
from lib_pea.utils import strtobool
from req_simulator.scenario import Scenario
from req_simulator.simulator import Simulator
from ressources.simulator_ressource import SimulatorRessource  # TODO move this class to some better place
from hanfor_flask import current_app, nocache
from lib_core.api_models import (
    ErrorMessageModel,
    SimulatorCheckRequestModel,
    SimulatorCreateRequestModel,
    SimulatorListModel,
    SimulatorModel,
    SimulatorNameModel,
    SimulatorNextRequestModel,
    SimulatorScenarioModel,
)

blueprint = Blueprint("simulator", __name__, template_folder="templates", url_prefix="/simulator")

api = Namespace("Simulator", "Simulator api Description", path="/simulator", ordered=True)


@blueprint.route("", methods=["GET", "POST", "DELETE"])
@nocache
def index():
    return SimulatorRessource(current_app, request).apply_request()


@api.route("")
class ApiSimulators(Resource):
    @api.param("name", "Only return the simulators with this name.", _in="query")
    @api.response(200, "Success", SimulatorListModel)
    def get(self):
        """Get all Simulator Names, optionally filtered by name"""
        name = request.args.get("name")
        return [
            {"id": k, "name": v.name}
            for k, v in current_app.simulator_cache.copy().items()
            if name is None or v.name == name
        ], 200

    @api.expect(SimulatorCreateRequestModel)
    @api.response(200, "Success", SimulatorNameModel)
    @api.response(400, "Bad Request", ErrorMessageModel)
    def post(self):
        """Create a new Simulator"""
        requirement_ids = request.json.get("requirement_ids", [])
        name = request.json.get("name", "")

        if len(requirement_ids) <= 0:
            return {"error": "Bad Request", "message": "No requirement ids given."}, 400

        if name == "":
            name = "unnamed"

        smt_env = Environment()
        var_collection = VariableCollection(
            current_app.db.get_objects(Variable).values(), current_app.db.get_objects(Requirement).values()
        )
        requirements = list(current_app.db.get_objects(Requirement).values())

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
            return {
                "error": "Bad Request",
                "message": "None of the selected requirements has a formalization that can be simulated.",
            }, 400

        simulator_id = str(uuid.uuid4())
        current_app.simulator_cache[simulator_id] = Simulator(simulator_id, smt_env, peas, name=name)

        return {"id": simulator_id, "name": name}, 200


@api.route("/<string:simulator_id>")
class ApiSimulator(Resource):

    @api.response(200, "Success", SimulatorModel)
    @api.response(404, "Not Found")
    def get(self, simulator_id: str):
        """Get a Simulator"""
        if simulator_id not in current_app.simulator_cache:
            return None, 404
        simulator = current_app.simulator_cache[simulator_id]
        return simulator.get_json_data(), 200

    @api.response(204, "Success")
    @api.response(404, "Not Found")
    def delete(self, simulator_id: str):
        """Delete a Simulator"""
        if current_app.simulator_cache.pop(simulator_id, None) is None:
            return None, 404
        return None, 204


@api.route("/<string:simulator_id>/modal")
class ApiSimulatorModal(Resource):

    @api.response(200, "Success")
    @api.response(404, "Not Found")
    def get(self, simulator_id: str):
        """Get Simulator Modal"""
        if simulator_id not in current_app.simulator_cache:
            return None, 404
        simulator = current_app.simulator_cache[simulator_id]
        tmgr = simulator.smt_env.type_manager
        validation_patterns = {
            tmgr.BOOL(): r"^0|false|False|1|true|True$",
            tmgr.INT(): r"^[+-]?\d+$",
            tmgr.REAL(): r"^[+-]?\d*[.]?\d+$",
        }
        return (
            render_template(
                "simulator/modal.html",
                simulator=simulator,
                valid_patterns=validation_patterns,
            ),
            200,
        )


@api.route("/<string:simulator_id>/scenario")
class ApiSimulatorScenario(Resource):

    @api.response(200, "Success", SimulatorScenarioModel)
    @api.response(404, "Not Found")
    def get(self, simulator_id: str):
        """Get Simulator Scenario"""
        if simulator_id not in current_app.simulator_cache:
            return None, 404
        simulator = current_app.simulator_cache[simulator_id]
        scenario = Scenario(simulator.smt_env, simulator.times, {k: v for k, v in simulator.models.items()})
        return scenario.to_object(), 200

    @api.expect(SimulatorScenarioModel)
    @api.response(200, "Success", SimulatorModel)
    @api.response(400, "Bad Request", ErrorMessageModel)
    @api.response(404, "Not Found")
    def post(self, simulator_id: str):
        """Set Simulator Scenario"""
        if simulator_id not in current_app.simulator_cache:
            return None, 404
        simulator = current_app.simulator_cache[simulator_id]

        error = simulator.scenario_error(request.json)
        if error is not None:
            return {"error": "Bad Request", "message": error}, 400

        scenario = Scenario(simulator.smt_env).from_object(request.json)
        new_simulator = Simulator(simulator_id, simulator.smt_env, simulator.peas, scenario, simulator.name)
        current_app.simulator_cache[simulator_id] = new_simulator

        return new_simulator.get_json_data(), 200

    @api.response(204, "Success")
    @api.response(404, "Not Found")
    def delete(self, simulator_id: str):
        """Delete Simulator Scenario"""
        if simulator_id not in current_app.simulator_cache:
            return None, 404
        simulator = current_app.simulator_cache[simulator_id]
        simulator.scenario = None
        return None, 204


@api.route("/<string:simulator_id>/check")
class ApiSimulatorCheck(Resource):
    @api.expect(SimulatorCheckRequestModel)
    @api.response(200, "Success", SimulatorModel)
    @api.response(400, "Bad Request", ErrorMessageModel)
    @api.response(404, "Not Found")
    def post(self, simulator_id: str):
        """Check next transitions"""
        if simulator_id not in current_app.simulator_cache:
            return None, 404
        simulator: Simulator = current_app.simulator_cache[simulator_id]

        missing = [f for f in ("time_step", "max_results", "variables") if f not in request.json]
        if missing:
            return {"error": "Bad Request", "message": f"Missing fields: {', '.join(missing)}"}, 400

        time_step = request.json["time_step"]
        max_results = request.json["max_results"]
        variables = request.json["variables"]

        if not isinstance(variables, dict):
            return {"error": "Bad Request", "message": "variables must be an object."}, 400

        var_str_mapping = {str(k): k for k in simulator.variables}
        unknown = [k for k in variables if k not in var_str_mapping]
        if unknown:
            return {"error": "Bad Request", "message": f"Unknown variables: {', '.join(unknown)}"}, 400

        tmgr = simulator.smt_env.type_manager
        fmgr = simulator.smt_env.formula_manager
        const_mapping = {
            tmgr.BOOL(): lambda v: fmgr.Bool(bool(strtobool(str(v)))),
            tmgr.INT(): lambda v: fmgr.Int(int(v)),
            tmgr.REAL(): lambda v: fmgr.Real(float(v)),
        }

        try:
            time_step = float(time_step)
            max_results = int(max_results)
            variables = {
                var_str_mapping[k]: const_mapping[var_str_mapping[k].symbol_type()](v) if v is not None else v
                for k, v in variables.items()
            }
        except (TypeError, ValueError) as e:
            return {"error": "Bad Request", "message": f"Invalid value: {e}"}, 400

        simulator.time_steps[-1] = time_step
        simulator.max_results = max_results
        simulator.update_variables(variables)

        start = time.time()
        if not simulator.check_sat():
            return {"error": "Bad Request", "message": simulator.sat_error}, 400
        logging.debug(f"Did sat-check. Took {time.time() - start} sec")

        return simulator.get_json_data(), 200


@api.route("/<string:simulator_id>/next")
class ApiSimulatorNext(Resource):
    @api.expect(SimulatorNextRequestModel)
    @api.response(200, "Success", SimulatorModel)
    @api.response(400, "Bad Request", ErrorMessageModel)
    @api.response(404, "Not Found")
    def post(self, simulator_id: str):
        """Take the next transition"""
        if simulator_id not in current_app.simulator_cache:
            return None, 404
        simulator: Simulator = current_app.simulator_cache[simulator_id]
        transition_id = request.json.get("transition_id")

        if transition_id is None:
            return {"error": "Bad Request", "message": "No transition id given."}, 400

        # bool is a subclass of int, but true/false is not a transition id
        if not isinstance(transition_id, int) or isinstance(transition_id, bool):
            return {"error": "Bad Request", "message": "Transition id must be an integer."}, 400

        error = simulator.step_next(transition_id)
        if error is not None:
            return {"error": "Bad Request", "message": error}, 400

        return simulator.get_json_data(), 200


@api.route("/<string:simulator_id>/back")
class ApiSimulatorBack(Resource):
    @api.response(200, "Success", SimulatorModel)
    @api.response(400, "Bad Request", ErrorMessageModel)
    @api.response(404, "Not Found")
    def post(self, simulator_id: str):
        """Revert the last transition"""
        if simulator_id not in current_app.simulator_cache:
            return None, 404

        simulator: Simulator = current_app.simulator_cache[simulator_id]

        if not simulator.step_back():
            return {"error": "Bad Request", "message": "Step back not possible."}, 400

        return simulator.get_json_data(), 200
