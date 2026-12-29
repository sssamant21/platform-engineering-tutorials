# Chapter 041 — Files, Paths and Filesystem Operations

## Rename a draft on paper

```python
from pathlib import Path
path = Path("notes") / "draft.txt"
print(path.with_suffix(".md").as_posix())
```

Expected output is `notes/draft.md`.

The new path is a value. Check that the original path still ends in .txt.

The with_suffix method returns a new path without renaming a file. ([1][doc-1])

## Write and read a small file

A path describes a location. Writing creates the file. Use a temporary folder so you can repeat this experiment without replacing your own notes.

```python
from pathlib import Path
from tempfile import TemporaryDirectory

with TemporaryDirectory() as folder:
    path = Path(folder) / "book.txt"
    path.write_text("Atlas", encoding="utf-8")
    print(path.read_text(encoding="utf-8"))
print(path.exists())
```

Expected output

```text
Atlas
False
```

The folder and file disappear when the block ends. Move the last line inside the block and predict the second result.

The read_text method opens a file, reads its text and closes it. ([1][doc-1]) TemporaryDirectory removes its contents on normal context exit. ([2][doc-2])

[Python reference · pathlib](https://docs.python.org/3.12/library/pathlib.html) · [Loan report project](loan-report/README.md)

[Course directory](../README.md) · [Next example](../05-files-exceptions-logging-configuration/042-file-formats-csv-json-structured-data-processing.md)

## Optional engineering extension

**Part 05 — Files, Exceptions, Logging and Configuration | Python 3.10+**

## Outcomes

Use `pathlib.Path`, safe file reading/writing, `os.stat` and permissions, bounded JSON parsing, temporary files, `os.replace`, explicit ownership and exception-safe cleanup to implement a **sandbox-only SRE/DBRE report store**. Understand limitations of atomic replacement and race conditions.

## 1. File and path foundations

`Path` provides platform-aware path composition, existence checks, file metadata and directory iteration.

```python
from pathlib import Path
root = Path("reports")
path = root / "replication.json"
print(path.name, path.suffix, path.parent)
```

Use `Path.resolve()` to normalize a trusted directory, but **do not** assume a resolved path or a string prefix check alone prevents traversal, symlink races or hostile filesystem attacks. The lab accepts only single-component `.json` names and rejects symlinks.

Path objects represent filesystem paths. ([1][doc-1])

## 2. Read/write safely

Prefer `with` for owned handles, explicit `encoding="utf-8"`, bounded input sizes and validated JSON types. For untrusted JSON, reject non-finite constants using `parse_constant`; Python's default decoder otherwise accepts NaN and Infinity. Validate the report schema after parsing.

```python
from pathlib import Path

# Use the small fixture from the lab.
with Path("fixture.json").open("r", encoding="utf-8") as handle:
    raw = handle.read()
```

Do not read unbounded files into memory. The lab caps payloads at **1 MiB** and uses binary reading to enforce the byte limit.

A text stream counts decoded characters, while a binary stream counts bytes. For a 1 MiB file limit, read at most 1,048,577 bytes and reject the extra byte before decoding. The lab applies this rule to both the source fixture and stored reports. A short JSON number such as `1e500` can decode to infinity even with `parse_constant` set. The lab also checks the decoded object with `allow_nan=False`.

Setting allow_nan to false rejects non-finite floats during serialization. ([3][doc-3]) The open function can select text mode and a character encoding. ([4][doc-4])

StringIO provides an in-memory text stream. ([5][doc-5])

## 3. Permissions and least privilege

POSIX permissions distinguish owner, group and others. A new private report should normally use `0600` where supported. The lab creates a temporary file and calls `os.fchmod(fd, 0o600)` on POSIX. On Windows, file permissions are governed by ACLs; do not claim POSIX modes enforce confidentiality there. Restrict access to the parent directory and avoid writing secrets into reports.

## 4. Atomic file replacement

Never overwrite a critical report in place if partial writes are unacceptable.

```text
validate payload -> mkstemp in target directory
 -> write -> flush -> fsync(file)
 -> os.replace(temp, target)
 -> fsync(parent directory on POSIX)
```

`os.replace` gives an atomic name replacement when the underlying filesystem supports it, **not** a distributed transaction, cross-filesystem atomicity, or unconditional crash durability. The directory fsync improves local durability on supported POSIX filesystems. A failure after replacement may mean the new file is already visible; retry policies must account for this.

A successful replace operation is atomic, but crossing filesystems can fail. ([6][doc-6])

## 5. Symlinks, traversal and TOCTOU

Reject `../`, absolute paths, subdirectories, backslashes and symlink targets. For reads, `O_NOFOLLOW` where available and `fstat` help reject symlink and non-regular file targets. **Important:** this lab assumes a trusted, private sandbox directory. It is not hardened for a hostile multiuser directory, where attackers can race filesystem entries between checks and replacement. Production designs should use platform-specific dirfd/openat-style operations, ownership checks, appropriate ACLs and security review.

## 6. Exceptions and resource cleanup

Use `try/finally` around temporary files. Do not publish partial reports if JSON serialization, writing or replacement fails. Propagate I/O errors; avoid broad exception handlers that claim success. Do not log raw sensitive payloads.

A finally clause runs when control leaves the try statement. ([7][doc-7]) An if statement runs the first suite whose condition is true. ([8][doc-8])

## 7. SRE/DBRE architecture

```text
synthetic health report -> strict JSON validation
       -> sandbox ReportStore
       -> private temp file + fsync
       -> atomic replace
       -> stable JSON read/list
```

Examples: PostgreSQL backup validation reports, Elasticsearch index-maintenance inventory, Kafka consumer-lag snapshots, Kubernetes preflight evidence. The lab **never deletes data or modifies live services**.

Kafka exposes consumer lag metrics for monitoring. ([9][doc-9])

## 8. Troubleshooting

| Symptom | Cause | Action |
|---|---|---|
| Permission denied | ACL/mode or ownership | Inspect parent directory permissions and identity |
| Report partially written | Direct overwrite | Switch to temp + atomic replacement |
| Path traversal attempt | Untrusted filename | Reject any path separators |
| Symlink read | Link to unexpected file | Reject links and use supported no-follow flags |
| Oversized input | No byte limit | Bound reads and serialization |
| NaN in JSON | Permissive default parser | Reject nonfinite constants |
| Temporary files left behind | Missing `finally` | Always unlink on failure |
| Atomic replace fails | Filesystem, ACL or locks | Preserve old file; surface error |
| Durability uncertainty | No fsync or unsupported FS | Validate platform guarantees |
| Unexpected secret exposure | Weak directory ACL | Enforce least privilege and redact output |

After flushing a buffered file, fsync asks the operating system to synchronize the descriptor. ([6][doc-6])

## 9. Production runbooks

**Permission incident:** identify effective process identity, inspect file/directory permissions and ACLs, avoid blanket `chmod 777`, repair ownership through approved change.

**Report corruption:** quarantine sanitized artifact, validate source JSON and size, reproduce with fixtures, verify atomic replacement path, restore last known-good report.

**Symlink/path injection:** stop ingestion, inspect directory ownership and unexpected entries, reject path traversal, require security review before resuming.

**Disk full:** stop writes, preserve existing report, inspect filesystem capacity/inodes and cleanup policy; never automatically delete unrelated files.

**Rollback:** pin known-good script, preserve original report, test in a private sandbox, verify new report schema before production adoption.

## 10. Lab and acceptance

[Chapter 041 — Safe Filesystem and Atomic SRE Report Lab](labs/041-safe-filesystem-atomic-sre-report-lab.md) includes complete Python code, CLI, synthetic fixtures, **35 automated unit tests**, failure injection and runbooks. The test suite was executed in a Linux sandbox (35 passed); learners should rerun on their own platform.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [pathlib — Object-oriented filesystem paths][doc-1]
2. Python 3.12 — [tempfile — Generate temporary files and directories][doc-2]
3. Python 3.12 — [json — JSON encoder and decoder][doc-3]
4. Python 3.12 — [Built-in Functions][doc-4]
5. Python 3.12 — [io — Core tools for working with streams][doc-5]
6. Python 3.12 — [os — Miscellaneous operating system interfaces][doc-6]
7. Python 3.12 — [Errors and Exceptions][doc-7]
8. Python 3.12 — [Compound statements][doc-8]
9. Apache Kafka 4.1 — [Monitoring][doc-9]

### Additional reading for the chapter and lab

10. Python 3.12 — [stat — Interpreting stat() results][doc-10]
11. Elastic — [Get cluster statistics][doc-11]
12. PostgreSQL current — [Continuous Archiving and Point-in-Time Recovery (PITR)][doc-12]
13. Kubernetes — [The Kubernetes API][doc-13]
14. Python 3.12 — [Built-in Exceptions][doc-14]
15. Python 3.12 — [unittest — Unit testing framework][doc-15]
16. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-16]
17. Python 3.12 — [sys — System-specific parameters and functions][doc-17]
18. Python 3.12 — [venv — Creation of virtual environments][doc-18]
19. Python 3.12 — [py\_compile — Compile Python source files][doc-19]

