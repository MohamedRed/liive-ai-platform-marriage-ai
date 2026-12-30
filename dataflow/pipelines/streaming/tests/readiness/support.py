from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[5]


def read(relative_path: str) -> str:
    return (REPO_ROOT / relative_path).read_text()


def read_graph() -> str:
    modules = ("streaming", "legacy_profile", "legacy_retrieval", "legacy_questions", "legacy_selection")
    return "\n".join(read(f"dataflow/pipelines/streaming/{name}.py") for name in modules)
