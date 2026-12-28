"""Offline checks for reviewed tutorial sources. Run with Python 3.10+ and PyYAML.

Run only in a disposable workspace after reviewing the Chapter 105 code.
This executes that chapter's Python example. No Kubernetes credentials are needed.
"""
from pathlib import Path
from itertools import product
from types import MappingProxyType
import re
import sqlite3
import yaml

if not __debug__:
    raise RuntimeError("Run without Python optimization so assertions are enabled")

root = Path(__file__).resolve().parent / "chapters"
docs = {}
for n in range(101, 106):
    path, = root.glob(f"{n}-*.md")
    docs[n] = path.read_text(encoding="utf-8")


def blocks(n, language):
    return re.findall(r"^```" + language + r"\n(.*?)^```$", docs[n], re.M | re.S)


def manifests(n):
    return [obj for block in blocks(n, "yaml") for obj in yaml.safe_load_all(block)]


namespace, role, binding, deploy, service, budget = manifests(101)
assert namespace["metadata"]["labels"]["pod-security.kubernetes.io/enforce"] == "restricted"
assert all(obj["metadata"]["namespace"] == namespace["metadata"]["name"]
           for obj in (role, binding, deploy, service, budget))
assert role["rules"] == [{"apiGroups": [""], "resources": ["pods"], "verbs": ["list"]}]
assert binding["roleRef"]["name"] == role["metadata"]["name"]
assert binding["subjects"][0]["name"] == "ch101-reader"
spec = deploy["spec"]
labels = spec["template"]["metadata"]["labels"]
assert labels == spec["selector"]["matchLabels"] == service["spec"]["selector"]
assert labels == budget["spec"]["selector"]["matchLabels"]
assert spec["replicas"] == 3 and budget["spec"]["minAvailable"] == 2
assert spec["strategy"]["rollingUpdate"] == {"maxUnavailable": 0, "maxSurge": 1}
pod = spec["template"]["spec"]
spread = pod["topologySpreadConstraints"]
assert {s["topologyKey"] for s in spread} == {"topology.kubernetes.io/zone", "kubernetes.io/hostname"}
assert all(s["maxSkew"] == 1 and s["whenUnsatisfiable"] == "DoNotSchedule"
           and s["labelSelector"]["matchLabels"] == labels for s in spread)
container = pod["containers"][0]
assert service["spec"]["ports"][0]["targetPort"] == 8080
assert all(container[p]["httpGet"]["port"] == 8080 for p in ["startupProbe", "readinessProbe"])
assert "-p 8080" in container["command"][-1]
assert "12 CPU and 48 GiB" in docs[101] and "2 CPU and 8 GiB" in docs[101]
assert "36 failures" in docs[101] and "A 37th fails" in docs[104]
assert (4 * 3 - 10, 4 * 12 - 40) == (2, 8)
assert 20 * 30 * 60 == 36000
for failures, expected in [(36, True), (37, False), (42, False)]:
    assert ((36000 - failures) * 1000 >= 999 * 36000) == expected

cluster, = manifests(102)
dbspec = cluster["spec"]
assert dbspec["instances"] == 3 and dbspec["storage"]["size"] == "20Gi"
assert dbspec["affinity"]["podAntiAffinityType"] == "required"
assert dbspec["affinity"]["topologyKey"] == "topology.kubernetes.io/zone"
fault, policy, claim = manifests(103)
canary, = manifests(104)
assert fault["spec"]["nodeSelector"] == {"lab.example.com/ch103": "absent"}
assert claim["spec"]["storageClassName"] == "ch103-deliberately-missing"
assert canary["spec"]["nodeSelector"] == {"lab.example.com/pool": "ch104-canary"}
assert canary["spec"]["activeDeadlineSeconds"] == 300
assert policy["spec"]["podSelector"]["matchLabels"] == {"exercise": "ch103-http"}
rule, = policy["spec"]["ingress"]
assert rule["from"] == [{"podSelector": {"matchLabels": {"exercise": "ch103-allowed"}}}]
assert rule["ports"] == [{"protocol": "TCP", "port": 8080}]
print("11 manifest objects, capacity and HTTP threshold checks passed")

# SQLite models only the common relational operations. No WAL or PostgreSQL emulation.
src = sqlite3.connect(":memory:", isolation_level=None)
src.execute("ATTACH ':memory:' AS ha102")
snap = sqlite3.connect(":memory:")
sql = blocks(102, "sql")
seed = next(b for b in sql if "CREATE SCHEMA" in b)
src.executescript(seed[seed.index("CREATE TABLE"):seed.index("INSERT INTO ha102.sample")])
src.executemany("INSERT INTO ha102.sample VALUES (?,?)", [(i, f"record-{i}") for i in range(1,1001)])
src.executescript(seed[seed.index("INSERT INTO ha102.markers"):seed.index("COMMIT")])
check = next(b for b in sql if "AS rows_seen" in b).split(";")[0]
assert src.execute(check).fetchone() == (1000, 1, 1000, 0, 500500)
retry = next(b for b in sql if "ON CONFLICT" in b)
insert, read = retry[retry.index("INSERT INTO"):retry.index("COMMIT")].strip().rstrip(";").split(";")
for value, expected in [("sample request", 1), ("sample request", 1), ("changed", 0)]:
    src.execute(insert.replace("sample request", value))
    assert src.execute(read.replace("sample request", value)).fetchone() == ("sample request", expected)