[doc-1]: https://docs.python.org/3.12/library/pathlib.html
[doc-2]: https://docs.python.org/3.12/library/tempfile.html
[doc-3]: https://docs.python.org/3.12/library/json.html
[doc-4]: https://docs.python.org/3.12/library/functions.html
[doc-5]: https://docs.python.org/3.12/library/io.html
[doc-6]: https://docs.python.org/3.12/library/os.html
[doc-7]: https://docs.python.org/3.12/tutorial/errors.html
[doc-8]: https://docs.python.org/3.12/reference/compound_stmts.html
[doc-9]: https://kafka.apache.org/41/operations/monitoring/
[doc-10]: https://docs.python.org/3.12/library/stat.html
[doc-11]: https://www.elastic.co/docs/api/doc/elasticsearch/operation/operation-cluster-stats
[doc-12]: https://www.postgresql.org/docs/current/continuous-archiving.html
[doc-13]: https://kubernetes.io/docs/concepts/overview/kubernetes-api/
[doc-14]: https://docs.python.org/3.12/library/exceptions.html
[doc-15]: https://docs.python.org/3.12/library/unittest.html
[doc-16]: https://docs.python.org/3.12/library/argparse.html
[doc-17]: https://docs.python.org/3.12/library/sys.html
[doc-18]: https://docs.python.org/3.12/library/venv.html
[doc-19]: https://docs.python.org/3.12/library/py_compile.html

---

[Previous · 040](../04-object-oriented-programming/040-object-oriented-sre-dbre-production-capstone.md) · [Part 5 directory](../README.md#part-5) · [Next · 042](042-file-formats-csv-json-structured-data-processing.md)
