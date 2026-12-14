"""Build a portable, offline copy of the reviewer from the listed files."""

import argparse
import hashlib
import tempfile
from pathlib import Path
from zipfile import ZipFile, ZipInfo


ROOT = Path(__file__).resolve().parents[1]
NAME = "tender-amendment-reviewer"


def build(output_dir):
    files = (ROOT / "tools/package-files.txt").read_text(encoding="utf-8").splitlines()
    if files != sorted(set(files)):
        raise ValueError("Package file list must be sorted and unique")

    output_dir.mkdir(parents=True, exist_ok=True)
    target = output_dir / f"{NAME}.zip"
    with tempfile.TemporaryDirectory(dir=output_dir) as temp:
        archive = Path(temp) / target.name
        with ZipFile(archive, "w") as package:
            for name in files:
                path = ROOT / name
                if path.resolve(strict=True).relative_to(ROOT).as_posix() != name:
                    raise ValueError(f"Expected a direct path in the source tree: {name}")
                data = path.read_bytes()
                if path.suffix != ".xml":
                    data = data.replace(b"\r\n", b"\n")
                # Fixed timestamps and permissions. Store XML exactly as cited.
                entry = ZipInfo(f"{NAME}/{name}")
                entry.create_system = 3
                entry.external_attr = 0o100644 << 16
                package.writestr(entry, data)
        archive.replace(target)
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "dist")
    archive = build(parser.parse_args().output_dir)
    print(f"{archive.name}  SHA-256 {hashlib.sha256(archive.read_bytes()).hexdigest()}")


if __name__ == "__main__":
    main()
