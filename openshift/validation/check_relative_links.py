#!/usr/bin/env python3
"""Read-only Markdown local-link audit for the OpenShift track (Python 3.9+).

Run from repository root:
  python openshift/validation/check_relative_links.py
  py -3 openshift/validation/check_relative_links.py   # Windows PowerShell

No dependencies, network requests, credentials, or cluster access. Exit 1 on
missing local targets, 0 on success. Optional --check-fragments checks local
Markdown ATX-heading slugs using a documented static approximation. External
URLs and rendered HTML/Pages anchors are not validated; this is not a complete
Markdown parser.
"""
from __future__ import annotations

import argparse
import html
import re
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

LINK = re.compile(r"!?(?:\[[^\]]*\])\(\s*(<[^>]+>|[^\s)]+)(?:\s+['\"][^)]*['\"])?\s*\)")
REFERENCE_DEF = re.compile(r"^\s{0,3}\[([^]]+)\]:\s*(<[^>]+>|\S+)")
REFERENCE_USE = re.compile(r"!?\[([^]]+)\]\[([^]]*)\]")
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
SCHEME = re.compile(r"^[a-z][a-z0-9+.-]*:", re.I)


def normalize_reference_label(label: str) -> str:
    """Markdown reference labels are case-insensitive and collapse whitespace."""
    return " ".join(label.split()).casefold()



def strip_inline_code_spans(line: str) -> str:
    """Remove matched Markdown backtick spans, including multi-backtick delimiters.

    Preserve non-code text on either side so genuine links are still checked.
    An unmatched opening delimiter is treated as ordinary text.
    """
    result: list[str] = []
    cursor = 0
    while cursor < len(line):
        if line[cursor] != "`":
            result.append(line[cursor])
            cursor += 1
            continue
        end = cursor
        while end < len(line) and line[end] == "`":
            end += 1
        delimiter = line[cursor:end]
        match = re.search(r"(?<!`)" + re.escape(delimiter) + r"(?!`)", line[end:])
        if match is None:
            result.append(delimiter)
            cursor = end
        else:
            # Break link syntax across code boundaries: whitespace alone can
            # still leave a synthetic [label ](target) match.
            result.append("] ")
            cursor = end + match.end()
    return "".join(result)


ATX_HEADING = re.compile(r"^ {0,3}#{1,6}[ \t]+(.+?)\s*$")


def atx_heading_slugs(file: Path) -> set[str]:
    """Approximate GitHub slugs for the track's ordinary ATX headings.

    Preserve inline code text, remove Markdown formatting/punctuation, replace
    spaces with hyphens, lowercase, and suffix duplicates. No renderer is used;
    HTML/custom anchors, Setext headings and complex inline/nested markup are
    outside this check. A missing approximation needs manual verification.
    """
    anchors: set[str] = set()
    fence_char = None
    fence_length = 0
    for line in file.read_text(encoding="utf-8").splitlines():
        match = FENCE.match(line)
        if match:
            marker = match.group(1)
            if fence_char is None:
                if marker[0] == "`" and "`" in match.group(2):
                    continue
                fence_char, fence_length = marker[0], len(marker)
            elif marker[0] == fence_char and len(marker) >= fence_length and not match.group(2).strip():
                fence_char, fence_length = None, 0
            continue
        if fence_char is not None or line.startswith(("    ", "\t")):
            continue
        heading = ATX_HEADING.match(line)
        if not heading:
            continue
        title = re.sub(r"[ \t]+#+[ \t]*$", "", heading.group(1)).strip()
        title = html.unescape(re.sub(r"!?\[([^]]+)\]\([^)]*\)", r"\1", title))
        # Ordinary inline emphasis and code delimiters are markup, while
        # hyphens and literal underscores inside words survive slugging.
        title = re.sub(r"(?<!\w)(_+)([^_]+)\1(?!\w)", r"\2", title)
        base = "".join(
            "-" if ch.isspace() else ch
            for ch in title.lower()
            if ch.isalnum() or ch.isspace() or ch in "-_"
        )
        slug, suffix = base, 1
        while slug in anchors:
            slug = f"{base}-{suffix}"
            suffix += 1
        anchors.add(slug)
    return anchors


