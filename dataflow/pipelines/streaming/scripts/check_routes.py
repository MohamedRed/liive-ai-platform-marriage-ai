"""Compare the deployed publisher and retry handler with the requested Dataflow route."""
from __future__ import annotations

import argparse
import re
import subprocess

HANDLERS = ("marriageFunctions-updateUserAnswers", "marriageFunctions-republishPendingMatchingEvents")
ENV = "serviceConfig.environmentVariables."
FORMAT = "value(state," + ENV + "USER_PROFILE_UPDATED_PUBSUB_TOPIC," + ENV + "ADAPTIVE_REFRESH_LIVE)"


def topic_path(project: str, topic: str) -> str:
    prefix = f"projects/{project}/topics/"
    name = topic.removeprefix(prefix)
    if not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_.~%+-]{2,254}", name) or name.startswith("goog"):
        raise ValueError("Expected a valid Pub/Sub topic in the selected project")
    return prefix + name


def check_routes(project: str, region: str, immediate: str, delayed: str, adaptive: str) -> None:
    expected = topic_path(project, immediate)
    if expected == topic_path(project, delayed):
        raise ValueError("Immediate and delayed topics must be distinct")
    for name in HANDLERS:
        response = subprocess.run([
            "gcloud", "functions", "describe", name, "--v2", "--project", project,
            "--region", region, "--format", FORMAT,
        ], capture_output=True, text=True, timeout=30, check=False)
        if response.returncode:
            raise ValueError(f"Cannot verify deployed route for {name}")
        fields = response.stdout.rstrip("\r\n").split("\t")
        if len(fields) not in (2, 3) or fields[0] != "ACTIVE":
            raise ValueError(f"Missing or inactive publisher configuration for {name}")
        # Match the existing Functions default for an unset or empty flag.
        mode = fields[2] if len(fields) == 3 and fields[2] else "true"
        if topic_path(project, fields[1]) != expected or mode != adaptive:
            raise ValueError(f"Topic or adaptive mode mismatch for {name}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("project", "region", "immediate", "delayed"):
        parser.add_argument("--" + key, required=True)
    parser.add_argument("--adaptive", choices=("true", "false"), required=True)
    args = parser.parse_args()
    try:
        check_routes(**vars(args))
    except (OSError, subprocess.TimeoutExpired, ValueError) as exc:
        parser.error(str(exc))
    print("Both deployed Functions routes agree with the requested matching consumer.")
