import warnings
from types import SimpleNamespace
from unittest import TestCase

from pysmt.environment import Environment

from lib_pea.countertrace import CountertraceTransformer
from lib_pea.req_to_pea import get_pea_from_formalisation
from lib_pea.utils import get_countertrace_parser
from tests.test_req_simulator.test_counter_trace import pattern_cases


class TestReqToPea(TestCase):
    def test_guards_keep_the_variables_of_the_countertrace(self):
        """The automaton has to use the variables of the countertrace. Building it simplifies the guards with z3; if the
        translation back to pysmt uses another pysmt environment than the countertrace, it does not know the variables
        and replaces them by fresh, unrelated symbols (__z3_0, ...), so the guards no longer depend on the variables."""
        smt_env = Environment()
        expressions, ct_str, _ = pattern_cases(smt_env, "absence_between")
        ct = CountertraceTransformer(smt_env, expressions).transform(get_countertrace_parser().parse(ct_str))
        requirement, formalization = SimpleNamespace(rid="req"), SimpleNamespace(id=0)

        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            pea = get_pea_from_formalisation(smt_env, requirement, formalization, 0, ct)

        self.assertEqual([], [str(w.message) for w in caught if "Defining new symbol" in str(w.message)])

        guard_symbols = {s for ts in pea.transitions.values() for t in ts for s in t.guard.get_free_variables()}
        self.assertTrue(
            set(expressions.values()) <= guard_symbols, msg="The guards lost variables of the countertrace."
        )
        for symbol in guard_symbols:
            self.assertIs(smt_env.formula_manager.get_symbol(symbol.symbol_name()), symbol)