def audit(root: Path, check_fragments: bool = False) -> tuple[int, list[str]]:
    files = sorted(root.rglob("*.md"))
    failures: list[str] = []
    if not files:
        failures.append("No Markdown files found under audit root; refusing an empty-scan PASS")
    checked = 0
    fragments_checked = 0
    slug_cache: dict[Path, set[str]] = {}

    def audit_fragment(file: Path, line_no: int, raw: str, resolved: Path) -> None:
        nonlocal fragments_checked
        if not check_fragments or resolved.suffix.lower() != ".md" or not resolved.is_file():
            return
        fragment = unquote(urlsplit(raw).fragment)
        if not fragment:
            return
        fragments_checked += 1
        if resolved not in slug_cache:
            slug_cache[resolved] = atx_heading_slugs(resolved)
        if fragment not in slug_cache[resolved]:
            failures.append(f"{file.relative_to(root)}:{line_no}: {raw} -> unresolved static Markdown heading fragment (manual render review may be needed)")

    for file in files:
        definitions: dict[str, str] = {}
        lines = file.read_text(encoding="utf-8").splitlines()
        # Reference definitions may occur after their uses.
        pre_fence_char = None
        pre_fence_length = 0
        for definition_line in lines:
            marker_match = FENCE.match(definition_line)
            if marker_match:
                marker = marker_match.group(1)
                if pre_fence_char is None:
                    # CommonMark disallows backticks in a backtick fence info string.
                    if marker[0] == "`" and "`" in marker_match.group(2):
                        continue
                    pre_fence_char, pre_fence_length = marker[0], len(marker)
                elif marker[0] == pre_fence_char and len(marker) >= pre_fence_length and not marker_match.group(2).strip():
                    pre_fence_char, pre_fence_length = None, 0
                continue
            if pre_fence_char is not None or definition_line.startswith(("    ", "\t")):
                continue
            definition = REFERENCE_DEF.match(definition_line)
            if definition:
                definitions.setdefault(normalize_reference_label(definition.group(1)), definition.group(2).strip("<>"))
        fence_char = None
        fence_length = 0
        for line_no, line in enumerate(lines, 1):
            match = FENCE.match(line)
            if match:
                marker = match.group(1)
                if fence_char is None:
                    if marker[0] == "`" and "`" in match.group(2):
                        continue
                    fence_char, fence_length = marker[0], len(marker)
                elif marker[0] == fence_char and len(marker) >= fence_length and not match.group(2).strip():
                    fence_char, fence_length = None, 0
                continue
            if fence_char is not None or line.startswith(("    ", "\t")):
                continue
            if REFERENCE_DEF.match(line):
                continue
            # Inline code spans are examples, not navigable Markdown links.
            # Match single- or multi-backtick spans; unmatched delimiters remain text.
            visible = strip_inline_code_spans(line)
            targets = [m.group(1).strip("<>") for m in LINK.finditer(visible)]
            for use in REFERENCE_USE.finditer(visible):
                label = normalize_reference_label(use.group(2) or use.group(1))
                if label in definitions:
                    targets.append(definitions[label])
            for raw in targets:
                # Reject local-file and executable/embedded URI schemes rather than
                # treating them as safe external documentation links.
                decoded_scheme = raw
                # Decode nested percent-encoding to a fixed point so %256Aavascript:
                # cannot evade the scheme policy through a second decoding pass.
                for _ in range(8):
                    next_decoded = unquote(decoded_scheme)
                    if next_decoded == decoded_scheme:
                        break
                    decoded_scheme = next_decoded
                if decoded_scheme.lower().startswith(("file:", "javascript:", "data:", "vbscript:")):
                    checked += 1
                    failures.append(f"{file.relative_to(root)}:{line_no}: {raw} -> unsafe URI scheme is not allowed")
                    continue
                if raw.startswith("#"):
                    audit_fragment(file, line_no, raw, file)
                    continue
                if raw.startswith("//") or (SCHEME.match(raw) and not re.match(r"^[A-Za-z]:[/\\\\]", raw)):
                    continue
                # urlsplit also strips query strings and fragment identifiers.
                target = unquote(urlsplit(raw).path)
                if not target:
                    continue
                checked += 1
                # Absolute filesystem paths are not portable repository links.
                # Do not allow an existing host path to produce a false PASS.
                if Path(target).is_absolute() or re.match(r"^[A-Za-z]:[/\\\\]", target):
                    failures.append(f"{file.relative_to(root)}:{line_no}: {raw} -> absolute local path is not allowed")
                    continue
                resolved = (file.parent / target).resolve()
                # Reject links escaping the repository root, even when the host target exists.
                # Cross-track links such as ../../kubernetes/README.md remain valid
                # when --root is the repository root.
                repository_root = (root.parent if root.name == "openshift" else root).resolve()
                if repository_root not in resolved.parents and resolved != repository_root:
                    failures.append(f"{file.relative_to(root)}:{line_no}: {raw} -> target escapes audit root")
                    continue
                if not resolved.exists():
                    failures.append(f"{file.relative_to(root)}:{line_no}: {raw} -> missing {resolved}")
                    continue
                audit_fragment(file, line_no, raw, resolved)
    print(f"Markdown files scanned: {len(files)}; local links checked: {checked}; missing: {len(failures)}")
    if check_fragments:
        print(f"Local Markdown heading fragments checked (static approximation): {fragments_checked}")
    return checked, failures


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--check-fragments", action="store_true", help="also check ordinary local Markdown heading fragments (static approximation, not rendered anchors)")
    args = parser.parse_args()
    root = args.root.resolve()
    if not root.is_dir():
        print(f"Missing directory: {root}", file=sys.stderr)
        return 2
    _, failures = audit(root, check_fragments=args.check_fragments)
    for issue in failures:
        print(issue)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
