from __future__ import annotations

import ast
import json

from .support import REPO_ROOT, read


class DeploymentChecks:
    def test_streaming_runtime_smoke_covers_dataflow_import_dependencies(self):
        requirements = read("dataflow/pipelines/streaming/requirements.txt")
        smoke_path = REPO_ROOT / "dataflow/pipelines/streaming/scripts/runtime_smoke.py"
        self.assertTrue(smoke_path.exists(), "streaming runtime smoke script must exist")
        smoke_source = smoke_path.read_text()
        workflow = read(".github/workflows/backend-production-readiness.yml")
        readme = read("dataflow/README.md")

        self.assertIn("sentence-transformers", requirements)
        self.assertIn("REQUIRED_RUNTIME_MODULES", smoke_source)
        for module_name in (
            "apache_beam",
            "google.cloud.firestore",
            "google.cloud.tasks_v2",
            "google.cloud.storage",
            "google.cloud.secretmanager",
            "pinecone",
            "openai",
            "sentence_transformers",
            "PyPDF2",
        ):
            self.assertIn(module_name, smoke_source)
        self.assertIn("Run Dataflow streaming runtime smoke", workflow)
        self.assertIn("python3 dataflow/pipelines/streaming/scripts/runtime_smoke.py", workflow)
        self.assertIn("runtime_smoke.py", readme)

    def test_streaming_flex_template_dockerfile_installs_and_smokes_runtime_explicitly(self):
        dockerfile = read("dataflow/pipelines/streaming/Dockerfile")
        readme = read("dataflow/README.md")

        self.assertIn('ENV FLEX_TEMPLATE_PYTHON_REQUIREMENTS_FILE="${WORKDIR}/requirements.txt"', dockerfile)
        self.assertIn("pip install --no-cache-dir -r ${WORKDIR}/requirements.txt", dockerfile)
        self.assertLess(
            dockerfile.index('ENV FLEX_TEMPLATE_PYTHON_REQUIREMENTS_FILE="${WORKDIR}/requirements.txt"'),
            dockerfile.index("pip install --no-cache-dir -r ${WORKDIR}/requirements.txt"),
        )
        self.assertNotIn("-r $FLEX_TEMPLATE_PYTHON_REQUIREMENTS_FILE", dockerfile)
        self.assertIn('ENV FLEX_TEMPLATE_PYTHON_SETUP_FILE="${WORKDIR}/setup.py"', dockerfile)
        self.assertIn('ENV FLEX_TEMPLATE_PYTHON_PY_FILE="${WORKDIR}/launch.py"', dockerfile)
        self.assertIn("COPY ./dataflow ./dataflow", dockerfile)
        self.assertIn("python runtime_smoke.py", dockerfile)
        self.assertIn("python check_package.py", dockerfile)
        self.assertIn("pip download --no-cache-dir --dest /tmp/dataflow-requirements-cache -r ${WORKDIR}/requirements.txt", dockerfile)
        for line in dockerfile.splitlines():
            if line.lstrip().startswith(("COPY ", "RUN ")):
                self.assertNotIn(" #", line, f"Dockerfile instruction has inline shell-style comment: {line}")
        self.assertIn("Dockerfile runs `python runtime_smoke.py`", readme)

    def test_streaming_deploy_script_requires_external_config_without_baked_in_placeholders(self):
        deploy_script = read("dataflow/pipelines/streaming/deploy_flex_templates.sh")
        example_path = REPO_ROOT / "dataflow/pipelines/streaming/deploy_flex_templates.env.example"
        self.assertTrue(example_path.exists(), "streaming deploy env example must exist")
        example = example_path.read_text()

        self.assertIn("set -euo pipefail", deploy_script)
        self.assertIn("DEPLOY_CONFIG", deploy_script)
        self.assertIn("required_var()", deploy_script)
        self.assertIn("Streaming deploy config", deploy_script)
        self.assertNotIn("YOUR_", deploy_script)
        self.assertNotIn("your-", deploy_script)
        self.assertNotIn("*** REPLACE", deploy_script)
        self.assertNotIn('PROJECT_ID="marriage-ai-289c6"', deploy_script)
        self.assertNotIn('BUCKET_NAME="marriage-ai-289c6-dataflow-assets"', deploy_script)

        required_config_vars = (
            "PROJECT_ID",
            "REGION",
            "FUNCTIONS_REGION",
            "BUCKET_NAME",
            "ARTIFACT_REPO",
            "IMAGE_NAME_STREAMING",
            "IMAGE_TAG",
            "PINECONE_INDEX",
            "PINECONE_REGION",
            "TOP_K",
            "PDF_BUCKET",
            "PDF_INSTRUCTIONS_PATH",
            "TASKS_LOCATION",
            "DELAYED_MATCHING_QUEUE",
            "NOTIFICATION_QUEUE",
            "VOICE_AGENT_QUEUE",
            "NOTIFICATION_FUNCTION_URL",
            "VOICE_AGENT_FUNCTION_URL",
            "DELAYED_TASK_DELAY_SECONDS",
            "DATAFLOW_WORKER_SA",
            "IMMEDIATE_TOPIC",
            "DELAYED_TOPIC",
        )
        for var_name in required_config_vars:
            self.assertIn(f"required_var {var_name}", deploy_script)
            self.assertIn(f"{var_name}=", example)
        self.assertIn("deploy_flex_templates.env.example", read("dataflow/README.md"))

    def test_streaming_deploy_preflight_checks_worker_iam_permissions(self):
        preflight_source = read("dataflow/pipelines/streaming/scripts/preflight_deploy.py")
        readme = read("dataflow/README.md")

        self.assertIn("REQUIRED_WORKER_PROJECT_ROLES", preflight_source)
        for role_name in (
            "roles/dataflow.worker",
            "roles/datastore.user",
            "roles/pubsub.subscriber",
            "roles/pubsub.publisher",
            "roles/cloudtasks.enqueuer",
            "roles/secretmanager.secretAccessor",
            "roles/storage.objectAdmin",
            "roles/artifactregistry.reader",
        ):
            self.assertIn(role_name, preflight_source)
            self.assertIn(role_name, readme)
        self.assertIn("gcloud projects get-iam-policy", preflight_source)
        self.assertIn("worker-iam", preflight_source)
        self.assertIn("--skip-iam-checks", preflight_source)
        self.assertIn("IAM permissions", readme)
        self.assertIn("Dataflow worker service account", readme)

    def test_streaming_deploy_preflight_checks_cloud_tasks_token_creator(self):
        preflight_source = read("dataflow/pipelines/streaming/scripts/preflight_deploy.py")
        scheduling_source = read("dataflow/pipelines/streaming/transforms/scheduling.py")
        readme = read("dataflow/README.md")

        self.assertIn("tasks_v2.OAuthToken", scheduling_source)
        self.assertIn("tasks_v2.OidcToken", scheduling_source)
        self.assertIn("cloud_tasks_service_agent_email", preflight_source)
        self.assertIn("service-", preflight_source)
        self.assertIn("gcp-sa-cloudtasks.iam.gserviceaccount.com", preflight_source)
        self.assertIn("roles/iam.serviceAccountTokenCreator", preflight_source)
        self.assertIn("gcloud projects describe", preflight_source)
        self.assertIn("gcloud iam service-accounts get-iam-policy", preflight_source)
        self.assertIn("cloud-tasks-token-creator", preflight_source)
        self.assertIn("Cloud Tasks service agent", readme)
        self.assertIn("roles/iam.serviceAccountTokenCreator", readme)
        self.assertIn("OAuthToken", readme)
        self.assertIn("OidcToken", readme)

    def test_streaming_deploy_preflight_checks_required_runtime_resources(self):
        preflight_path = REPO_ROOT / "dataflow/pipelines/streaming/scripts/preflight_deploy.py"
        self.assertTrue(preflight_path.exists(), "streaming deploy preflight script must exist")
        preflight_source = preflight_path.read_text()
        deploy_script = read("dataflow/pipelines/streaming/deploy_flex_templates.sh")
        readme = read("dataflow/README.md")

        self.assertIn("REQUIRED_SECRET_NAMES", preflight_source)
        for secret_name in ("OPENAI_API_KEY", "PINECONE_API_KEY"):
            self.assertIn(secret_name, preflight_source)
        for resource_check in (
            "gcloud secrets describe",
            "gcloud pubsub topics describe",
            "gcloud tasks queues describe",
            "gcloud iam service-accounts describe",
            "gsutil ls",
            "urlparse",
            "PLACEHOLDER_TOKENS",
        ):
            self.assertIn(resource_check, preflight_source)
        self.assertNotIn("access_secret_version", preflight_source)
        self.assertIn("preflight_deploy.py", deploy_script)
        self.assertLess(deploy_script.index("preflight_deploy.py"), deploy_script.index("gcloud dataflow flex-template build"))
        for shell_variable in (
            "PROJECT_ID",
            "REGION",
            "FUNCTIONS_REGION",
            "DATAFLOW_WORKER_SA",
            "IMMEDIATE_TOPIC",
            "DELAYED_TOPIC",
            "TASKS_LOCATION",
            "DELAYED_MATCHING_QUEUE",
            "NOTIFICATION_QUEUE",
            "VOICE_AGENT_QUEUE",
            "PDF_BUCKET",
            "PDF_INSTRUCTIONS_PATH",
            "NOTIFICATION_FUNCTION_URL",
            "VOICE_AGENT_FUNCTION_URL",
        ):
            self.assertIn(f"${{{shell_variable}}}", deploy_script)
        self.assertIn("preflight_deploy.py", readme)
        self.assertIn("does not read or print secret values", readme)

    def test_streaming_flex_template_metadata_matches_required_parser_args(self):
        streaming_source = read("dataflow/pipelines/streaming/streaming.py")
        tree = ast.parse(streaming_source)
        required_args = set()
        for node in ast.walk(tree):
            if not (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "add_argument"
                and node.args
                and isinstance(node.args[0], ast.Constant)
                and isinstance(node.args[0].value, str)
                and node.args[0].value.startswith("--")
            ):
                continue
            required = any(
                keyword.arg == "required"
                and isinstance(keyword.value, ast.Constant)
                and keyword.value.value is True
                for keyword in node.keywords
            )
            if required:
                required_args.add(node.args[0].value.removeprefix("--"))

        template_spec = json.loads(read("dataflow/pipelines/streaming/template_spec.json"))
        template_parameter_names = {parameter["name"] for parameter in template_spec["parameters"]}
        deploy_script = read("dataflow/pipelines/streaming/deploy_flex_templates.sh")

        self.assertSetEqual(
            required_args,
            {
                "project",
                "region",
                "runner",
                "temp_location",
                "staging_location",
                "service_account_email",
                "requirements_file",
                "user_profile_updated_pubsub_topic",
                "delayed_matching_pubsub_topic",
                "pinecone_index",
                "pinecone_region",
                "pdf_bucket",
                "notification_function_url",
                "voice_agent_function_url",
                "dlq_gcs_path",
            },
        )
        supplied_by_launcher = {"runner", "project", "region", "requirements_file"}
        self.assertFalse(supplied_by_launcher & template_parameter_names)
        for key in supplied_by_launcher:
            self.assertNotIn(f"--parameters {key}=", deploy_script)
        required_args -= supplied_by_launcher
        self.assertTrue(
            required_args.issubset(template_parameter_names),
            f"template_spec.json missing required parser args: {sorted(required_args - template_parameter_names)}",
        )
        self.assertFalse(
            {"pubsub_topic", "dlq_bucket", "profiles_collection", "matches_collection"} & template_parameter_names,
            "template_spec.json must not advertise stale/non-parser parameter names",
        )
        for arg_name in required_args:
            self.assertIn(f'--parameters {arg_name}="', deploy_script)
        self.assertNotIn('--parameters profiles_collection="', deploy_script)
        self.assertNotIn('--parameters matches_collection="', deploy_script)
