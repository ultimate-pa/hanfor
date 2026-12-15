import logging

from pysmt.environment import Environment
from pysmt.fnode import FNode

from lib_core import boogie_parsing
from lib_core.data import Formalization, Requirement, Variable
from lib_core.scopes import Scope
from lib_pea.boogie_pysmt_transformer import BoogiePysmtTransformer

SOLVER_NAME = "z3"
LOGIC = "UFLIRA"


class DomainContext:
    """Extracts E_v and I_v for the checks of domain completeness and domain compatibility"""

    def __init__(self, smt_env: Environment, requirements: list[Requirement], variables: set[Variable]) -> None:
        self._smt_env = smt_env
        self._fmgr = smt_env.formula_manager
        self._parser = boogie_parsing.get_parser_instance()
        self._parser_cache: dict[str, FNode | None] = {}
        self._smt_transformer = BoogiePysmtTransformer(smt_env, variables)

        self._environment: list[FNode] = self._extract_env_assumption(variables)
        self._observables: dict[FNode, set[FNode]] = self._extract_observables(requirements)

        self._env_cache: dict[FNode, FNode] = {}
        self._req_cache: dict[FNode, FNode] = {}

    def smt_var(self, variable: Variable) -> FNode | None:
        return self._smt_transformer.smt_vars.get(variable.name)

    def observed_variables(self) -> set[FNode]:
        return set(self._observables)

    def is_consistent(self, solver) -> bool:
        return solver.is_sat(self._fmgr.And(self._environment))

    def calculate_E_v(self, v: FNode) -> FNode:
        if v not in self._env_cache:
            self._env_cache[v] = self._project(self._fmgr.And(self._environment), v)
        return self._env_cache[v]

    def calculate_I_v(self, v: FNode) -> FNode:
        if v not in self._req_cache:
            projections = [self._project(o, v) for o in self._observables.get(v, ())]
            self._req_cache[v] = self._fmgr.Or(projections)
        return self._req_cache[v]

    def _env_assumption(self, formalisation: Formalization, context: str) -> FNode | None:
        """returns the state invariant of a constraint"""
        formula = self._pattern_formula(formalisation, context)
        scope = formalisation.scoped_pattern.scope
        if formula is None:
            return None
        if scope == Scope.GLOBALLY:
            return formula
        if scope == Scope.AFTER:
            P = self._parsed_expression(formalisation, "P", context)
            if P is None:
                return None
            return self._fmgr.Implies(P, formula)
        if scope == Scope.AFTER_UNTIL:
            P = self._parsed_expression(formalisation, "P", context)
            Q = self._parsed_expression(formalisation, "Q", context)
            if Q is None or P is None:
                return None
            else:
                return self._fmgr.Implies(self._fmgr.And(P, self._fmgr.Not(Q)), formula)
        return None

    def _pattern_formula(self, formalisation: Formalization, context: str) -> FNode | None:
        """Considers pattern Universality (R), Absence (not R) and Invariance (R -> S)"""
        R = self._parsed_expression(formalisation, "R", context)
        if R is None:
            return None
        pattern = formalisation.scoped_pattern.pattern.name
        if pattern == "Universality":
            return R
        if pattern == "Absence":
            return self._fmgr.Not(R)
        if pattern == "Invariance":
            S = self._parsed_expression(formalisation, "S", context)
            if S is None:
                return None
            return self._fmgr.Implies(R, S)
        return None

    def _parsed_expression(self, formalisation: Formalization, key: str, context: str) -> FNode | None:
        expression = formalisation.expressions_mapping.get(key)
        if not expression or not expression.raw_expression:
            return None
        return self._parse(expression.raw_expression, f"{context} [{key}]")

    def _extract_env_assumption(self, variables: set[Variable]) -> list[FNode]:
        assumptions = []
        for var in variables:
            for key, formalisation in var.constraints.items():
                assumption = self._env_assumption(formalisation, f"constraint {var.name}/{key}")
                if assumption is not None:
                    assumptions.append(assumption)
        return assumptions

    def _extract_observables(self, requirements: list[Requirement]) -> dict[FNode, set[FNode]]:
        observables = {}
        for req in requirements:
            for formalisation in req.formalizations.values():
                if not formalisation.is_pattern_based():
                    continue
                for raw in self._bool_expressions(formalisation):
                    expr = self._parse(raw, f"observable {req.rid}")
                    if expr is None:
                        continue
                    for v in self._smt_env.fvo.get_free_variables(expr):
                        observables.setdefault(v, set()).add(expr)
        return observables

    def _bool_expressions(self, formalisation):
        results = []
        expression_types = formalisation.scoped_pattern.get_allowed_types()
        for ident, expression in formalisation.expressions_mapping.items():
            # filter empty expressions and correct expression type
            if (
                expression
                and expression.raw_expression
                and ident in expression_types
                and boogie_parsing.BoogieType.real not in expression_types[ident]
            ):
                results.append(expression.raw_expression)
        return results

    def _parse(self, raw_expression: str, context: str) -> FNode | None:
        if raw_expression in self._parser_cache:
            return self._parser_cache[raw_expression]
        try:
            ast = self._parser.parse(raw_expression)
            result = self._smt_transformer.transform(ast)
        except Exception as e:
            logging.error(f"Parsing error in {context} expression `{raw_expression}`.\n {e}")
            result = None
        self._parser_cache[raw_expression] = result
        return result

    def _project(self, formula: FNode, v: FNode) -> FNode:
        others = []
        for w in self._smt_env.fvo.get_free_variables(formula):
            if w != v:
                others.append(w)
        if others:
            formula = self._smt_env.factory.QuantifierEliminator(SOLVER_NAME).eliminate_quantifiers(
                self._fmgr.Exists(others, formula)
            )
        return self._smt_env.simplifier.simplify(formula)
