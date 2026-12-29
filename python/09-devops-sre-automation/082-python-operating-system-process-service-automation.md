# Chapter 082 — Python Operating System, Process and Service Automation

## Local exercise

Run the current interpreter with --version using subprocess.run and sys.executable. Capture the return code, set a timeout and check for a successful exit.

## Check a child process

```python
import subprocess
import sys

result = subprocess.run(
    [sys.executable, "--version"], timeout=5,
    capture_output=True, text=True, check=True,
)
print(result.returncode, result.stdout.startswith("Python "))
```

Expected output

```text
0 True
```

The list separates the executable from its argument. `check=True` raises an exception for a nonzero exit. Try printing `result.stdout.strip()` to see your exact version. A timeout raises `TimeoutExpired`.

With check enabled, subprocess.run raises CalledProcessError for a nonzero exit. ([1][doc-1]) When available, sys.executable identifies the running interpreter. ([2][doc-2])

The subprocess module reports an expired timeout with TimeoutExpired. ([1][doc-1])

[Reference for this lesson](https://docs.python.org/3.12/library/subprocess.html) · [Photo planner](photo-plan/README.md)

[Course directory](../README.md) · [Extended lab](labs/082-os-process-service-automation-sre-devops-dbre-lab.md) · [Next example](083-python-scheduling-background-jobs-reliable-task-automation.md)

## Optional engineering extension

**Part 09 — DevOps, SRE and Automation | Python 3.11+ | SRE/DevOps/DBRE**

## Outcomes
Automate operating-system inventory and service health checks using `pathlib`, `os`, `shutil`, `subprocess` and `psutil`. Safely manage process lifecycle, monitor CPU/memory/disk, implement bounded timeouts and cleanup, and build portable SRE runbooks. The lab operates on a disposable local workspace and a child process it launches itself; it never controls arbitrary system services.

## Architecture
```text
operator/CI -> Python CLI -> policy and workspace validation
  -> psutil inventory -> process lifecycle / health probe
  -> bounded subprocess -> JSON report -> alerts/runbook
  -> dry-run / explicit mutation approval
```

## 1. Filesystem automation
`pathlib.Path` provides portable path operations, `os` exposes environment and process interfaces, and `shutil` handles high-level file operations. Treat paths as untrusted: normalize and constrain them to an approved workspace, reject symlink escapes and never recursively delete an arbitrary user-supplied path. `Path.resolve()` and preflight checks alone are not sufficient against concurrent symlink replacement; production security-sensitive operations need descriptor-relative APIs or dedicated sandboxing. Use `tempfile` for disposable data and `os.replace` for atomic same-filesystem replacement. For crash durability, flush and fsync data and consider directory fsync where supported.

After flushing a buffered file, fsync asks the operating system to synchronize the descriptor. ([3][doc-3]) Path objects represent filesystem paths. ([4][doc-4])

## 2. Processes and subprocess
`subprocess.Popen` starts a child and exposes `poll()`, `wait()`, `terminate()` and `kill()`. Use argument arrays with `shell=False`, fixed allowlisted executables, and explicit timeouts. A process exit code of zero does not prove service health. Never send signals to an arbitrary PID supplied by a caller: PIDs can be reused and ownership may be unclear. Only terminate processes your automation created and retained a handle to. A `Popen.wait(timeout=...)` timeout leaves the child running. On POSIX, send SIGTERM, wait a grace period and use SIGKILL if needed. On Windows, `terminate()` uses TerminateProcess and `kill()` is an alias. Wait for the child after cleanup. Descendant cleanup requires OS-specific process-group or job-object design.

The default subprocess invocation avoids an implicit shell. ([1][doc-1])

## 3. psutil resource monitoring
`psutil.Process(pid)` can inspect RSS, CPU, status and create time; `psutil.virtual_memory()`, `psutil.disk_usage()`, and `psutil.cpu_percent()` provide host signals. CPU percent is sampling-dependent; a first nonblocking sample may be zero or unrepresentative. Container metrics and host metrics differ; for Kubernetes, consult cgroup and pod limits rather than assuming host memory equals allocatable memory. Catch `NoSuchProcess`, `AccessDenied`, and `ZombieProcess` as appropriate. Do not enumerate or log other tenants' command lines.

psutil reports CPU use through cpu_percent. ([5][doc-5])

## 4. Service health
Separate liveness (process exists), readiness (can serve requests), and dependency health (database, Kafka, Elasticsearch, Redis, DNS). A running PID is not proof of readiness. Use synthetic probes with finite deadlines and clear failure classification. The lab checks a synthetic child process and its exit status; production readiness should probe an authenticated, approved service endpoint or native service manager.

## 5. Cross-platform service operations
Linux `systemd`, Windows Service Control Manager and Kubernetes controllers have different lifecycle semantics. Prefer official APIs and least-privilege roles. Do not assume `systemctl` exists in containers or Windows. For managed cloud services, use provider APIs and change windows. Restart loops can amplify outages; apply backoff and escalation thresholds.

## 6. Disk and capacity
`shutil.disk_usage(path)` reports filesystem totals and free bytes, not cloud storage IOPS or quota. Track growth rates, inode pressure on Linux, mount-specific metrics, temp files, open file descriptors and deleted-but-open files. Avoid cleaning directories without owner approval and retention validation. For DBRE, consider PostgreSQL WAL, MongoDB WiredTiger, Elasticsearch shard storage and Kafka log segments separately.

PostgreSQL reports backend state and waits through pg_stat_activity. ([6][doc-6])

## 7. Operational security
Run with least privilege; never use root/admin by default. Avoid logging environment variables or raw process arguments because they may contain secrets. Use bounded file sizes, redaction, secure temporary paths and approval gates for mutations. Distinguish read-only inventory from service changes.

## 8. Incident simulations
1. Process exits unexpectedly.
2. Process ignores graceful shutdown.
3. Process times out during execution.
4. Nonzero exit code.
5. Executable missing.
6. PID reused after process exit.
7. Access denied to process metrics.
8. CPU spike.
9. Memory RSS growth.
10. Disk space below threshold.
11. Disk full during atomic write.
12. Symlink traversal attempt.
13. Readiness failure with PID alive.
14. Dependency failure despite healthy service.
15. Container memory limit lower than host memory.
16. Service restart storm.
17. Zombie process.
18. Orphan child/descendant process.
19. Secret leakage in command-line arguments.
20. Unapproved directory cleanup.

An incident commander coordinates the response. ([7][doc-7])

## 9. Troubleshooting matrix
| Symptom | Signal | Action |
|---|---|---|
| High CPU | psutil CPU trend | Profile workload and compare cgroup limits |
| High RSS | process.memory_info().rss | Inspect leaks, heap/cache, OOM events |
| Disk pressure | disk_usage, inodes, IOPS | Identify owner and approved retention action |
| Hung child | poll() is None after deadline | Graceful terminate then bounded kill |
| Readiness false | Probe timeout/response | Check dependency and application logs |
| PID disappeared | NoSuchProcess | Reconcile lifecycle; avoid PID-based signals |
| Permission denied | AccessDenied | Use approved identity, no privilege bypass |
| Restart loop | Frequent exit/restart | Stop automation loop and escalate |

## 10. Runbooks
**High CPU:** capture baseline, host/container limits and process ownership; identify expensive work and mitigate through approved throttling.

**Memory pressure:** measure RSS and cgroup pressure, inspect OOM events, reduce concurrency and validate recovery.

**Disk pressure:** locate affected mount and service data, preserve backups, coordinate retention cleanup with owners.

**Hung process:** verify ownership of child handle, send terminate, wait grace period, kill only that child if necessary and collect exit evidence.

**Failed service health:** distinguish liveness/readiness/dependency failure, validate configuration and rollback only through approved change.

## 11. Lab and assessment
[Chapter 082 — OS, Process and Service Automation SRE/DevOps/DBRE Lab](labs/082-os-process-service-automation-sre-devops-dbre-lab.md) includes complete executable source, psutil inventory, safe filesystem operations, child process lifecycle and timeout handling, automated tests, incident exercises, runbooks and a 100-point assessment.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [subprocess — Subprocess management][doc-1]
2. Python 3.12 — [sys — System-specific parameters and functions][doc-2]
3. Python 3.12 — [os — Miscellaneous operating system interfaces][doc-3]
4. Python 3.12 — [pathlib — Object-oriented filesystem paths][doc-4]
5. psutil — [psutil: Process and System Utilities for Python][doc-5]
6. PostgreSQL current — [The Cumulative Statistics System][doc-6]
7. Google SRE — [Google SRE - Incident Management: Key to Restore Operations][doc-7]

### Additional reading for the chapter and lab

8. Python 3.12 — [shutil — High-level file operations][doc-8]
9. Python 3.12 — [tempfile — Generate temporary files and directories][doc-9]
10. Python 3.12 — [signal — Set handlers for asynchronous events][doc-10]
11. Kubernetes — [Resource Management for Pods and Containers][doc-11]
12. Kubernetes — [Pod Lifecycle][doc-12]
13. Apache Kafka 4.1 — [Design][doc-13]
14. Redis — [INFO][doc-14]
15. freedesktop.org — [systemctl][doc-15]
16. Microsoft Learn — [Get-Service (Microsoft.PowerShell.Management) - PowerShell][doc-16]
17. Elastic — [Get cluster statistics][doc-17]
18. MongoDB — [serverStatus (database command) - Database Manual - MongoDB Docs][doc-18]
19. Python 3.12 — [stat — Interpreting stat() results][doc-19]
20. Python 3.12 — [unittest — Unit testing framework][doc-20]
21. Google SRE — [Google SRE - Google Automation For Reliability][doc-21]
22. Python 3.12 — [venv — Creation of virtual environments][doc-22]
23. GitHub — [Workflow syntax for GitHub Actions - GitHub Docs][doc-23]
24. GitHub — [Secure use reference - GitHub Docs][doc-24]

[doc-1]: https://docs.python.org/3.12/library/subprocess.html
[doc-2]: https://docs.python.org/3.12/library/sys.html
[doc-3]: https://docs.python.org/3.12/library/os.html
[doc-4]: https://docs.python.org/3.12/library/pathlib.html
[doc-5]: https://psutil.readthedocs.io/en/latest/
[doc-6]: https://www.postgresql.org/docs/current/monitoring-stats.html
[doc-7]: https://sre.google/sre-book/managing-incidents/
[doc-8]: https://docs.python.org/3.12/library/shutil.html
[doc-9]: https://docs.python.org/3.12/library/tempfile.html
[doc-10]: https://docs.python.org/3.12/library/signal.html
[doc-11]: https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/
[doc-12]: https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/
[doc-13]: https://kafka.apache.org/41/design/design/
[doc-14]: https://redis.io/docs/latest/commands/info/
[doc-15]: https://www.freedesktop.org/software/systemd/man/latest/systemctl.html
[doc-16]: https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.management/get-service
[doc-17]: https://www.elastic.co/docs/api/doc/elasticsearch/operation/operation-cluster-stats
[doc-18]: https://www.mongodb.com/docs/manual/reference/command/serverStatus/
[doc-19]: https://docs.python.org/3.12/library/stat.html
[doc-20]: https://docs.python.org/3.12/library/unittest.html
[doc-21]: https://sre.google/sre-book/automation-at-google/
[doc-22]: https://docs.python.org/3.12/library/venv.html
[doc-23]: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax
[doc-24]: https://docs.github.com/en/actions/reference/security/secure-use

---

[Previous · 081](081-python-infrastructure-automation-cli-design-operational-workflows.md) · [Part 9 directory](../README.md#part-9) · [Next · 083](083-python-scheduling-background-jobs-reliable-task-automation.md)
