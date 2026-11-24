"""Build a deterministic offline PMC bundle from release-reviewed input files."""

import argparse
import json
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from app.services.pmc_catalog_bundle import FORMAT, SOURCES, VERSION, load_bundle, read_resource, validate_catalogs


def prepare_bundle(source, target, snapshot, review_reference):
    if not review_reference.strip():
        raise ValueError("Provide the documented redistribution review reference for these exact inputs.")
    files = {name: read_resource(source / name) for name in SOURCES}
    counts = validate_catalogs(files)
    if target.exists():
        raise FileExistsError(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    manifest = {
        "format": FORMAT, "version": VERSION, "snapshot": snapshot, "review_reference": review_reference,
        "files": {name: {"source": SOURCES[name], "sha256": sha256(raw).hexdigest(), "records": counts[name]}
                  for name, raw in files.items()},
    }
    with TemporaryDirectory(prefix=".pmc-catalog-", dir=target.parent) as directory:
        staged = Path(directory) / "bundle"
        staged.mkdir()
        for name, raw in files.items():
            (staged / name).write_bytes(raw)
        (staged / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8")
        load_bundle(staged)
        staged.rename(target)
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("target", type=Path)
    parser.add_argument("--snapshot", required=True, help="Stable revision or release label")
    parser.add_argument("--review-reference", required=True, help="Record approving redistribution of these exact inputs")
    options = parser.parse_args()
    print(prepare_bundle(options.source, options.target, options.snapshot, options.review_reference))


if __name__ == "__main__":
    main()
