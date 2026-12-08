from pysmt.environment import Environment

from lib_core.data import Formalization, Requirement
from lib_pea.countertrace import Countertrace
from lib_pea.countertrace_to_pea import PeaBuilder
from lib_pea.pea import PhaseSetsPea


def get_pea_from_formalisation(
    smt_env: Environment, req: Requirement, f: Formalization, i: int, ct: Countertrace
) -> PhaseSetsPea:
    """Builds the automaton of a countertrace. smt_env has to be the environment the countertrace was created in:
    building the automaton simplifies its guards with z3, and translating them back only finds the variables of the
    requirements in that environment (another one would replace them by fresh, unrelated symbols)."""
    sfid = f"c_{req.rid}_{f.id}_{i}_"
    return PeaBuilder(smt_env).build_automaton(ct, sfid)
