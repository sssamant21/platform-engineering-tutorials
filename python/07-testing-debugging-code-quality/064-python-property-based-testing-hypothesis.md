# Chapter 064 — Python Property-Based Testing and Hypothesis

## Check a property

```python
samples = ["", " A ", "a b"]
print(all(s.strip().strip() == s.strip() for s in samples))
```

Expected output is `True`.

This checks idempotence for three samples. Extend it to generated Unicode strings. ([1][doc-1])

## Generate examples for a rule

The opening example checked three strings. Now ask Hypothesis to try many strings. Cleaning a title twice should give the same result as cleaning it once. This property is called idempotence.

Save this block as `test_example.py`. Run `python -m pytest -q test_example.py` after the [one-time setup](reading-goal/README.md). ()

```python
from hypothesis import given, strategies as st

def clean(title):
    return " ".join(title.split())

@given(st.text())
def test_clean_twice(title):
    assert clean(clean(title)) == clean(title)

def test_known_title():
    assert clean("  Blue   Hills ") == "Blue Hills"
```

Expect two tests to pass. Try returning an empty string for every title. The property still holds, but the second test catches the lost words. Generated examples complement specific expected answers.

[Reference for this lesson](https://hypothesis.readthedocs.io/en/latest/quickstart.html) · [Reading goal project](reading-goal/README.md)

[Course directory](../README.md) · [Next example](../07-testing-debugging-code-quality/065-python-integration-testing-testcontainers.md)

Sources [2][doc-2] · Product documentation [3][doc-3]

## Optional engineering extension

**Part 07 — Testing, Debugging and Code Quality | Python 3.11+**

## Learning objectives
Use Hypothesis strategies to generate structured SRE/DBRE telemetry, assert invariants, inspect shrinking, test stateful models, fuzz malformed data, exercise floating-point boundaries, and add safe CI quality gates.

## Theory
Example tests check selected inputs; property tests express contracts across generated inputs. Use `@given` with `st.integers`, `st.floats`, `st.text`, `st.sampled_from`, `st.lists` and `@st.composite`. Constrain valid inputs by construction; use separate invalid-input strategies to check rejection. Hypothesis shrinks failing inputs into smaller counterexamples. Preserve important counterexamples using `@example` and regression tests. The example database is a convenience, not a CI reproducibility guarantee.

Core invariants: severity counts sum to total; reversing input preserves a sorted report; increasing a nonnegative metric cannot lower severity; valid records round-trip; malformed records fail closed. Use `math.nextafter` to test values immediately below floating-point boundaries. Test stateful upsert/remove operations with `RuleBasedStateMachine`, checking invariants after each transition. No randomized test should modify production infrastructure. ([5][doc-5], [6][doc-6])

Shrinking tries to simplify a failure. It does not guarantee the smallest possible input. `max_examples` is a budget for generated examples. Explicit `@example` cases run separately. The lab disables the per-example deadline, so give the whole job a timeout. The state machine checks the summary after operations on its own dictionary.

Sources [2][doc-2], [4][doc-4]

## SRE/DBRE architecture
```text
Hypothesis strategies -> synthetic PostgreSQL/Elasticsearch/Kafka telemetry
  -> strict parser -> severity classifier -> deterministic report
  -> generated invariants + stateful model + shrinking
  -> CI test gate -> incident runbook
```

| Engine | Metric | Warning | Critical |
|---|---|---:|---:|
| PostgreSQL | replication_lag seconds | 30 | 120 |
| Elasticsearch | search_latency milliseconds | 200 | 500 |
| Kafka | consumer_lag messages | 1000 | 10000 |

These are synthetic thresholds, not production SLO recommendations.

Sources [2][doc-2], [5][doc-5]

## Troubleshooting
- **Excessive filtering:** build valid composite records directly instead of discarding most examples.
- **Flaky failures:** isolate mutable state, remove wall-clock sleeps, pin dependencies and save regression examples.
- **Slow generation:** bound list sizes, cap examples and use an external CI job timeout.
- **Incorrect property:** compare the invariant against the contract, not merely the current implementation.
- **Floating-point surprises:** explicitly handle NaN, Infinity, negative values and exact threshold neighbors.
- **Stateful mismatch:** replay the minimized operation sequence against a verified reference model.

Sources [2][doc-2], [4][doc-4]

## Production runbooks
**Generated test regression:** preserve minimized input, block deployment, reproduce in isolated CI, fix code, add `@example` and rerun.

**Fuzz safety incident:** disconnect live clients, audit credentials and side effects, rerun against synthetic adapters.

**Coverage gap:** combine property tests with branch coverage and targeted negative cases. ([5][doc-5])

**Rollback:** restore last accepted release, rerun counterexamples and verify change approval.

Sources [4][doc-4]

## Hands-on lab
[Chapter 064 — Hypothesis SRE/DBRE Lab](labs/064-property-based-testing-hypothesis-sre-dbre-lab.md) includes executable Python, generated tests, a stateful model, incident simulations, runbooks and a 100-point acceptance rubric.

Sources [2][doc-2], [5][doc-5]

## Official references and further reading

Numbers in the text open the cited sources. Product links explain the tools used in examples. Sample data, thresholds and assessment rules are course choices.

1. Python 3.12 — [Built-in Types][doc-1]
2. Hypothesis — [Quickstart][doc-2]
3. pytest — [How to invoke pytest][doc-3]
4. Hypothesis — [API Reference][doc-4]
5. Hypothesis — [Stateful tests][doc-5]
6. Python 3.12 — [math — Mathematical functions][doc-6]

### Additional reading for the chapter and lab

7. Python 3.12 — [json — JSON encoder and decoder][doc-7]
8. Python 3.12 — [venv — Creation of virtual environments][doc-8]

[doc-1]: https://docs.python.org/3.12/library/stdtypes.html
[doc-2]: https://hypothesis.readthedocs.io/en/latest/quickstart.html
[doc-3]: https://docs.pytest.org/en/stable/how-to/usage.html
[doc-4]: https://hypothesis.readthedocs.io/en/latest/reference/api.html
[doc-5]: https://hypothesis.readthedocs.io/en/latest/stateful.html
[doc-6]: https://docs.python.org/3.12/library/math.html
[doc-7]: https://docs.python.org/3.12/library/json.html
[doc-8]: https://docs.python.org/3.12/library/venv.html

---

[Previous · 063](063-python-test-fixtures-parameterization-coverage-engineering.md) · [Part 7 directory](../README.md#part-7) · [Next · 065](065-python-integration-testing-testcontainers.md)
