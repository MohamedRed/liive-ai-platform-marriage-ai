"""Compare the deployed publisher and retry handler with the requested Dataflow route."""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[4]))

from dataflow.pipelines.streaming.common.delivery import topic_path, validate_topics

HANDLERS = ("marriageFunctions-updateUserAnswers", "marriageFunctions-republishPendingMatchingEvents")
ENV = "serviceConfig.environmentVariables."
FORMAT = "value(state,serviceConfig.serviceAccountEmail," + ENV + "USER_PROFILE_UPDATED_PUBSUB_TOPIC," + ENV + "ADAPTIVE_REFRESH_LIVE)"


def verify_publish_permission(name: str, project: str, topic: str, account: str) -> None:
    if not account.endswith(".gserviceaccount.com") or account.count("@") != 1:
        raise ValueError(f"Missing publisher identity for {name}")
    result = subprocess.run([
        "gcloud", "policy-intelligence", "troubleshoot-policy", "iam",
        f"//pubsub.googleapis.com/{topic}", "--project", project,
        "--principal-email", account, "--permission", "pubsub.topics.publish",
        "--format=value(overallAccessState)",
    ], capture_output=True, text=True, timeout=30, check=False)
    if result.returncode or result.stdout.strip() != "CAN_ACCESS":
        raise ValueError(f"Cannot establish publish permission for {name}")


def check_routes(project: str, region: str, immediate: str, delayed: str | None, adaptive: str) -> None:
    expected = validate_topics(project, immediate, delayed, adaptive)
    accounts = {}
    for name in HANDLERS:
        response = subprocess.run([
            "gcloud", "functions", "describe", name, "--v2", "--project", project,
            "--region", region, "--format", FORMAT,
        ], capture_output=True, text=True, timeout=30, check=False)
        if response.returncode:
            raise ValueError(f"Cannot verify deployed route for {name}")
        fields = response.stdout.rstrip("\r\n").split("\t")
        if len(fields) not in (3, 4) or fields[0] != "ACTIVE":
            raise ValueError(f"Missing or inactive publisher configuration for {name}")
        # Match the existing Functions default for an unset or empty flag.
        mode = fields[3] if len(fields) == 4 and fields[3] else "true"
        if topic_path(project, fields[2]) != expected or mode != adaptive:
            raise ValueError(f"Topic or adaptive mode mismatch for {name}")
        accounts[name] = fields[1]
    for name, account in accounts.items():
        verify_publish_permission(name, project, expected, account)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("project", "region", "immediate"):
        parser.add_argument("--" + key, required=True)
    parser.add_argument("--delayed")
    parser.add_argument("--adaptive", choices=("true", "false"), required=True)
    args = parser.parse_args()
    try:
        check_routes(**vars(args))
    except (OSError, subprocess.TimeoutExpired):
        parser.error("Unable to read publisher configuration or IAM")
    except ValueError as exc:
        parser.error(str(exc))
    print("Both deployed Functions routes agree with the requested matching consumer.")
