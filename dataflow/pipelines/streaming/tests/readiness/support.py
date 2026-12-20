from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[5]


def read(relative_path: str) -> str:
    return (REPO_ROOT / relative_path).read_text()
