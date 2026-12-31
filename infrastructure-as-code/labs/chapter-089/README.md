# Chapter 089 — Continuous compliance and drift

Use Bash and Python 3.10+. CI runs the Python preflight only. The two optional native exercises use Terraform 1.11.4 and OpenTofu 1.9.1.

~~~bash
bash run-preflight.sh
bash run-local.sh terraform
bash run-local.sh tofu
~~~

The local runner applies and destroys a built-in terraform_data record in temporary state. It changes a local input, checks output-only and normal plan differences, restores the input and verifies teardown. No remote provider is exercised.

The Python fixtures compare one synthetic database, validate observation age, check a two-event audit chain and simulate approval withdrawal. They do not authenticate identities, verify external signatures or remediate infrastructure.
