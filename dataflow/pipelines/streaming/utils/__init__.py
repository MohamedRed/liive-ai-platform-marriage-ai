import logging
# Shared utility functions for the pipeline.

def access_secret(project_id: str, secret_name: str) -> str:
    """Fetch secret from GCP Secret Manager"""
    # Import here to avoid making secretmanager a top-level dependency everywhere
    try:
        from google.cloud import secretmanager
        client = secretmanager.SecretManagerServiceClient()
        name = f"projects/{project_id}/secrets/{secret_name}/versions/latest"
        response = client.access_secret_version(request={"name": name})
        return response.payload.data.decode("UTF-8")
    except Exception:
        logging.getLogger(__name__).error("Worker secret access failed")
        raise RuntimeError("Worker secret access failed") from None
