import unittest, tempfile, subprocess, sys, shutil, json, itertools
from pathlib import Path
from drift_gate import ROOT, POLICY, read, validate, HEAD
from remediation import Case, STAGES
from risk_engine import compare, assess
from audit_chain import assess as verify, link


def sample(name):
    return read((ROOT / name).read_bytes())


SAFE = sample("safe.json")
OBS = sample("observed.json")
R = sample("risk-safe.json")
DB = OBS["database"]


class Integrated(unittest.TestCase):
    def test_schema(self):
        for n in (True, 1.0):
            self.assertTrue(validate(dict(SAFE, schema_version=n), POLICY))
            self.assertTrue(validate(SAFE, dict(POLICY, schema_version=n)))

    def test_unknown(self):
        self.assertTrue(validate(dict(SAFE, override=True), POLICY))
        self.assertTrue(validate(SAFE, dict(POLICY, max_critical_findings=False)))

    def test_duplicate(self):
        with self.assertRaises(ValueError):
            read(b'{"a":{"k":1,"k":2}}')

    def test_exit(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "bad"
            f.write_text('{"demo":"marker"')
            r = subprocess.run(
                [
                    sys.executable,
                    ROOT.parent / "drift_gate.py",
                    f,
                    ROOT.parent / "policy.json",
                ],
                capture_output=True,
            )
            self.assertEqual(r.returncode, 2)
            self.assertNotIn(b"marker", r.stdout + r.stderr)

    def test_ticket(self):
        self.assertTrue(validate(dict(SAFE, ticket="CHG-089-OTHER"), POLICY))

    def test_digest(self):
        self.assertTrue(
            validate(dict(SAFE, artifact_digest="sha256:" + "0" * 64), POLICY)
        )

    def test_files(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / "copy"
            shutil.copytree(ROOT, root)
            self.assertFalse(validate(SAFE, POLICY, root=root))
            for name in ("desired", "observed", "risk-safe", "audit"):
                f = root / (name + ".json")
                raw = f.read_bytes()
                f.unlink()
                self.assertTrue(validate(SAFE, POLICY, root=root))
                f.write_bytes(b"{}")
                self.assertTrue(validate(SAFE, POLICY, root=root))
                f.write_bytes(raw)
            f = root / "observed.json"
            for x in (
                dict(complete=False),
                dict(account="prod"),
                dict(database=dict(DB, audit=False)),
            ):
                f.write_text(json.dumps(dict(OBS, **x)))
                self.assertTrue(validate(SAFE, POLICY, root=root))

    def test_clock(self):
        for t in (None, True, -1, 997):
            self.assertTrue(validate(SAFE, POLICY, now=t))

    def test_age(self):
        for age in range(18):
            self.assertEqual(
                not validate(
                    dict(SAFE, observation_age_minutes=age), POLICY, now=998 + age
                ),
                age <= 15,
            )

    def test_changed(self):
        self.assertEqual(
            compare(DB, dict(DB, exposure="public", backup_days=0, audit=False)),
            ["audit", "backup_days", "exposure"],
        )

    def test_missing(self):
        for k in DB:
            x = DB.copy()
            x.pop(k)
            self.assertEqual(compare(DB, x), ["unknown scope"])

    def test_invalid(self):
        for x in (
            dict(owner="other"),
            dict(resource="prod"),
            dict(backup_days=True),
            dict(audit=1),
        ):
            self.assertEqual(compare(DB, dict(DB, **x)), ["unknown scope"])

    def test_extra(self):
        self.assertTrue(assess(dict(R, extra=True))[0])

    def test_scores(self):
        for env, exp, data, destructive, approved in itertools.product(
            ["dev", "staging", "production"],
            ["private", "internal", "public"],
            ["none", "limited", "regulated"],
            [False, True],
            [False, True],
        ):
            x = dict(
                environment=env,
                exposure=exp,
                data_impact=data,
                destructive=destructive,
                approved=approved,
            )
            errors, n = assess(x)
            self.assertFalse(errors)
            self.assertTrue(0 <= n <= 100)
            self.assertLessEqual(n, assess(dict(x, approved=False))[1])
            self.assertLessEqual(n, assess(dict(x, destructive=True))[1])

    def test_truncated(self):
        self.assertTrue(
            verify(sample("audit.json")[:1], expected_count=2, expected_head=HEAD)
        )

    def test_rebuilt(self):
        a = link(dict(event="new"), "GENESIS")
        b = link(sample("audit.json")[1]["payload"], a["digest"])
        self.assertTrue(verify([a, b], expected_count=2, expected_head=HEAD))

    def test_omitted(self):
        for i, s in enumerate(STAGES):
            c = Case()
            for step in STAGES[:i]:
                c.advance(step, True, True)
            with self.assertRaises(PermissionError):
                c.advance(s, independent_approval=True)
            self.assertTrue(c.quarantined)

    def test_lost_approval(self):
        c = Case()
        for s in STAGES[:3]:
            c.advance(s, True, True)
        with self.assertRaises(PermissionError):
            c.advance("remediating", True, False)

    def test_terminal(self):
        c = Case()
        for s in STAGES:
            c.advance(s, True, True)
        with self.assertRaises(ValueError):
            c.advance(None, True, True)
