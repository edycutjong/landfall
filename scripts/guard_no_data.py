"""Reject staged or tracked paths that could contain licensed data."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys

# Data and derived tables; archives that could carry them; and fitted-parameter files (the data licence forbids a model
# trained on the data leaving the project, so the repo ships code, never fitted parameters).
BLOCKED_EXTENSION = re.compile(
    r"\.(zst|zstd|jsonl|ndjson|parquet|sqlite3?|duckdb|db|csv|tsv|xlsx?|feather|arrow|ipynb|lz4|gz|tgz|tar|zip|7z|xz|bz2"
    r"|pkl|pickle|joblib|npy|npz|h5|hdf5|pt|pth|onnx|safetensors|ckpt)"
    r"(?=\.|$)",
    re.IGNORECASE,
)
BLOCKED_COMPONENTS = {"stl-hackathon-2026-grid-starter", "landfall-derived", "derived", "meta", "val-ability-supplements",
                      "hosted"}
MAX_SIZE = 5_000_000


def git(*args: str, cwd: str | None = None, input_data: bytes | None = None) -> bytes:
    executable = shutil.which("git")
    if executable is None:
        raise OSError("git not found")
    result = subprocess.run(  # noqa: S603 - arguments are passed directly to Git, not a shell
        [executable, "--no-replace-objects", *args],
        cwd=cwd,
        input=input_data,
        capture_output=True,
        check=True,
    )
    return result.stdout


def staged_sizes(root: str, paths: list[bytes]) -> dict[bytes, int]:
    entries = {}
    for entry in git("ls-files", "--stage", "-z", cwd=root).split(b"\0"):
        if entry:
            metadata, path = entry.split(b"\t", 1)
            mode, oid, stage = metadata.split()
            if stage == b"0":
                entries[path] = (mode, oid)

    objects = {}
    for path in paths:
        mode, oid = entries[path]
        if mode != b"160000":  # A submodule is a Git link, not a staged file blob.
            objects[path] = oid
    if not objects:
        return {}

    oids = list(dict.fromkeys(objects.values()))
    output = git(
        "cat-file", "--batch-check=%(objectname) %(objecttype) %(objectsize)",
        cwd=root, input_data=b"\n".join(oids) + b"\n",
    )
    sizes = {}
    for expected, line in zip(oids, output.splitlines(), strict=True):
        oid, kind, size = line.split()
        if oid != expected or kind != b"blob":
            raise ValueError("unexpected index object")
        sizes[oid] = int(size)
    return {path: sizes[oid] for path, oid in objects.items()}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--all", action="store_true", help="check all tracked paths instead of staged paths")
    args = parser.parse_args(argv)

    try:
        root = os.fsdecode(git("rev-parse", "--show-toplevel").removesuffix(b"\n"))
        if args.all:
            output = git("ls-files", "-z", cwd=root)
        else:
            output = git("diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z", cwd=root)
        paths = [path for path in output.split(b"\0") if path]
        sizes = staged_sizes(root, paths)  # index blob sizes, in --all mode too
    except (OSError, subprocess.SubprocessError, ValueError, KeyError):
        print("Guard failed to inspect Git metadata; check the repository and Git index.", file=sys.stderr)
        return 2

    violations = []
    for raw_path in paths:
        path = os.fsdecode(raw_path)
        rules = []
        extensions = BLOCKED_EXTENSION.findall(path.rsplit("/", 1)[-1])
        if extensions:
            rules.append("blocked extension: " + ", ".join(f".{ext.lower()}" for ext in extensions))
        components = [part for part in path.split("/") if part.lower() in BLOCKED_COMPONENTS]  # macOS is case-insensitive
        if components:
            rules.append("blocked path component: " + ", ".join(components))
        if sizes.get(raw_path, 0) > MAX_SIZE:
            rules.append("file exceeds 5 MB")
        if rules:
            violations.append(f"{json.dumps(path, ensure_ascii=True)}: {'; '.join(rules)}")

    if violations:
        print("\n".join(violations))
        print("Hint: remove offending files from Git and keep licensed data outside the repository.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
