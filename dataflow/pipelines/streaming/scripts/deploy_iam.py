"""Worker permissions for the active matching graph. No secret values are requested."""
from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass

REQUIRED_WORKER_PROJECT_ROLES: tuple[str, ...] = (
    "roles/dataflow.worker",
    "roles/datastore.user",
    "roles/pubsub.subscriber",
    "roles/secretmanager.secretAccessor",
    "roles/storage.objectAdmin",
    "roles/artifactregistry.reader",
)


@dataclass(frozen=True)
class CheckResult:
    name: str
    ok: bool
    detail: str


def direct_roles(command: list[str], account: str) -> set[str] | None:
    result = subprocess.run(
        [*command, "--format=json(bindings)"], text=True, capture_output=True, check=False, timeout=30
    )
    if result.returncode:
        return None
    try:
        bindings = json.loads(result.stdout).get("bindings", [])
        if not isinstance(bindings, list):
            return None
        return {
            entry["role"] for entry in bindings
            if isinstance(entry, dict) and "condition" not in entry
            and isinstance(entry.get("role"), str) and isinstance(entry.get("members"), list)
            and f"serviceAccount:{account}" in entry["members"]
        }
    except (ValueError, AttributeError):
        return None


def worker_iam_checks(project: str, service_account_email: str, *, legacy: bool) -> list[CheckResult]:
    """Verify project-level roles expected by the streaming Dataflow worker.

    This intentionally checks project IAM policy only. Deployments that grant
    equivalent least-privilege resource-level roles can use --skip-iam-checks and
    verify those bindings separately.
    """
    granted_roles = direct_roles(["gcloud", "projects", "get-iam-policy", project], service_account_email)
    if granted_roles is None:
        return [CheckResult("worker-iam:policy", False, "Unable to verify IAM policy")]
    checks: list[CheckResult] = []
    required = REQUIRED_WORKER_PROJECT_ROLES
    if legacy:
        required += ("roles/pubsub.publisher", "roles/cloudtasks.enqueuer")
    for role_name in required:
        checks.append(
            CheckResult(
                f"worker-iam:{role_name}",
                role_name in granted_roles,
                "granted" if role_name in granted_roles else "missing project-level binding",
            )
        )
    return checks


def cloud_tasks_service_agent_email(project_number: str) -> str:
    return f"service-{project_number}@gcp-sa-cloudtasks.iam.gserviceaccount.com"


def cloud_tasks_token_creator_check(project: str, service_account_email: str) -> list[CheckResult]:
    """Verify Cloud Tasks can mint OAuthToken/OidcToken for task HTTP calls."""
    project_number_result = subprocess.run(
        [
            "gcloud",
            "projects",
            "describe",
            project,
            "--format=value(projectNumber)",
        ],
        text=True,
        capture_output=True,
        check=False, timeout=30,
    )
    if project_number_result.returncode != 0:
        detail = "Unable to verify IAM policy"
        return [CheckResult("cloud-tasks-token-creator:project-number", False, detail)]

    project_number = project_number_result.stdout.strip()
    if not project_number.isdigit():
        return [CheckResult("cloud-tasks-token-creator:project-number", False, "invalid project number")]

    service_agent = cloud_tasks_service_agent_email(project_number)
    granted_roles = direct_roles(
        ["gcloud", "iam", "service-accounts", "get-iam-policy", service_account_email, "--project", project],
        service_agent,
    )
    if granted_roles is None:
        return [CheckResult("cloud-tasks-token-creator:policy", False, "Unable to verify IAM policy")]

    required_role = "roles/iam.serviceAccountTokenCreator"
    return [
        CheckResult(
            "cloud-tasks-token-creator",
            required_role in granted_roles,
            (
                "Cloud Tasks service agent can mint OAuthToken/OidcToken"
                if required_role in granted_roles
                else f"missing {required_role} for the Cloud Tasks service agent"
            ),
        )
    ]
