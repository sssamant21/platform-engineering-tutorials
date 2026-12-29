# Chapter 068 — Python Static Analysis, Linting and Code Quality Automation

## Inspect syntax

```python
import ast
tree = ast.parse("total = 1 + 2")
print(type(tree.body[0]).__name__)
```

Expected output is `Assign`.

Parsing checks syntax without executing the program. Try an undefined variable.

An Assign node represents an assignment in the abstract syntax tree. ([1][doc-1])

## Separate style, types and behavior

A program can be formatted consistently, have valid types and still use the wrong comparison. Give each tool a question it can answer.

Save this block as `test_example.py`. Run `python -m pytest -q test_example.py` after the [one-time setup](reading-goal/README.md). ()

```python
def reached(count: int, target: int) -> bool:
    return count >= target


def test_equal() -> None:
    assert reached(2, 2)
```

Run `python -m pip install ruff mypy` in the practice environment. Try `ruff check test_example.py` for lint rules, `ruff format --check test_example.py` for formatting and `python -m mypy --strict test_example.py` for types. Change `>=` to `>`. The tools can still pass. Run pytest to catch the change in behavior.

Mypy provides a strict checking mode. ([2][doc-2]) Ruff check runs lint rules. ([3][doc-3])

Ruff format supports checking formatting without writing changes. ([4][doc-4]) pip install can read a requirements file. ([5][doc-5])

