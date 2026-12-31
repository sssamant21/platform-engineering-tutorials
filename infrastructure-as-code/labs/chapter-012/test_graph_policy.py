import copy
import json
import unittest
from pathlib import Path
from graph_policy import validate

BASE = json.loads((Path(__file__).parent / "graph.json").read_text(encoding="utf-8"))

class GraphPolicyTests(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(validate(BASE), [])

    def test_missing_dependency(self):
        d = copy.deepcopy(BASE)
        d["nodes"][1]["depends_on"] = ["unknown"]
        self.assertTrue(any("missing dependency" in e for e in validate(d)))

    def test_cycle(self):
        d = copy.deepcopy(BASE)
        d["nodes"][0]["depends_on"] = ["audit"]
        self.assertTrue(any("cycle" in e for e in validate(d)))

    def test_duplicate_id(self):
        d = copy.deepcopy(BASE)
        d["nodes"][1]["id"] = "seed"
        self.assertTrue(any("duplicate id" in e for e in validate(d)))

    def test_prod_auto_apply(self):
        d = copy.deepcopy(BASE)
        d["environment"] = "prod"
        d["auto_apply"] = True
        self.assertTrue(any("auto_apply" in e for e in validate(d)))

    def test_prod_db_delete(self):
        d = copy.deepcopy(BASE)
        d["environment"] = "prod"
        d["nodes"][0].update(kind="database", action="delete", dbre_approved=False)
        self.assertTrue(any("DBRE" in e for e in validate(d)))

    def test_prod_db_approved(self):
        d = copy.deepcopy(BASE)
        d["environment"] = "prod"
        d["nodes"][0].update(kind="database", action="delete", dbre_approved=True)
        self.assertEqual(validate(d), [])

    def test_approval_matrix(self):
        for env in ("dev", "staging", "prod"):
            for kind in ("database", "rds", "service"):
                for action in ("create", "update", "no-op", "delete", "replace"):
                    for approved in (True, False):
                        d = copy.deepcopy(BASE)
                        d["environment"] = env
                        d["nodes"][0].update(kind=kind, action=action, dbre_approved=approved)
                        deny = (env == "prod" and kind != "service"
                                and action in ("delete", "replace") and not approved)
                        with self.subTest(env=env, kind=kind, action=action, approved=approved):
                            self.assertEqual(bool(validate(d)), deny)

    def test_unknown_or_malformed(self):
        for fields in (dict(id=" "), dict(id=" seed"), dict(kind="other"), dict(kind=[]),
                       dict(action=None), dict(action="destroy"), dict(action={}),
                       dict(dbre_approved=1), dict(depends_on=[{}])):
            d = copy.deepcopy(BASE)
            d["nodes"][0].update(fields)
            self.assertTrue(validate(d))

    def test_missing_node_fields(self):
        for key in BASE["nodes"][0]:
            d = copy.deepcopy(BASE)
            del d["nodes"][0][key]
            self.assertTrue(validate(d), key)

    def test_malformed_auto_apply(self):
        for value in (None, "false", 0):
            self.assertTrue(validate(dict(BASE, auto_apply=value)))

    def test_duplicate_edge(self):
        d = copy.deepcopy(BASE)
        d["nodes"][1]["depends_on"] = ["seed", "seed"]
        self.assertTrue(validate(d))

    def test_self_loop(self):
        d = copy.deepcopy(BASE)
        d["nodes"][0]["depends_on"] = ["seed"]
        self.assertTrue(any("cycle" in e for e in validate(d)))

    def test_deep_chain(self):
        nodes = [dict(BASE["nodes"][0], id=str(i), depends_on=[str(i+1)] if i < 1999 else [])
                 for i in range(2000)]
        self.assertEqual(validate(dict(BASE, nodes=nodes)), [])
        nodes[-1]["depends_on"] = ["0"]
        self.assertTrue(any("cycle" in e for e in validate(dict(BASE, nodes=nodes))))

    def test_all_four_node_graphs(self):
        from itertools import permutations
        ids = "abcd"
        edges = list(permutations(ids, 2))
        # Independent oracle: a DAG admits at least one ordering with every
        # prerequisite before its dependent.
        orders = [dict(zip(order, range(4))) for order in permutations(ids)]
        acyclic = 0
        for mask in range(1 << len(edges)):
            chosen = [edge for i, edge in enumerate(edges) if mask & (1 << i)]
            valid = any(all(pos[b] < pos[a] for a, b in chosen) for pos in orders)
            nodes = [dict(BASE["nodes"][0], id=x, depends_on=[b for a, b in chosen if a == x])
                     for x in ids]
            errors = validate(dict(BASE, nodes=nodes))
            self.assertEqual(not errors, valid, mask)
            if not valid:
                self.assertTrue(any("cycle" in e for e in errors))
            acyclic += valid
        self.assertEqual(acyclic, 543)


if __name__ == "__main__":
    unittest.main()
