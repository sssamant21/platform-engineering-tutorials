import copy
import json
import unittest
from pathlib import Path
from graph_policy import validate

ROOT=Path(__file__).parent
GRAPH=json.loads((ROOT/"dependency-graph.json").read_text(encoding="utf-8"))
PLAN=json.loads((ROOT/"sample-plan.json").read_text(encoding="utf-8"))
POLICY=json.loads((ROOT/"dependency-policy.json").read_text(encoding="utf-8"))

class GraphTests(unittest.TestCase):
    def test_unexpected_invocation(self):
        self.assertTrue(validate(GRAPH, dict(PLAN, action_invocations=[{}]), POLICY))

    def test_empty_address_metadata(self):
        for key in ("previous_address", "module_address", "deposed"):
            p = copy.deepcopy(PLAN)
            p["resource_changes"][0][key] = ""
            self.assertTrue(validate(GRAPH, p, POLICY))

    def test_valid(self): self.assertEqual(validate(GRAPH,PLAN,POLICY),[])
    def test_cycle(self):
        g=copy.deepcopy(GRAPH);g["edges"].append({"before":"audit","after":"foundation"});self.assertTrue(any("cycle" in x for x in validate(g,PLAN,POLICY)))
    def test_missing_node(self):
        g=copy.deepcopy(GRAPH);g["nodes"].remove("audit");self.assertTrue(validate(g,PLAN,POLICY))
    def test_duplicate_node(self):
        g=copy.deepcopy(GRAPH);g["nodes"].append("audit");self.assertTrue(validate(g,PLAN,POLICY))
    def test_missing_required_edge(self):
        g=copy.deepcopy(GRAPH);g["edges"].pop();self.assertTrue(validate(g,PLAN,POLICY))
    def test_unknown_edge_node(self):
        g=copy.deepcopy(GRAPH);g["edges"].append({"before":"audit","after":"ghost"});self.assertTrue(validate(g,PLAN,POLICY))
    def test_self_edge(self):
        g=copy.deepcopy(GRAPH);g["edges"].append({"before":"audit","after":"audit"});self.assertTrue(validate(g,PLAN,POLICY))
    def test_duplicate_edge(self):
        g=copy.deepcopy(GRAPH);g["edges"].append(g["edges"][0]);self.assertTrue(validate(g,PLAN,POLICY))
    def test_bad_edge_shape(self):
        g=copy.deepcopy(GRAPH);g["edges"].append({"before":"audit"});self.assertTrue(validate(g,PLAN,POLICY))
    def test_node_cap(self):
        p=copy.deepcopy(POLICY);p["max_nodes"]=3;self.assertTrue(validate(GRAPH,PLAN,p))
    def test_delete(self):
        p=copy.deepcopy(PLAN);p["resource_changes"][0]["change"]["actions"]=["delete"];self.assertTrue(validate(GRAPH,p,POLICY))
    def test_replace(self):
        p=copy.deepcopy(PLAN);p["resource_changes"][0]["change"]["actions"]=["delete","create"];self.assertTrue(validate(GRAPH,p,POLICY))
    def test_invalid_actions(self):
        p=copy.deepcopy(PLAN);p["resource_changes"][0]["change"]["actions"]=[];self.assertTrue(validate(GRAPH,p,POLICY))
    def test_missing_changes(self): self.assertTrue(validate(GRAPH,{},POLICY))
    def test_unsafe_policy(self):
        p=copy.deepcopy(POLICY);p["deny_deletes"]=False;self.assertTrue(validate(GRAPH,PLAN,p))
    def test_invalid_schema(self): self.assertTrue(validate([],PLAN,POLICY))
    def test_invalid_policy(self):
        p=copy.deepcopy(POLICY);p["max_nodes"]=0;self.assertTrue(validate(GRAPH,PLAN,p))

    def test_forward_graphs(self):
        from itertools import combinations
        edges = list(combinations(GRAPH["nodes"], 2))
        for mask in range(1 << len(edges)):
            selected = [dict(before=a, after=b) for i, (a, b) in enumerate(edges) if mask & (1 << i)]
            graph = dict(GRAPH, edges=selected)
            self.assertEqual(not validate(graph, PLAN, POLICY), selected == GRAPH["edges"])

    def test_reverse_edges(self):
        from itertools import combinations
        for a, b in combinations(GRAPH["nodes"], 2):
            g = copy.deepcopy(GRAPH)
            g["edges"].append(dict(before=b, after=a))
            self.assertTrue(any("cycle" in e for e in validate(g, PLAN, POLICY)))

    def test_permutations(self):
        from itertools import permutations
        for order in permutations(PLAN["resource_changes"]):
            self.assertEqual(validate(GRAPH, dict(PLAN, resource_changes=list(order)), POLICY), [])

    def test_actions(self):
        for i in range(5):
            for actions in (["delete"], ["update"], ["no-op"], ["read"], ["forget"],
                            ["delete", "create"], ["create", "delete"], ["create", "create"], [], [None]):
                p = copy.deepcopy(PLAN)
                p["resource_changes"][i]["change"]["actions"] = actions
                self.assertTrue(validate(GRAPH, p, POLICY))

    def test_plan_metadata(self):
        for change in (dict(errored=True), dict(complete=False), dict(applyable=False),
                       dict(format_version="2.0"), dict(resource_changes=[]), dict(configuration=None)):
            self.assertTrue(validate(GRAPH, dict(PLAN, **change), POLICY))

    def test_missing_duplicate_address(self):
        rows = PLAN["resource_changes"]
        for i in range(5):
            for changed in (rows[:i]+rows[i+1:], rows+[rows[i]]):
                self.assertTrue(validate(GRAPH, dict(PLAN, resource_changes=changed), POLICY))

    def test_address_fields(self):
        for key in ("mode", "type", "name", "provider_name", "index", "previous_address", "address"):
            p = copy.deepcopy(PLAN)
            p["resource_changes"][0][key] = "wrong"
            self.assertTrue(validate(GRAPH, p, POLICY))

    def test_missing_configuration_links(self):
        for i in range(1, 5):
            p = copy.deepcopy(PLAN)
            item = p["configuration"]["root_module"]["resources"][i]
            if i == 4:
                item.pop("depends_on")
            else:
                item["expressions"]["input"]["references"] = []
            self.assertTrue(validate(GRAPH, p, POLICY))

    def test_extra_dependency(self):
        p = copy.deepcopy(PLAN)
        p["configuration"]["root_module"]["resources"][0]["depends_on"] = ["terraform_data.audit"]
        self.assertTrue(validate(GRAPH, p, POLICY))

    def test_wrong_edge_kind(self):
        p = copy.deepcopy(PLAN)
        item = p["configuration"]["root_module"]["resources"][-1]
        item["expressions"]["input"]["references"] += item.pop("depends_on")
        self.assertTrue(validate(GRAPH, p, POLICY))

    def test_duplicate_json(self):
        from graph_policy import unique
        with self.assertRaises(ValueError):
            json.loads('{"actions":[],"actions":["create"]}', object_pairs_hook=unique)

    def test_weakened_policy(self):
        self.assertTrue(validate(GRAPH, PLAN, dict(POLICY, required_edges=[])))


if __name__ == "__main__":
    unittest.main()
