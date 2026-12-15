from dataclasses import dataclass

from pysmt.environment import Environment
from pysmt.fnode import FNode

from json_db_connector.json_db import DatabaseField, DatabaseFieldType
from lib_core.data import Requirement, Variable
from quickchecks.domain_context import DomainContext, SOLVER_NAME, LOGIC


class DomainCompletenessOutcome:
    COMPLETE = "COMPLETE"
    INCOMPLETE = "INCOMPLETE"
    INCOMPLETE_UNCONSTRAINT = "INCOMPLETE_UNCONSTRAINT"
    INCONSISTENT_CONSTRAINTS = "INCONSISTENT_CONSTRAINTS"


@dataclass
@DatabaseFieldType()
@DatabaseField("var", str)
@DatabaseField("outcome", str)
@DatabaseField("message", str)
@DatabaseField("gap", str)
class DomainCompletenessCheck:
    var: str
    outcome: str
    message: str = ""
    gap: str = ""


class DomainCompleteness:
    """Checks requirements for domain completeness as defined in the report for Metarequirements"""

    CHECK_ID = "domain_completeness"

    def __init__(self, smt_env: Environment) -> None:
        self._smt_env = smt_env
        self._fmgr = smt_env.formula_manager

    def run(self, requirements: list[Requirement], variables: set[Variable]) -> list[DomainCompletenessCheck]:
        context = DomainContext(self._smt_env, requirements, variables)
        results = []

        with self._smt_env.factory.get_solver(SOLVER_NAME, LOGIC) as solver:
            if not context.is_consistent(solver):
                return [DomainCompletenessCheck("", outcome=DomainCompletenessOutcome.INCONSISTENT_CONSTRAINTS)]
            observed = context.observed_variables()
            for var in variables:
                v = context.smt_var(var)
                if v is None or v not in observed:
                    continue
                I_v = context.calculate_I_v(v)
                E_v = context.calculate_E_v(v)
                results.append(self.completeness_check(I_v, E_v, var, solver))
        return results

    def completeness_check(self, I_v: FNode, E_v: FNode, variable: Variable, solver) -> DomainCompletenessCheck:
        gap = self._smt_env.simplifier.simplify(self._fmgr.And(self._fmgr.Not(I_v), E_v))
        if not solver.is_sat(gap):
            return DomainCompletenessCheck(variable.name, DomainCompletenessOutcome.COMPLETE)
        if solver.is_valid(E_v):
            outcome = DomainCompletenessOutcome.INCOMPLETE_UNCONSTRAINT
        else:
            outcome = DomainCompletenessOutcome.INCOMPLETE
        return DomainCompletenessCheck(variable.name, outcome, gap=gap.serialize())
