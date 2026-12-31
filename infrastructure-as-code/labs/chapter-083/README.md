# Chapter 083 — Scanning and supply-chain evidence

Run `bash run-preflight.sh` with Bash and Python 3.10+. The 95 tests use fixed synthetic evidence. A separate optional `bash scan-marker.sh` runs Gitleaks with a temporary training rule. It expects one clean input and one deliberate detection.

The lab checks byte digests and record consistency at a fixed exercise time. It cannot authenticate builders, prove scan coverage or authorize deployments. Never substitute real secrets. Both CI examples run only the Python preflight.
