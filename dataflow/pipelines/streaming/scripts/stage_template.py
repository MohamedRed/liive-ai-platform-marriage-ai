"""Prepare the exact Cloud Build context without credentials, tests or archived jobs."""
from __future__ import annotations

import argparse
from pathlib import Path
from shutil import copyfile

SOURCE = Path(__file__).resolve().parents[1]
MODULES = ("__init__", "streaming", "legacy_profile", "legacy_retrieval", "legacy_questions", "legacy_selection")


def stage(target: Path) -> None:
    target.mkdir(parents=True, exist_ok=False)
    package = target / "dataflow/pipelines/streaming"
    package.mkdir(parents=True)
    for name in ("Dockerfile", "requirements.txt"):
        copyfile(SOURCE / name, target / name)
    for name in ("launch.py", "setup.py", "check_package.py", "README.md"):
        copyfile(SOURCE / "template" / name, target / name)
    copyfile(SOURCE / "scripts/runtime_smoke.py", target / "runtime_smoke.py")
    for name in MODULES:
        copyfile(SOURCE / f"{name}.py", package / f"{name}.py")
    for folder in ("common", "transforms", "utils"):
        (package / folder).mkdir()
        for path in (SOURCE / folder).glob("*.py"):
            if path.is_symlink():
                raise ValueError("Unexpected symlink in worker package")
            copyfile(path, package / folder / path.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    stage(parser.parse_args().destination)
