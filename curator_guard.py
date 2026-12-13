"""Permit only the deterministic, dated external-link overlay on the starter."""
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import tarfile

from artifact_guard import inventory
from curate import release, render


def build(startup, output, catalog, archive):
    with TemporaryDirectory() as scratch:
        expected = Path(scratch) / "expected"
        render(startup, expected, release.load(catalog))
        if {item.name for item in output.iterdir()} != release.BASE:
            raise ValueError("Unexpected public asset")
        for item in output.iterdir():
            if item.is_symlink() or not item.is_file() or item.read_bytes() != (expected / item.name).read_bytes():
                raise ValueError(f"Public output differs from allowed index: {item.name}")
        with tarfile.open(archive, "x", format=tarfile.PAX_FORMAT) as package:
            for item in sorted(output.iterdir()):
                package.add(item, arcname="./" + item.name, recursive=False)
        if inventory(archive) != {item.name: item.read_bytes() for item in expected.iterdir()}:
            raise ValueError("Packed Pages output differs from validated index")


if __name__ == "__main__":
    build(*map(Path, sys.argv[1:]))
