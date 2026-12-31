# Chapter 082 — Policy as code

Run `bash run-preflight.sh` with Bash and Python 3.10+ in this directory. The Python suite tests a synthetic lab envelope with 19 controls and a staging preview. Its digest binds the example file to the envelope. Anyone who can edit both files can recompute that digest.

For local native checks install OPA v1 and Sentinel on PATH, then run the following commands.

~~~bash
opa check --strict examples/*.rego
opa test --fail-on-empty examples/*.rego
bash check-staging.sh examples/opa-input.json
python3 compare_engines.py
~~~

The comparison sends synthetic data to the Sentinel CLI as a process argument. Never supply secrets or real plans. The CI templates run Python preflight only. The comparison requires both CLIs and fails on missing executables, errors or undefined decisions.

The staging preview is a small teaching schema. Integrating a real plan requires a trusted adapter that validates completeness, unknowns, version and target. No credentials, live enforcement, production approval or infrastructure mutations are involved.