src.execute(next(b for b in sql if "before-target" in b))
src.backup(snap, name="ha102")
src.execute(next(b for b in sql if "after-target" in b).split(";")[0])
assert set(snap.execute("SELECT request_id FROM markers")) == {("seed",), ("retry-001",), ("before-target",)}
assert snap.execute("PRAGMA integrity_check").fetchone() == ("ok",)
for n, marker in [(103, "ch103-run01"), (104, "ch104-wave01")]:
    statement = next(b for b in blocks(n, "sql") if "INSERT INTO ha102.markers" in b)
    src.execute(statement[statement.index("INSERT INTO"):].split(";")[0])
    assert src.execute("SELECT count(*) FROM ha102.markers WHERE request_id=?", (marker,)).fetchone() == (1,)
assert src.execute("SELECT count(*) FROM ha102.markers").fetchone() == (6,)
wave_check = next(b for b in blocks(104, "sql") if "AS rows_seen" in b)
marker_query, sample_query, _ = wave_check.split(";")
assert src.execute(marker_query).fetchall() == [("ch104-wave01", "canary verified")]
assert src.execute(sample_query).fetchone() == (1000, 1, 1000, 500500, 0)
src.execute("SAVEPOINT range_test")
for old, new in [(1, -1), (1000, 1002)]:
    src.execute("UPDATE ha102.sample SET id=?, payload=? WHERE id=?", (new, f"record-{new}", old))
assert src.execute(sample_query).fetchone() == (1000, -1, 1002, 500500, 0)
src.execute("ROLLBACK TO range_test")
src.execute("RELEASE range_test")
src.execute("UPDATE ha102.sample SET payload='wrong' WHERE id=500")
assert src.execute(check).fetchone()[3] == 1
src.close()
snap.close()
print("SQLite data model, conflict, snapshot boundary, markers and corruption detection passed")

# Compare an independent translation of the bounds with pairwise checks.
for expression in ("function Test-Ch104Skew", "$_ -gt $lo", "$_ -lt ($hi - 3)",
                   "$hi - $lo -gt 1", "$Client -lt ($hi - 1)", "$Client -gt ($lo + 1)"):
    assert expression in docs[104], expression
count = 0
for lo, hi, worker, client in product(range(25, 38), repeat=4):
    if hi < lo:
        continue
    bounds = hi-lo <= 1 and hi-1 <= client <= lo+1 and hi-3 <= worker <= lo
    pairwise = abs(hi-lo) <= 1 and all(0 <= api-worker <= 3 and abs(client-api) <= 1 for api in (lo, hi))
    assert bounds == pairwise
    count += 1
print(count, "version combinations passed in the Python model")

example, = blocks(105, "python")
scope = {}
exec(compile(example.split("\nprint(assess(")[0], "chapter105", "exec"), scope)
maxima = scope["MAXIMA"]
assess = scope["assess"]
assert maxima == tuple(map(int, re.findall(r"^## .*Exercise \d+ .*?\((\d+) points\)", docs[105], re.M)))
assert len(maxima) == 16 and sum(maxima) == 100
for total in range(101):
    marks = []
    for limit in maxima:
        marks.append(min(limit, total-sum(marks)))
    for safety, reviewed, ready, enough in product(("pass", "fail", "pending"), [False, True], [False, True], [False, True]):
        oral = [1,2,3,4,5 if enough else 4]
        if safety == "fail":
            expected = "Critical failure", None
        elif safety == "pending" or not reviewed or not enough:
            expected = "Not assessed", None
        elif total < 70:
            expected = "Not yet passed", total
        elif total < 80 or not ready:
            expected = "Conditional reassessment", total
        else:
            expected = "Pass", total
        assert assess(marks, safety=safety, reviewed=reviewed, ready=ready, oral=oral) == expected
options = dict(safety="pass", reviewed=True, ready=True, oral=range(1, 6))
for i, maximum in enumerate(maxima):
    marks = list(maxima)
    marks[i] = None
    assert assess(marks, **options) == ("Not assessed", None)
    for invalid in (-1, maximum+1, True, 1.5):
        marks[i] = invalid
        try:
            assess(marks, **options)
        except ValueError:
            continue
        raise AssertionError((i, invalid))
print("2424 scoring decisions, 16 missing marks and 64 invalid marks passed")

# Cross-check the published item weights and the domain table independently.
exercises = re.split(r"^## \d+\. Exercise \d+ .*?$", docs[105], flags=re.M)[1:]
assert len(exercises) == len(maxima)
for body, maximum in zip(exercises, maxima):
    points = re.findall(r"^- \*\*(\d+) points?\*\*", body.split("\n## ")[0], re.M)
    assert sum(map(int, points)) == maximum
domains = re.findall(r"^\| [^|]+ \| (\d\d(?:, \d\d)*) \| (\d+) \|$", docs[105], re.M)
assert len(domains) == 9
covered = []
for ids, weight in domains:
    numbers = list(map(int, ids.split(", ")))
    assert sum(maxima[n-1] for n in numbers) == int(weight)
    covered.extend(numbers)
assert sorted(covered) == list(range(1, 17))

for invalid_oral in (MappingProxyType(dict.fromkeys(range(1, 6))), bytearray(range(1, 6)),
                     memoryview(bytes(range(1, 6))), 5, [1, 2, 3, 4, True],
                     [1, 2, 3, 4, 13], [0, 1, 2, 3, 4], "12345"):
    try:
        assess(maxima, **dict(options, oral=invalid_oral))
    except ValueError:
        continue
    raise AssertionError(invalid_oral)
assert assess(maxima, **dict(options, oral=iter(range(1, 6)))) == ("Pass", 100)
assert assess(maxima, **dict(options, oral=None)) == ("Not assessed", None)
print("16 item totals, 9 domain weights and 10 oral input cases passed")
