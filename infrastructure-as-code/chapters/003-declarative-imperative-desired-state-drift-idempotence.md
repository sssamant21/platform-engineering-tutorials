# Chapter 003 — Declarative vs Imperative IaC, Desired State, Drift and Idempotence

[← 002](002-iac-tooling-landscape-selection-criteria.md) · [Part 01](../README.md#part-01) · [Contents](../README.md) · [Lab 003](../labs/chapter-003/) · [004 →](004-iac-lifecycle-git-workflows-change-management.md)

**Part 01:** Fundamentals and Architecture | **Audience:** DevOps, SRE, DBRE and Platform Engineers | **Level:** Beginner → Production Operations | **Cloud cost:** $0

## Learning objectives
- Compare declarative desired-state systems with imperative workflows.
- Explain convergence, idempotence, state, refresh, drift and controller ownership.
- Execute Terraform/OpenTofu and Ansible local labs safely.
- Write automated tests for a Python reconciliation loop.
- Diagnose and recover from drift without damaging production infrastructure.

## 1. Theory: desired vs actual state
**Desired state** combines configuration with effective inputs. **Actual state** is what exists. **Observed state** is what a provider or runtime reports and may lag reality. Terraform state records bindings and last-known attributes. It can become stale.

**Drift** in this exercise means an external change to a managed property while intent stays the same. A plan can also show a deliberate input change, provider normalization or a change in configuration. A diff alone cannot identify the cause. Terraform checks on each normal plan. A continuously running controller may reconcile between operator actions.

**Declarative:** describe the end state and let an engine derive operations (Terraform, OpenTofu, Kubernetes manifests). **Imperative:** specify ordered steps (shell scripts, procedural API calls). Many real systems combine both: Ansible playbooks are ordered, but modules often enforce declarative resource properties.

**Idempotence:** running the same operation repeatedly produces the same effective result, without further changes to the managed property, assuming unchanged inputs and environment. It does not guarantee safety or correctness. **Convergence:** repeated reconciliation approaches the intended state. **Eventual consistency:** APIs may take time to reflect changes. **Drift detection:** observation, comparison and classification. **Drift remediation:** reviewed change to desired code or actual infrastructure.

## 2. Architecture
```text
                   Git / approved desired state
                               |
                         PR / CI checks
                               |
                  plan / diff / policy gates
                               |
                       approval boundary
                               |
            +------------------+------------------+
            |                                     |
     Terraform / OpenTofu                   Ansible modules
      state + provider reads                ordered task execution
            |                                     |
       cloud API resources                 host configuration
            +------------------+------------------+
                               |
                   observe / audit / monitor
                               |
                    drift triage + incident
                               |
                 code update OR safe remediation
```
Avoid competing reconcilers owning the same resource. For production, use versioned encrypted remote state, locking, least-privilege short-lived CI identity, policy checks, and change approvals. Never apply an unreviewed drift plan to a database or shared network.

## 3. Comparison and operational tradeoffs
| Dimension | Declarative | Imperative |
|---|---|---|
| Main input | Target state | Ordered operations |
| Typical diff | Plan or preview | Dry run / task output (tool dependent) |
| Repeatability | Engine seeks convergence | Author must ensure safe retries |
| Drift | Often first-class diff | Requires checks / desired-state modules |
| Failure recovery | Reconcile state + actual | Resume/retry with compensating steps |
| Main risk | Destructive inferred action | Partial execution / non-idempotent steps |

Example: `mkdir -p /tmp/example` is an idempotent imperative command; `mkdir /tmp/example` may fail on rerun. Terraform can be declarative yet propose destructive replacements. Do not equate declarative with automatically safe.

## 4. Lab prerequisites
From the repository root, enter `infrastructure-as-code/labs/chapter-003` in a fresh disposable checkout. Use Bash on Linux, macOS or WSL2. Check `python3 --version` (3.9+), `ansible-playbook --version` for Lab B, and either `terraform version` (1.5+) or `tofu version` for Lab A. Use one compatible engine per fresh state directory. No cloud credentials are required. Run commands individually and stop on unexpected results.

## 5. Lab A — Terraform desired state and idempotence
Use the supplied `labs/chapter-003/main.tf`:
```hcl
terraform {
  required_version = ">= 1.5.0"
}

variable "environment" {
  type    = string
  default = "lab"
  validation {
    condition     = contains(["lab", "staging"], var.environment)
    error_message = "Only lab and staging are allowed."
  }
}

resource "terraform_data" "desired" {
  input = {
    environment = var.environment
    owner       = "sre-platform"
  }
}

output "observed" {
  value = terraform_data.desired.output
}
```
Commands (run from `labs/chapter-003`):
```bash
terraform init
terraform fmt -check
terraform validate
terraform plan -out=lab.tfplan
terraform show lab.tfplan
```

Expect one create for `terraform_data.desired` and no destroys. Stop on any other action. Applying the saved plan runs immediately without another approval prompt. Only after review, run the next block.

```bash
terraform apply lab.tfplan
terraform output -json
terraform plan -detailed-exitcode
```
Check `echo $?` immediately in Bash. The second plan should exit **0** (no changes). `-detailed-exitcode`: 0 no changes, 2 changes, 1 error. PowerShell: inspect `$LASTEXITCODE` immediately. Use `tofu` instead of `terraform` consistently if using OpenTofu; verify version compatibility.

### Controlled desired-state change
```bash
terraform plan -var='environment=staging' -out=staging.tfplan
terraform show staging.tfplan
```

Expect one in-place update of `terraform_data.desired` and no destroys. Stop on any other action. Applying the saved plan runs immediately without another approval prompt. Only after review, run the next block.

```bash
terraform apply staging.tfplan
terraform output
terraform plan -var='environment=staging' -detailed-exitcode
```
The output named `observed` comes from local state. It does not query an external service. Expect a proposed update to the local `terraform_data` input, then an idempotent no-change plan with the same variable. The action shape is engine-dependent; always inspect the actual plan. Reverting the input to `lab` proposes a change, illustrating that Git rollback is not an automatic runtime undo.

Compare the two inputs without applying anything.

```bash
terraform plan -detailed-exitcode
```

Expect 2 because the default is `lab` again. This demonstrates changed intent. The next two labs demonstrate external drift.

### Input guard
```bash
terraform plan -var='environment=production'
```
Expected: validation error. Do not apply. Finish with the staging input. Approve only removal of the one lab resource.
```bash
terraform destroy -var='environment=staging'
terraform state list
```
Expected: no managed resources listed. Remove both saved plans. Protect the local state file even in a lab; production state may include secrets.

## 6. Lab B — Ansible convergence
Use the supplied inventory and playbook as a regular user in one Bash session. Create a private directory first so the copy module can preview the file. Stop if setup fails.

```bash
IAC_LAB_DIR=$(mktemp -d /tmp/iac-chapter-003.XXXXXXXX) && export IAC_LAB_DIR
ansible-playbook -i inventory.ini playbook.yml --syntax-check
ansible-playbook -i inventory.ini playbook.yml --check --diff
```

Confirm only localhost and the new file are targeted. Use diff only with synthetic data.

```bash
ansible-playbook -i inventory.ini playbook.yml
ansible-playbook -i inventory.ini playbook.yml
cat "$IAC_LAB_DIR/desired.txt"
```

Expect one changed task, then zero. Record the original content. Simulate an external change and preview the repair.

```bash
printf 'owner=manual-edit\n' > "${IAC_LAB_DIR:?}/desired.txt"
ansible-playbook -i inventory.ini playbook.yml --check --diff
cat "$IAC_LAB_DIR/desired.txt"
```

Confirm that the preview reports a change and that the file still contains `owner=manual-edit`. If the preview failed, stop and examine the task error before attempting repair. After review, repair and check convergence.

```bash
ansible-playbook -i inventory.ini playbook.yml
ansible-playbook -i inventory.ini playbook.yml
cat "$IAC_LAB_DIR/desired.txt"
```

Confirm original content, no failures and final `changed=0`. Clean up only the generated file and empty directory.

```bash
if [[ ${IAC_LAB_DIR:-} =~ ^/tmp/iac-chapter-003[.][A-Za-z0-9]{8}$ ]]; then
  rm -- "$IAC_LAB_DIR/desired.txt" && rmdir -- "$IAC_LAB_DIR" && unset IAC_LAB_DIR
fi
```

## 7. Lab C — Python drift detection and safe reconciliation

Run the tests from the lab directory. The script compares file bytes only. It accepts one relative target in the current directory and rejects linked targets. Use a trusted, private workspace with no concurrent writers. The checks are guardrails for this exercise, not a security boundary.

```bash
python3 -m unittest -v test_reconcile.py
script="$PWD/reconcile.py"
work=$(mktemp -d)
```

Run this Bash example after setup succeeds. The subshell returns you to the lab directory. The helper checks each exit status, including expected differences. A mismatch stops the exercise.

```bash
(
  set -eu
  cd "${work:?}"
  target=iac-chapter-003-python/desired.txt
  expect_status() {
    local expected=$1 actual=0
    shift
    python3 "$script" --path "$target" "$@" || actual=$?
    if [[ $actual != "$expected" ]]; then
      printf 'Expected %s, got %s\n' "$expected" "$actual" >&2
      return 1
    fi
  }
  expect_status 2
  test ! -e "$target"
  expect_status 0 --apply
  expect_status 0
  printf 'owner=console-hotfix\n' > "$target"
  expect_status 2
  grep -Fx 'owner=console-hotfix' "$target"
  expect_status 0 --apply
  expect_status 0
  rm -- "$target"
  rmdir iac-chapter-003-python
)
rmdir "${work:?}"
```

These are the Python helper’s own exit codes. Its parser overrides the [default argparse error status](https://docs.python.org/3/library/argparse.html). Exit 0 means in sync or successfully repaired. Exit 2 means a missing or changed file in check mode. Exit 1 indicates a usage, path or I/O error. The simulation preauthorizes repair of this disposable file only.

## 8. Automated validation matrix
| Check | Command | Expected |
|---|---|---|
| Terraform syntax | `terraform validate` | exit 0 |
| Terraform idempotence | `terraform plan -detailed-exitcode` with the same inputs as apply | exit 0 |
| Terraform guard | plan with `environment=production` | nonzero |
| Ansible idempotence | second real playbook run | `changed=0` |
| Ansible drift correction | modify lab file then rerun | restored expected text |
| Python tests | `python3 -m unittest -v test_reconcile.py` | all pass |
| Python dry-run | check missing or changed lab file | exit 2, no writes |
| Python apply | `--apply` | exit 0, desired content |

## 9. Production SRE / DBRE incidents
**Case A — RDS instance class manually resized:** Cloud audit records show emergency scaling. Do not immediately revert with Terraform. Assess DB load, failover and maintenance impact; approve either code update to new size or scheduled restoration. Verify backups and SLOs.

**Case B — Elasticsearch disk class drift:** Operator increases IOPS outside Git during an incident. Capture Azure/AWS volume metrics, identify intended disk baseline, update code through PR if permanent, and prevent an automated apply from undoing emergency remediation.

**Case C — EKS security group conflict:** Terraform and a Kubernetes controller manage the same ingress rule. Stop repeated apply/reconcile loops; identify authoritative owner and migrate ownership before cleanup.

**Case D — Terraform state lock:** A runner terminates mid-apply. Confirm no live writer, inspect backend lease, state version and resource reality. Only consider force-unlock for your own stale lock after automatic release fails, with the backend, workspace and lock ID verified; never delete state as a quick fix.

**Case E — Ansible repeated restart:** A task using shell always reports changed and restarts Redis on every run. Replace with an idempotent module and notify handler only when config actually changes; test canary and availability.

**Case F — Drift scan with destructive plan:** A subnet or DB replacement appears in a plan. Block auto-apply, assess dependencies and data loss, inspect state addresses and provider schema, and open a change request.

## 10. Operational runbooks
### Drift detection
1. Confirm the workspace, revision, inputs and identity. Compare `terraform plan -refresh-only` (proposed state and output updates based on provider reads) with a normal plan (actions to converge on configuration). Neither plan applies changes. Applying a refresh-only plan updates state and outputs without changing the configuration, so the next normal plan can still propose reversal. Preserve locking and store a sanitized summary.
2. Classify drift: authorized emergency, unauthorized change, provider normalization, stale state, or tool ownership conflict.
3. Assess blast radius, data persistence, service SLOs and rollback/restore options.
4. Open PR/change ticket; obtain approval before reconciliation.
5. Apply in maintenance window if disruptive; verify service and audit trail.

### Failed reconciliation
1. Stop concurrent runs and preserve sanitized logs.
2. Confirm provider API and backend/state health.
3. Inspect actual resource state; distinguish partial apply from stale reads.
4. Regenerate plan with current inputs; do not reuse outdated plans.
5. Repair under approval; test application health and document RCA/COA.

### Rollback and recovery
Git revert changes desired configuration, not historical physical state. Re-plan; validate delete/replace actions. For databases, use PITR/backups and application consistency checks when necessary. Document RPO/RTO and run DR drills.

## 11. Security, compliance and cost
Enforce state encryption/versioning/locking, least privilege and workload identity, no credentials in Git, restricted access to potentially sensitive saved plans, policy-as-code for destructive changes, resource ownership tagging, budget alerts, drift alerts and audit logs. Treat Terraform state as sensitive even when outputs are marked sensitive. This chapter's exercises have no cloud spend.

## 12. Troubleshooting
| Symptom | Likely cause | Resolution |
|---|---|---|
| Terraform CLI missing | PATH/install | Install CLI and reopen shell |
| Plan exit 2 with `-detailed-exitcode` | Changes proposed | Review diff; not a command failure |
| Unexpected Terraform change | Different `-var` or state | Align inputs and inspect state |
| Ansible `changed>0` on rerun | Non-idempotent task or drift | Inspect diff, replace shell tasks with modules |
| Ansible check mode incomplete | Parent path absent | Validate with real apply in lab |
| Python exit 2 | Drift in check mode | Inspect; use explicit `--apply` |
| Permission denied | Wrong directory ownership | Use lab-owned paths, never sudo reflexively |
| Drift remediation destructive | Replacement in plan | Stop and escalate for approval |

## 13. Knowledge check
1. How does desired state differ from Terraform state?
2. Can an imperative script be idempotent?
3. Why can a declarative apply still be destructive?
4. How does eventual consistency affect drift checks?
5. Why must only one controller own a resource?
6. How should an emergency DB change be reconciled?
7. What is the safe response to a stale Terraform lock?
8. Why can `terraform plan -detailed-exitcode` return 2 without external drift?

## 14. Acceptance and next chapter
Completion requires clean Terraform validate/plan/apply/destroy, zero-change second plan, Ansible second run `changed=0`, Python tests passing, a drift remediation decision record, and confirmed cleanup. Live evidence must be collected by the learner; publishing files is not proof of execution.

### Official references

- [Terraform planning modes](https://developer.hashicorp.com/terraform/cli/commands/plan)
- [Saved plans](https://developer.hashicorp.com/terraform/cli/commands/apply)
- [Lock recovery](https://developer.hashicorp.com/terraform/language/state/locking)
- [OpenTofu planning modes](https://opentofu.org/docs/cli/commands/plan/)
- [Ansible check and diff modes](https://docs.ansible.com/projects/ansible/latest/playbook_guide/playbooks_checkmode.html)
- [Python argument errors](https://docs.python.org/3/library/argparse.html)
- [Python temporary files](https://docs.python.org/3/library/tempfile.html)
- [Terraform built-in resource](https://developer.hashicorp.com/terraform/language/resources/terraform-data)

[Next chapter — IaC lifecycle and change management](004-iac-lifecycle-git-workflows-change-management.md)

> **Operational check.** Use force-unlock only to release your own abandoned lock after ruling out a live writer. [Lock recovery](https://developer.hashicorp.com/terraform/language/state/locking).

[← 002](002-iac-tooling-landscape-selection-criteria.md) · [Part 01](../README.md#part-01) · [Contents](../README.md) · [Lab 003](../labs/chapter-003/) · [004 →](004-iac-lifecycle-git-workflows-change-management.md)
