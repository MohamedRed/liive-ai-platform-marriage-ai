"""Release checks for the routing contract, package boundary and deploy commands."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from dataflow.pipelines.streaming.common.delivery import validate_callback
from dataflow.pipelines.streaming.scripts import check_routes, stage_template
from dataflow.pipelines.streaming.scripts.deploy_iam import REQUIRED_WORKER_PROJECT_ROLES, direct_roles

ROOT = Path(__file__).resolve().parents[1]
PROJECT = "demo-jm-routing"
TOPIC = "profile-updates"
PATH = f"projects/{PROJECT}/topics/{TOPIC}"


def describe(topic=TOPIC, mode="true", state="ACTIVE", code=0, account="sender@demo-jm-routing.iam.gserviceaccount.com"):
    return subprocess.CompletedProcess([], code, f"{state}\t{account}\t{topic}\t{mode}\n")


def permission(state="CAN_ACCESS", code=0):
    return subprocess.CompletedProcess([], code, state)


class RoutingTests(unittest.TestCase):
    def check(self, first, second, mode="true"):
        with patch.object(check_routes.subprocess, "run", side_effect=[first, second] + [permission()] * 2) as command:
            check_routes.check_routes(PROJECT, "us-central1", TOPIC, "delayed", mode)
            calls = [call.args[0] for call in command.call_args_list]
            self.assertTrue(all("--v2" in args for args in calls[:2]))
            self.assertEqual([args[3] for args in calls[:2]], list(check_routes.HANDLERS))
            self.assertEqual(len(calls), 4)
            for args in calls[2:]:
                self.assertIn(f"//pubsub.googleapis.com/{PATH}", args)
                self.assertIn("pubsub.topics.publish", args)

    def test_both_publishers_match_the_same_namespace_and_mode(self):
        self.check(describe(PATH), describe(mode=""))
        self.check(describe(mode="false"), describe(PATH, "false"), "false")

    def test_check_publisher_identities_and_refuse_unknown_access(self):
        accounts = [f"{name}@demo-jm-routing.iam.gserviceaccount.com" for name in ("live", "retry")]
        responses = [describe(account=account) for account in accounts]
        for denied in (permission("CANNOT_ACCESS"), permission("UNKNOWN_INFO"), permission("", 1)):
            for position in range(2):
                checks = [permission(), permission()]
                checks[position] = denied
                with patch.object(check_routes.subprocess, "run", side_effect=responses + checks) as command:
                    with self.assertRaisesRegex(ValueError, check_routes.HANDLERS[position]):
                        check_routes.check_routes(PROJECT, "us-central1", TOPIC, None, "true")
                    args = command.call_args.args[0]
                    self.assertEqual(args[args.index("--principal-email") + 1], accounts[position])

    def test_either_handler_can_block_a_misrouted_release(self):
        for result in (describe("unrelated"), describe(PATH.replace(PROJECT, "foreign")),
                       describe(mode="false"), describe(mode="unknown"), describe(state="FAILED"),
                       describe(code=1), describe(""), describe(account="")):
            with self.subTest(result=result):
                with self.assertRaises(ValueError):
                    self.check(result, describe())
                with self.assertRaises(ValueError):
                    self.check(describe(), result)

    def test_duplicate_or_cross_project_topics_fail_before_cloud_access(self):
        with patch.object(check_routes.subprocess, "run") as command:
            for delayed in (TOPIC, PATH, "projects/other/topics/delayed", "invalid/format"):
                with self.assertRaises(ValueError):
                    check_routes.check_routes(PROJECT, "us-central1", TOPIC, delayed, "true")
            command.assert_not_called()

    def test_legacy_rejects_ambiguous_callback_urls(self):
        validate_callback("https://service.invalid/notify")
        for value in (None, "http://example.invalid", "https://user@host/", "https://bad port/",
                      "https://host:0", "https://host:bad", "https://host/?private", "https://host/#bad"):
            with self.assertRaises(ValueError):
                validate_callback(value)

    def test_only_exact_and_unconditional_bindings_count(self):
        account = f"worker@{PROJECT}.iam.gserviceaccount.com"
        bindings = [
            {"role": "ok", "members": [f"serviceAccount:{account}"]},
            {"role": "conditional", "members": [f"serviceAccount:{account}"], "condition": {"expression": "false"}},
            {"role": "other", "members": [f"serviceAccount:other-{account}", f"user:{account}"]},
            {"role": "malformed", "members": f"serviceAccount:{account}"},
        ]
        for raw, expected in [(json.dumps({"bindings": bindings}), {"ok"}), ("bad policy", None), ("[]", None)]:
            with patch("subprocess.run", return_value=subprocess.CompletedProcess([], 0, raw)):
                self.assertEqual(direct_roles(["gcloud"], account), expected)

    def test_stage_includes_only_the_active_worker_and_build_inputs(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "context"
            stage_template.stage(target)
            self.assertEqual({x.name for x in target.iterdir()}, {
                "launch.py", "setup.py", "requirements.txt", "Dockerfile", "dataflow",
                "check_package.py", "runtime_smoke.py", "README.md",
            })
            package = target / "dataflow/pipelines/streaming"
            self.assertTrue((package / "transforms/live_refresh_scheduler.py").is_file())
            for path in package.rglob("*"):
                self.assertFalse(path.is_symlink())
                if path.is_file():
                    self.assertEqual(path.suffix, ".py")
                    self.assertNotIn(path.name, {"streaming_previous.py", "streaming_backup.py", "test_streaming.py"})
            with self.assertRaises(FileExistsError):
                stage_template.stage(target)


class DeployCommands(unittest.TestCase):
    def simulate(self, folder, digest, *, legacy=False, check=False, omit=(), fail=""):
        calls = folder / "calls"
        mock = folder / "gcloud"
        mock.write_text(r"""#!/bin/bash
