# Chapter 087 — Local integration testing

Run the Python 3.10+ preflight from this directory in Bash. Both CI examples run only that first command. The native exercises require the appropriate executables on PATH.

~~~bash
bash run-preflight.sh
(cd native && go test -mod=readonly -count=1 -timeout 3m -v .)
bash check-failure.sh
bash run-molecule.sh
~~~

Local versions tested include Go 1.23.8, Terratest 0.48.2, Terraform 1.11.4, OpenTofu 1.9.1, Molecule 25.4.0 and ansible-core 2.18.6. Go can download dependencies. Use a disposable worker without cloud credentials.

Terratest applies and destroys only terraform_data in fresh local directories. The forced failure wrapper checks two explicit ownership failures and subsequent teardown. Molecule writes a temporary local marker and checks the second converge and file permissions.

The synthetic Python reports model a separate exercise. Live inventory, IAM, Kubernetes, GitOps, billing and database restore require independent staging evidence.
