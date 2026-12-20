"""Release checks for the routing contract, package boundary and deploy commands."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from dataflow.pipelines.streaming.scripts import check_routes, stage_template

ROOT = Path(__file__).resolve().parents[1]
PROJECT = "demo-jm-routing"
TOPIC = "profile-updates"
PATH = f"projects/{PROJECT}/topics/{TOPIC}"


def describe(topic=TOPIC, mode="true", state="ACTIVE", code=0):
    return subprocess.CompletedProcess([], code, f"{state}\t{topic}\t{mode}\n")


class RoutingTests(unittest.TestCase):
    def check(self, first, second, mode="true"):
        with patch.object(check_routes.subprocess, "run", side_effect=[first, second]) as command:
            check_routes.check_routes(PROJECT, "us-central1", TOPIC, "delayed", mode)
            self.assertTrue(all("--v2" in call.args[0] for call in command.call_args_list))
            self.assertEqual([call.args[0][3] for call in command.call_args_list], list(check_routes.HANDLERS))

    def test_both_publishers_match_the_same_namespace_and_mode(self):
        self.check(describe(PATH), describe(mode=""))
        self.check(describe(mode="false"), describe(PATH, "false"), "false")

    def test_either_handler_can_block_a_misrouted_release(self):
        for result in (describe("unrelated"), describe(PATH.replace(PROJECT, "foreign")),
                       describe(mode="false"), describe(mode="unknown"), describe(state="FAILED"),
                       describe(code=1), describe("")):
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
    def simulate(self, folder, digest):
        # The shell runs as written. Only the executable boundaries are simulated.
        calls = folder / "calls"
        mock = folder / "gcloud"
        mock.write_text("""#!/bin/bash
echo "$*" >> "$CALLS"
case "$1 $2" in
    'functions describe') printf 'ACTIVE\\tuser-profile-updated\\ttrue\\n' ;;
    'builds submit') test -f "$3/launch.py" || exit 1; echo "$DIGEST" ;;
esac
""")
        mock.chmod(0o755)
        (folder / "gsutil").symlink_to(mock)
        python = folder / "python3"
        python.write_text("""#!/bin/bash
if [[ "$1" == scripts/preflight_deploy.py ]]; then exit 0; fi
exec "$INTERPRETER" "$@"
""")
        python.chmod(0o755)
        env = dict(os.environ, PATH=str(folder) + ":" + os.environ["PATH"],
                   CALLS=str(calls), INTERPRETER=sys.executable, DIGEST=digest,
                   DEPLOY_CONFIG=str(ROOT / "deploy_flex_templates.env.example"))
        result = subprocess.run(["bash", str(ROOT / "deploy_flex_templates.sh")],
                                env=env, text=True, capture_output=True, timeout=25)
        return result, calls.read_text().splitlines()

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
            self.assertIn("--project your-project-id", run)
            supplied = {value.split("=")[0] for value in run.split("--parameters ")[1:]}
            params = json.loads((ROOT / "template_spec.json").read_text())["parameters"]
            self.assertLessEqual(supplied, {item["name"] for item in params})
            self.assertLessEqual({item["name"] for item in params if not item["isOptional"]}, supplied)

    def test_missing_digest_never_starts_a_job(self):
        with tempfile.TemporaryDirectory() as temp:
            result, calls = self.simulate(Path(temp), "")
            self.assertNotEqual(result.returncode, 0)
            self.assertTrue(any(c.startswith("builds submit") for c in calls))
            self.assertFalse(any(c.startswith("dataflow flex-template") for c in calls))
