# Chapter 086 — IaC testing

Run from this directory in Bash with Python 3.10+. The CI examples execute only the first command.

~~~bash
bash run-preflight.sh
bash run-native.sh terraform
bash run-native.sh tofu
bash mutation-check.sh
~~~

The first command runs 111 Python tests with synthetic evidence. The next two use Terraform 1.11.4 or OpenTofu 1.9.1 with OPA 1.23.3. Each runs four plan-only cases and the same 12 Rego tests, then evaluates a fresh plan. The final command expects the six-day denial test to fail against a temporarily weakened rule.

The module uses only terraform_data and creates no cloud resources. The fictional matrix counts are independent of actual test results. The matrix does not measure code coverage or certify live controls.