echo "$*" >> "$CALLS"
if [[ -n "$FAIL" && "$*" == "$FAIL"* ]]; then echo "private diagnostic" >&2; exit 1; fi
if [[ "$FAIL" == drift && "$1" == functions && -f "$CALLS.built" ]]; then exit 1; fi
case "$1 $2" in
    'functions describe') printf 'ACTIVE\twriter@demo-jm-routing.iam.gserviceaccount.com\tuser-profile-updated\t%s\n' "$ADAPTIVE_REFRESH_LIVE" ;;
    'policy-intelligence troubleshoot-policy') echo CAN_ACCESS ;;
    'projects get-iam-policy') echo "$ROLES" ;;
    'projects describe') echo 12345 ;;
    'iam service-accounts') echo "$TOKENS" ;;
    'builds submit') test -f "$3/launch.py" || exit 1; touch "$CALLS.built"; echo "$DIGEST" ;;
esac
""")
        mock.chmod(0o755)
        (folder / "gsutil").symlink_to(mock)
        (folder / "python3").symlink_to(sys.executable)
        example = (ROOT / "deploy_flex_templates.env.example").read_text().splitlines()
        excluded = set(omit)
        if not legacy:
            excluded.update({"DELAYED_TOPIC", "TASKS_LOCATION", "DELAYED_MATCHING_QUEUE",
                             "NOTIFICATION_QUEUE", "VOICE_AGENT_QUEUE", "DELAYED_TASK_DELAY_SECONDS",
                             "NOTIFICATION_FUNCTION_URL", "VOICE_AGENT_FUNCTION_URL"})
        lines = [line.replace("your-project-id", PROJECT).replace("your-", "demo-")
                 .replace("example.com", "example.invalid") for line in example
                 if "=" in line and not line.startswith("#") and line.split("=")[0] not in excluded]
        config = folder / "test.env"
        config.write_text("\n".join(lines + ["ADAPTIVE_REFRESH_LIVE=" + ("false" if legacy else "true")]))
        roles = list(REQUIRED_WORKER_PROJECT_ROLES)
        if legacy:
            roles.extend(["roles/cloudtasks.enqueuer", "roles/pubsub.publisher"])
        env = dict(PATH=str(folder) + ":" + os.environ["PATH"], CALLS=str(calls), FAIL=fail,
                   DIGEST=digest, DEPLOY_CONFIG=str(config),
                   ROLES=json.dumps({"bindings": [
                       {"role": role, "members": [f"serviceAccount:dataflow-worker@{PROJECT}.iam.gserviceaccount.com"]}
                       for role in roles
                   ]}),
                   TOKENS=json.dumps({"bindings": [{
                       "role": "roles/iam.serviceAccountTokenCreator",
                       "members": ["serviceAccount:service-12345@gcp-sa-cloudtasks.iam.gserviceaccount.com"],
                   }]}))
        command = ["bash", str(ROOT / "deploy_flex_templates.sh")]
        result = subprocess.run(command + (["--check-only"] if check else []),
                                env=env, text=True, capture_output=True, timeout=25)
        return result, calls.read_text().splitlines() if calls.exists() else []

    def test_preflight_is_read_only_and_selects_just_the_active_resources(self):
        for legacy in (False, True):
            with tempfile.TemporaryDirectory() as temp:
                result, calls = self.simulate(Path(temp), "", legacy=legacy, check=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                for action in ("services enable", "cp ", "mb ", "artifacts repositories create",
                               "builds submit", "dataflow flex-template"):
                    self.assertFalse(any(c.startswith(action) for c in calls))
                self.assertTrue(any(c.startswith("projects get-iam-policy") for c in calls))
                self.assertEqual(sum(c.startswith("tasks queues describe") for c in calls), 3 if legacy else 0)
                self.assertEqual(sum(c.startswith("pubsub topics describe") for c in calls), 2 if legacy else 1)
                self.assertEqual(any(c.startswith("projects describe") for c in calls), legacy)
                self.assertEqual(any("service-accounts get-iam-policy" in c for c in calls), legacy)

    def test_failed_checks_stop_before_mutations_and_do_not_echo_cli_errors(self):
        for failed in ("policy-intelligence", "pubsub topics describe", "ls gs://", "projects get-iam-policy"):
            with tempfile.TemporaryDirectory() as temp:
                result, calls = self.simulate(Path(temp), "", fail=failed)
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn("private diagnostic", result.stdout + result.stderr)
                self.assertFalse(any(c.startswith(("services enable", "mb ", "builds submit")) for c in calls))

    def test_legacy_requires_both_callbacks_and_delayed_delivery(self):
        for missing in ("DELAYED_TOPIC", "VOICE_AGENT_FUNCTION_URL", "NOTIFICATION_FUNCTION_URL"):
            with tempfile.TemporaryDirectory() as temp:
                result, calls = self.simulate(Path(temp), "", legacy=True, omit=[missing])
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(missing, result.stderr)
                self.assertEqual(calls, [])
        with tempfile.TemporaryDirectory() as temp:
            result, calls = self.simulate(Path(temp), "sha256:" + "a" * 64, legacy=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            run = next(c for c in calls if c.startswith("dataflow flex-template run"))
            for name in ("delayed_matching_pubsub_topic", "notification_function_url", "voice_agent_function_url"):
                self.assertIn("--parameters " + name + "=", run)

    def test_deploy_uses_the_verified_image_and_only_declared_parameters(self):
        with tempfile.TemporaryDirectory() as temp:
            digest = "sha256:" + "a" * 64
            result, calls = self.simulate(Path(temp), digest)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(all(c.startswith("functions describe ") for c in calls[:2]))
            build = next(c for c in calls if c.startswith("dataflow flex-template build"))
            self.assertIn("@" + digest, build)
            self.assertNotIn("--requirements-file", build)
            run = next(c for c in calls if c.startswith("dataflow flex-template run"))
            self.assertIn("--project " + PROJECT, run)
            for part in ("delayed_", "notification_", "voice_agent_", "tasks_location"):
                self.assertNotIn(part, run)
            supplied = {value.split("=")[0] for value in run.split("--parameters ")[1:]}
            params = json.loads((ROOT / "template_spec.json").read_text())["parameters"]
            self.assertLessEqual(supplied, {item["name"] for item in params})
            self.assertLessEqual({item["name"] for item in params if not item["isOptional"]}, supplied)

    def test_route_changed_while_building_never_starts_job(self):
        with tempfile.TemporaryDirectory() as temp:
            result, calls = self.simulate(Path(temp), "sha256:" + "a" * 64, fail="drift")
            self.assertNotEqual(result.returncode, 0)
            self.assertTrue(any(c.startswith("builds submit") for c in calls))
            self.assertFalse(any(c.startswith("dataflow flex-template run") for c in calls))

    def test_missing_config_or_unknown_option_is_an_error(self):
        for args in ([], ["--check"]):
            env = {"DEPLOY_CONFIG": "/unavailable/no-config.env", "PATH": os.environ["PATH"]}
            result = subprocess.run(["bash", str(ROOT / "deploy_flex_templates.sh"), *args],
                                    env=env, text=True, capture_output=True, timeout=5)
            self.assertEqual(result.returncode, 2)
            self.assertIn("Usage" if args else "DEPLOY_CONFIG", result.stderr)

    def test_missing_digest_never_starts_a_job(self):
        with tempfile.TemporaryDirectory() as temp:
            result, calls = self.simulate(Path(temp), "")
            self.assertNotEqual(result.returncode, 0)
            self.assertTrue(any(c.startswith("builds submit") for c in calls))
            self.assertFalse(any(c.startswith("dataflow flex-template") for c in calls))
