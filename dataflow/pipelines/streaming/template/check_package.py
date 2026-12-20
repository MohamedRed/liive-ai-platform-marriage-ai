"""Build a credential-free graph using the file the Flex launcher actually executes."""
from pathlib import Path

from apache_beam.options.pipeline_options import GoogleCloudOptions, SetupOptions
from launch import run_streaming_pipeline


def graph():
    root = Path(__file__).resolve().parent
    setup = str(root / "setup.py")
    requirements = str(root / "requirements.txt")
    topic = "projects/demo-jm-routing/topics/profile-updates"
    pipeline = run_streaming_pipeline([
        "--runner=DirectRunner", "--project=demo-jm-routing", "--region=us-central1",
        "--job_name=jm-package-check", "--temp_location=gs://demo-jm-routing/temp",
        "--staging_location=gs://demo-jm-routing/staging",
        "--service_account_email=check@demo-jm-routing.iam.gserviceaccount.com",
        f"--requirements_file={requirements}", f"--setup_file={setup}",
        f"--user_profile_updated_pubsub_topic={topic}",
        "--delayed_matching_pubsub_topic=projects/demo-jm-routing/topics/delayed",
        "--pinecone_index=unused", "--pinecone_region=unused", "--pdf_bucket=demo-jm-routing",
        "--notification_function_url=https://example.invalid/notifications",
        "--voice_agent_function_url=https://example.invalid/voice",
        "--dlq_gcs_path=gs://demo-jm-routing/errors",
    ], build_only=True)
    cloud = pipeline.options.view_as(GoogleCloudOptions)
    if (cloud.project, cloud.region, cloud.job_name) != ("demo-jm-routing", "us-central1", "jm-package-check"):
        raise RuntimeError("Launcher-owned options were changed")
    options = pipeline.options.view_as(SetupOptions)
    if options.setup_file != setup or options.requirements_file != requirements:
        raise RuntimeError("Beam worker dependencies were not forwarded")
    spec = pipeline.to_runner_api()
    names = {transform.unique_name for transform in spec.components.transforms.values()}
    if "RunAdaptiveUserTimers" not in names or "AssignMatchingRefreshWindows" in names:
        raise RuntimeError("Unexpected matching consumer")
    if topic.encode() not in spec.SerializeToString():
        raise RuntimeError("Missing immediate Pub/Sub input")
    print("Packaged adaptive graph, Pub/Sub input and worker dependencies verified.")


if __name__ == "__main__":
    graph()
