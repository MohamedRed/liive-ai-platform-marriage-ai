#!/usr/bin/env python3
"""Preflight checks for the streaming Dataflow Flex Template deployment.

The checks validate configuration shape and cloud resource existence before the
expensive template build/job launch path. Secret checks only describe secret
metadata; this script does not read or print secret values.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[4]))

from dataflow.pipelines.streaming.common.delivery import validate_callback, validate_topics
from dataflow.pipelines.streaming.scripts.deploy_iam import (
    CheckResult, cloud_tasks_token_creator_check, worker_iam_checks,
)


REQUIRED_SECRET_NAMES: tuple[str, ...] = ("OPENAI_API_KEY", "PINECONE_API_KEY")
REQUIRED_COMMANDS: tuple[str, ...] = ("gcloud", "gsutil")
PLACEHOLDER_TOKENS: tuple[str, ...] = (
    "YOUR_",
    "your-",
    "your_",
    "example.com",
    "REPLACE",
    "REPLACE_WITH",
    "placeholder",
)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True)
    parser.add_argument("--region", required=True)
    parser.add_argument("--service-account-email", required=True)
    parser.add_argument("--immediate-topic", required=True)
    parser.add_argument("--adaptive", choices=("true", "false"), default="true")
    parser.add_argument("--delayed-topic")
    parser.add_argument("--tasks-location")
    parser.add_argument("--delayed-matching-queue")
    parser.add_argument("--notification-queue")
    parser.add_argument("--voice-agent-queue")
    parser.add_argument("--pdf-bucket", required=True)
    parser.add_argument("--pdf-instructions-path", required=True)
    parser.add_argument("--notification-function-url")
    parser.add_argument("--voice-agent-function-url")
    parser.add_argument("--pinecone-index", required=True)
    parser.add_argument("--pinecone-region", required=True)
    parser.add_argument(
        "--skip-cloud-checks",
        action="store_true",
        help="Only validate local command availability and placeholder/config shape.",
    )
    parser.add_argument(
        "--skip-iam-checks",
        action="store_true",
        help=(
            "Skip project-level Dataflow worker IAM role checks. Use only when "
            "least-privilege/resource-level IAM is verified separately."
        ),
    )
    return parser.parse_args(argv)


def has_placeholder(value: str) -> bool:
    return any(token.lower() in value.lower() for token in PLACEHOLDER_TOKENS)


def require_real_value(name: str, value: str | None) -> CheckResult:
    if not value or not value.strip():
        return CheckResult(name, False, "value is empty")
    if has_placeholder(value):
        return CheckResult(name, False, "value still looks like a placeholder")
    return CheckResult(name, True, "configured")


def require_url(name: str, value: str | None) -> CheckResult:
    base_result = require_real_value(name, value)
    if not base_result.ok:
        return base_result
    try:
        validate_callback(value)
    except ValueError as exc:
        return CheckResult(name, False, str(exc))
    return CheckResult(name, True, "valid URL shape")


def require_command(command: str) -> CheckResult:
    return CheckResult(
        f"command:{command}",
        shutil.which(command) is not None,
        "found" if shutil.which(command) is not None else "not found on PATH",
    )


def topic_resource(project: str, topic: str) -> str:
    return topic if topic.startswith("projects/") else f"projects/{project}/topics/{topic}"


def gcs_pdf_uri(bucket: str, path: str) -> str:
    return f"gs://{bucket.strip('/')}/{path.lstrip('/')}"


def run_cloud_check(name: str, command: list[str], *, command_hint: str) -> CheckResult:
    completed = subprocess.run(command, text=True, capture_output=True, check=False, timeout=30)
    if completed.returncode == 0:
        return CheckResult(name, True, "exists")
    return CheckResult(name, False, f"{command_hint} failed with exit {completed.returncode}")


def local_config_checks(args: argparse.Namespace) -> list[CheckResult]:
    checks = [require_command(command) for command in REQUIRED_COMMANDS]
    for name in ("project", "region", "service_account_email", "immediate_topic",
                 "pdf_bucket", "pdf_instructions_path", "pinecone_index", "pinecone_region"):
        checks.append(require_real_value(name, getattr(args, name)))
    try:
        validate_topics(args.project, args.immediate_topic, args.delayed_topic, args.adaptive)
    except ValueError as exc:
        checks.append(CheckResult("topics", False, str(exc)))
    if args.adaptive == "false":
        for name in ("delayed_topic", "tasks_location", "delayed_matching_queue",
                     "notification_queue", "voice_agent_queue"):
            checks.append(require_real_value(name, getattr(args, name)))
        for name in ("notification_function_url", "voice_agent_function_url"):
            checks.append(require_url(name, getattr(args, name)))
    return checks


def cloud_resource_checks(args: argparse.Namespace) -> list[CheckResult]:
    checks: list[CheckResult] = []

    for secret_name in REQUIRED_SECRET_NAMES:
        # gcloud secrets describe verifies metadata only; it never reads secret values.
        checks.append(
            run_cloud_check(
                f"secret:{secret_name}",
                ["gcloud", "secrets", "describe", secret_name, "--project", args.project],
                command_hint="gcloud secrets describe",
            )
        )

    topics = [("pubsub:immediate", args.immediate_topic)]
    if args.adaptive == "false":
        topics.append(("pubsub:delayed", args.delayed_topic))
    for label, topic in topics:
        checks.append(
            run_cloud_check(
                label,
                [
                    "gcloud",
                    "pubsub",
                    "topics",
                    "describe",
                    topic_resource(args.project, topic),
                    "--project",
                    args.project,
                ],
                command_hint="gcloud pubsub topics describe",
            )
        )

    queues = (args.delayed_matching_queue, args.notification_queue, args.voice_agent_queue)
    for queue_name in queues if args.adaptive == "false" else ():
        checks.append(
            run_cloud_check(
                f"tasks-queue:{queue_name}",
                [
                    "gcloud",
                    "tasks",
                    "queues",
                    "describe",
                    queue_name,
                    "--location",
                    args.tasks_location,
                    "--project",
                    args.project,
                ],
                command_hint="gcloud tasks queues describe",
            )
        )

    checks.append(
        run_cloud_check(
            "service-account",
            [
                "gcloud",
                "iam",
                "service-accounts",
                "describe",
                args.service_account_email,
                "--project",
                args.project,
            ],
            command_hint="gcloud iam service-accounts describe",
        )
    )
    checks.append(
        run_cloud_check(
            "instructions-pdf",
            ["gsutil", "ls", gcs_pdf_uri(args.pdf_bucket, args.pdf_instructions_path)],
            command_hint="gsutil ls",
        )
    )
    return checks


def print_results(results: list[CheckResult]) -> None:
    for result in results:
        status = "ok" if result.ok else "FAIL"
        print(f"[{status}] {result.name}: {result.detail}")


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    results = local_config_checks(args)
    if not args.skip_cloud_checks and all(result.ok for result in results):
        try:
            results.extend(cloud_resource_checks(args))
            if not args.skip_iam_checks:
                legacy = args.adaptive == "false"
                results.extend(worker_iam_checks(args.project, args.service_account_email, legacy=legacy))
                if legacy:
                    results.extend(cloud_tasks_token_creator_check(args.project, args.service_account_email))
        except (OSError, subprocess.TimeoutExpired):
            results.append(CheckResult("cloud", False, "Cloud check unavailable or timed out"))

    print_results(results)
    failures = [result for result in results if not result.ok]
    if failures:
        print(
            f"Streaming deploy preflight failed ({len(failures)} issue(s)). "
            "Fix config/resources before building or launching the template.",
            file=sys.stderr,
        )
        return 1

    print("Streaming deploy preflight passed. Secret values were not read or printed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
