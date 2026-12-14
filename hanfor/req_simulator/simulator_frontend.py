from flask import Blueprint, render_template, request
from flask_restx import Resource, Namespace

from ressources.simulator_ressource import SimulatorRessource  # TODO move this class to some better place
from hanfor_flask import current_app, nocache

blueprint = Blueprint("simulator", __name__, template_folder="templates", url_prefix="/simulator")

api = Namespace("Simulator", "Simulator api Description", path="/simulator", ordered=True)




@blueprint.route("", methods=["GET", "POST", "DELETE"])
@nocache
def index():
    return SimulatorRessource(current_app, request).apply_request()