[Reference for this lesson](https://docs.astral.sh/ruff/formatter/) · [Reading goal project](reading-goal/README.md)

[Course directory](../README.md) · [Next example](../07-testing-debugging-code-quality/069-python-security-testing-dependency-auditing.md)

## Optional engineering extension

**Part 07 — Testing, Debugging and Code Quality | Python 3.11+**

## Outcomes
Build layered SRE/DBRE quality gates with Ruff lint/format, mypy strict typing, security linting, pre-commit hooks, runtime regression tests and trusted CI. Distinguish static guarantees from runtime validation.

## Architecture
```text
developer -> pre-commit -> Ruff check + format --check
  -> mypy --strict -> unittest -> security/dependency scans
  -> trusted CI -> review/branch protection -> production change gate
```

Pre-commit runs configured hooks on files. ([6][doc-6])

## Theory
**Ruff:** Fast linting and formatting. Select `E4,E7,E9,F,I,B,UP,SIM,S` to cover syntax, imports, common bug patterns, modernization and security heuristics. `ruff check --fix` may edit files; review the diff. `ruff format --check` is non-mutating. Ruff security rules do not replace security testing or dependency auditing.

**mypy:** Static analysis checks annotated contracts. Use `TypedDict` for wire schemas, `@dataclass(frozen=True)` to block ordinary field assignment after validation, `StrEnum` for constrained values, `Mapping` for read-only policy data, and `Final` for constants. `mypy --strict` detects missing annotations and type mismatches but cannot prove external input safety. Reject booleans as metrics, NaN, Infinity, negative values, invalid units and unknown engines at runtime.

**Formatting:** Separate formatting from linting and testing. Run `ruff format` locally and `ruff format --check` in CI. Enable import sorting with Ruff's `I` rules.

**Security lint:** Review unsafe subprocess calls, hardcoded credentials, dynamic evaluation, insecure deserialization and unsafe filesystem access. Pair heuristics with secrets scanning, SCA, threat modeling, safe parameterized SQL and runtime tests. Suppress narrowly with a reason, owner and expiration.

**Pre-commit:** Pin reviewed hook versions (prefer immutable commit SHAs), install locally and run `pre-commit run --all-files`. Hooks can be skipped, so branch protection and CI must enforce policy independently.

**CI:** Split independent gates for actionable feedback; use restricted token permissions, approved dependencies, action SHA pins, no production credentials and isolated runners. Do not execute untrusted PR code with privileged secrets.

`Mapping` exposes a read-only interface to the type checker. `Final` discourages rebinding. Neither freezes a dictionary. `ast.parse` can build a tree for code that later fails compilation or execution. Try `return 1` at module level.

Type annotations alone do not enforce argument types at runtime. ([7][doc-7]) The dataclass decorator identifies fields through variable annotations. ([8][doc-8])

Successfully parsing a syntax tree does not guarantee successful compilation. ([1][doc-1])

## SRE/DBRE scenarios
1. PostgreSQL replication-lag collector accepts boolean `True`: static type annotation is insufficient; reject at runtime.
2. Elasticsearch latency units change from milliseconds to seconds: schema and tests must reject drift.
3. Kafka lag collector admits NaN: prevent corrupt alert calculations.
4. A subprocess helper introduces `shell=True`: review security finding and remove dangerous behavior.
5. A developer bypasses pre-commit: protected CI must fail closed.
6. A library upgrade changes typing stubs: pin versions, review compatibility and rerun gates.
7. Toolchain drift produces local/CI disagreement: align interpreter and lockfile.

Kafka exposes consumer lag metrics for monitoring. ([9][doc-9]) PostgreSQL reports backend state and waits through pg_stat_activity. ([10][doc-10])

Additional replicas may increase search throughput depending on available resources. ([11][doc-11])

## Troubleshooting
| Symptom | Likely cause | Resolution |
|---|---|---|
| Ruff F401 | Unused import | Remove it or review safe fix |
| Ruff I001 | Import ordering | Apply Ruff import sorting |
| Format gate fails | Inconsistent formatting | Run formatter and review diff |
| mypy strict fails | Missing annotations/unsafe Any | Add explicit types and narrowing |
| Security rule fires | Potential unsafe operation | Review exploitability, remediate |
| Pre-commit fails install | Network/version drift | Use approved mirror and pin |
| CI differs from laptop | Python/tool drift | Use same lockfile and versions |
| Tests pass but typing fails | Contract drift | Repair interface and regression tests |

## Runbooks
**Quality gate failure:** capture exact tool versions and sanitized output, isolate change, repair and rerun all checks.

**Security finding:** block promotion, triage exploitability, remove dangerous behavior, add regression tests and obtain security approval.

**Supply-chain issue:** quarantine compromised dependencies, restore approved pins, rotate credentials if exposed and rebuild trusted artifacts.

**Rollback:** restore last approved revision, rerun lint/type/test/security gates, validate service SLOs and record change approval.

## Hands-on lab
[Chapter 068 — Static Analysis and Code Quality SRE/DBRE Lab](labs/068-static-analysis-linting-code-quality-sre-dbre-lab.md) provides executable code, test suite, Ruff/mypy/pre-commit/CI configuration, failure injection and a 100-point assessment.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [ast — Abstract Syntax Trees][doc-1]
2. mypy — [The mypy command line][doc-2]
3. Astral — [The Ruff Linter][doc-3]
4. Astral — [The Ruff Formatter][doc-4]
5. pip — [pip install - pip documentation v26.3.1][doc-5]
6. pre-commit — [pre-commit][doc-6]
7. Python 3.12 — [typing — Support for type hints][doc-7]
8. Python 3.12 — [dataclasses — Data Classes][doc-8]
9. Apache Kafka 4.1 — [Monitoring][doc-9]
10. PostgreSQL current — [The Cumulative Statistics System][doc-10]
11. Elastic — [Tune Elasticsearch for search speed][doc-11]

### Additional reading for the chapter and lab

12. pytest — [How to invoke pytest][doc-12]
13. GitHub — [Workflow syntax for GitHub Actions - GitHub Docs][doc-13]
14. Python 3.12 — [enum — Support for enumerations][doc-14]
15. GitHub — [Secure use reference - GitHub Docs][doc-15]
16. Python 3.12 — [unittest — Unit testing framework][doc-16]
17. Python 3.12 — [math — Mathematical functions][doc-17]
18. Astral — [Integrations][doc-18]

[doc-1]: https://docs.python.org/3.12/library/ast.html
[doc-2]: https://mypy.readthedocs.io/en/stable/command_line.html
[doc-3]: https://docs.astral.sh/ruff/linter/
[doc-4]: https://docs.astral.sh/ruff/formatter/
[doc-5]: https://pip.pypa.io/en/stable/cli/pip_install/
[doc-6]: https://pre-commit.com/
[doc-7]: https://docs.python.org/3.12/library/typing.html
[doc-8]: https://docs.python.org/3.12/library/dataclasses.html
[doc-9]: https://kafka.apache.org/41/operations/monitoring/
[doc-10]: https://www.postgresql.org/docs/current/monitoring-stats.html
[doc-11]: https://www.elastic.co/docs/deploy-manage/production-guidance/optimize-performance/search-speed
[doc-12]: https://docs.pytest.org/en/stable/how-to/usage.html
[doc-13]: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax
[doc-14]: https://docs.python.org/3.12/library/enum.html
[doc-15]: https://docs.github.com/en/actions/reference/security/secure-use
[doc-16]: https://docs.python.org/3.12/library/unittest.html
[doc-17]: https://docs.python.org/3.12/library/math.html
[doc-18]: https://docs.astral.sh/ruff/integrations/

---

[Previous · 067](067-python-logging-structured-diagnostics-observability-testing.md) · [Part 7 directory](../README.md#part-7) · [Next · 069](069-python-security-testing-dependency-auditing.md)
