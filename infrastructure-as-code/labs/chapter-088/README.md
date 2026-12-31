# Chapter 088 — Compliance evidence

Run `bash run-preflight.sh` with Bash and Python 3.10+. Both CI examples execute this local suite.

The synthetic package contains eight internal mappings, seven PASS records and one EXCEPTION. The evaluator checks the release digest, mappings, exception lifetime, collection age, entry count and final digest. Its pinned checkpoint is stored alongside the verifier. Protect both independently in a real system.

The exercise does not verify signatures, cloud enforcement, restore operations or quarterly coverage. A valid package leaves IAC-004 under exception and grants no deployment authority.
