# Tutorial browser checks

The workflow tests the static Pages files on loopback. It runs on changes to this suite on main, successful github-pages deployment status events, manual dispatch and Mondays at 06:19 UTC. The weekly run also covers publication methods that do not emit a deployment status event.

Use Python 3.12. From a clean main checkout, put a copy of the openshift-pages branch in site and run the following.

    git worktree add --detach site origin/openshift-pages
    python -m pip install -r tests/browser/requirements.txt
    python -m playwright install --with-deps chromium firefox webkit
    for engine in chromium firefox webkit
    do
      python tests/browser/run.py "$engine" --output "results/$engine" || exit 1
    done

The directory inventory must match the chapter counts in run.py. Update them when adding lessons. Every engine checks the portal, four course indexes and 343 chapters at 1440 and 390 CSS pixels. Check the JSONL artifact for failing paths and the first five failure screenshots. The runner returns a nonzero status on failures. Use an empty output directory for each run.

The local site check covers internal links and anchors. It skips external URLs. Clipboard writes are intercepted to verify exact content and simulate denial. WebKit is a browser engine test. Safari, physical devices, system clipboard permissions and live CDN delivery require separate checks.
