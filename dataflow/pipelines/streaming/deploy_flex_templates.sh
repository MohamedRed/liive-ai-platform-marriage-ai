#!/bin/bash
set -euo pipefail

if (( $# > 1 )) || [[ $# -eq 1 && "$1" != "--check-only" ]]; then
    echo "Usage: deploy_flex_templates.sh [--check-only]" >&2
    exit 2
fi
readonly CHECK_ONLY="${1:-}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "${SCRIPT_DIR}"

if [[ -n "${DEPLOY_CONFIG+x}" && ! -f "${DEPLOY_CONFIG}" ]]; then
    echo "The selected DEPLOY_CONFIG file is unavailable." >&2
    exit 2
fi
DEPLOY_CONFIG="${DEPLOY_CONFIG:-${SCRIPT_DIR}/deploy_flex_templates.env}"
if [[ -f "${DEPLOY_CONFIG}" ]]; then
    echo "Streaming deploy config: ${DEPLOY_CONFIG}"
    set -a
    # shellcheck source=/dev/null
    source "${DEPLOY_CONFIG}"
    set +a
else
    echo "Streaming deploy config file not found at ${DEPLOY_CONFIG}; using environment only."
fi

required_var() {
    local name="$1"
    if [[ -z "${!name:-}" ]]; then
        echo "Missing required deploy config: ${name}. Set it in DEPLOY_CONFIG=${DEPLOY_CONFIG} or export it in the environment." >&2
        exit 2
    fi
}

required_var PROJECT_ID
required_var REGION
required_var FUNCTIONS_REGION
required_var BUCKET_NAME
required_var ARTIFACT_REPO
required_var IMAGE_NAME_STREAMING
required_var IMAGE_TAG
required_var PINECONE_INDEX
required_var PINECONE_REGION
required_var TOP_K
required_var PDF_BUCKET
required_var PDF_INSTRUCTIONS_PATH
required_var DATAFLOW_WORKER_SA
required_var IMMEDIATE_TOPIC

MATCHING_WINDOW_SECONDS="${MATCHING_WINDOW_SECONDS:-15}"
if [[ ! "${MATCHING_WINDOW_SECONDS}" =~ ^[1-9][0-9]*$ ]]; then
    echo "MATCHING_WINDOW_SECONDS must be a positive integer." >&2
    exit 2
fi
ADAPTIVE_REFRESH_SHADOW="${ADAPTIVE_REFRESH_SHADOW:-false}"
if [[ "${ADAPTIVE_REFRESH_SHADOW}" != "true" && "${ADAPTIVE_REFRESH_SHADOW}" != "false" ]]; then
    echo "ADAPTIVE_REFRESH_SHADOW must be true or false." >&2
    exit 2
fi
ADAPTIVE_REFRESH_LIVE="${ADAPTIVE_REFRESH_LIVE:-true}"
ADAPTIVE_RERANK_MODEL="${ADAPTIVE_RERANK_MODEL:-gpt-6-luna}"
ADAPTIVE_RERANK_EFFORT="${ADAPTIVE_RERANK_EFFORT:-none}"
ADAPTIVE_RERANK_TEMPERATURE="${ADAPTIVE_RERANK_TEMPERATURE:-0.3}"
ADAPTIVE_RERANK_MAX_TOKENS="${ADAPTIVE_RERANK_MAX_TOKENS:-4096}"
if [[ "${ADAPTIVE_REFRESH_LIVE}" != "true" && "${ADAPTIVE_REFRESH_LIVE}" != "false" ]]; then
    echo "ADAPTIVE_REFRESH_LIVE must be true or false." >&2
    exit 2
fi
if [[ "${ADAPTIVE_REFRESH_LIVE}" == "true" && "${ADAPTIVE_REFRESH_SHADOW}" == "true" ]]; then
    echo "Live adaptive mode already learns automatically; disable the separate shadow flag." >&2
    exit 2
fi
STREAMING_METADATA="${STREAMING_METADATA:-template_spec.json}"
TEMPLATE_BUCKET_PATH="gs://${BUCKET_NAME}/dataflow/streaming"
IMAGE_PATH="${REGION}-docker.pkg.dev/${PROJECT_ID}/${ARTIFACT_REPO}/${IMAGE_NAME_STREAMING}:${IMAGE_TAG}"
TEMPLATE_SPEC_GCS_PATH="${TEMPLATE_BUCKET_PATH}/templates/streaming.json"
STAGING_LOCATION="${TEMPLATE_BUCKET_PATH}/staging"
TEMP_LOCATION="${TEMPLATE_BUCKET_PATH}/temp"
DLQ_GCS_PATH="${TEMPLATE_BUCKET_PATH}/dlq/"
# Only legacy matching schedules delayed publications and outbound actions.
route_args=()
resource_args=()
task_parameters=()
if [[ "${ADAPTIVE_REFRESH_LIVE}" == "false" ]]; then
    required_var DELAYED_TOPIC
    required_var TASKS_LOCATION
    required_var DELAYED_MATCHING_QUEUE
    required_var NOTIFICATION_QUEUE
    required_var VOICE_AGENT_QUEUE
    required_var NOTIFICATION_FUNCTION_URL
    required_var VOICE_AGENT_FUNCTION_URL
    required_var DELAYED_TASK_DELAY_SECONDS
    if [[ ! "${DELAYED_TASK_DELAY_SECONDS}" =~ ^[1-9][0-9]*$ ]]; then
        echo "DELAYED_TASK_DELAY_SECONDS must be a positive integer." >&2
        exit 2
    fi
    DELAYED_PUBSUB_TOPIC="projects/${PROJECT_ID}/topics/${DELAYED_TOPIC##*/}"
    route_args=(--delayed "${DELAYED_TOPIC}")
    resource_args=(
        --delayed-topic "${DELAYED_TOPIC}"
        --tasks-location "${TASKS_LOCATION}"
        --delayed-matching-queue "${DELAYED_MATCHING_QUEUE}"
        --notification-queue "${NOTIFICATION_QUEUE}"
        --voice-agent-queue "${VOICE_AGENT_QUEUE}"
        --notification-function-url "${NOTIFICATION_FUNCTION_URL}"
        --voice-agent-function-url "${VOICE_AGENT_FUNCTION_URL}"
    )
    task_parameters=(
        --parameters delayed_matching_pubsub_topic="${DELAYED_PUBSUB_TOPIC}"
        --parameters tasks_location="${TASKS_LOCATION}"
        --parameters delayed_matching_queue="${DELAYED_MATCHING_QUEUE}"
        --parameters notification_queue="${NOTIFICATION_QUEUE}"
        --parameters voice_agent_queue="${VOICE_AGENT_QUEUE}"
        --parameters notification_function_url="${NOTIFICATION_FUNCTION_URL}"
        --parameters voice_agent_function_url="${VOICE_AGENT_FUNCTION_URL}"
        --parameters delayed_task_delay_seconds="${DELAYED_TASK_DELAY_SECONDS}"
    )
fi

IMMEDIATE_PUBSUB_TOPIC="projects/${PROJECT_ID}/topics/${IMMEDIATE_TOPIC##*/}"
check_publisher_routes() {
    python3 scripts/check_routes.py \
        --project "${PROJECT_ID}" --region "${FUNCTIONS_REGION}" \
        --immediate "${IMMEDIATE_TOPIC}" "${route_args[@]}" --adaptive "${ADAPTIVE_REFRESH_LIVE}"
}
check_publisher_routes

echo "Running streaming deployment preflight checks..."
python3 scripts/preflight_deploy.py \
    --project "${PROJECT_ID}" --region "${REGION}" \
    --service-account-email "${DATAFLOW_WORKER_SA}" \
    --immediate-topic "${IMMEDIATE_TOPIC}" --adaptive "${ADAPTIVE_REFRESH_LIVE}" \
    --pdf-bucket "${PDF_BUCKET}" --pdf-instructions-path "${PDF_INSTRUCTIONS_PATH}" \
    --pinecone-index "${PINECONE_INDEX}" --pinecone-region "${PINECONE_REGION}" \
    "${resource_args[@]}"

if [[ "$CHECK_ONLY" == "--check-only" ]]; then
    echo "Read-only release checks finished."
    exit 0
fi

# ============================
# Step 1: Enable Required Services
# ============================

echo "Enabling required services..."
gcloud services enable dataflow.googleapis.com compute.googleapis.com logging.googleapis.com \
    storage.googleapis.com cloudresourcemanager.googleapis.com \
    artifactregistry.googleapis.com cloudbuild.googleapis.com \
    --project="${PROJECT_ID}"

# ============================
# Step 2: Create GCS Bucket
# ============================

echo "Creating Google Cloud Storage bucket if it doesn't exist..."
if gsutil ls -b "gs://${BUCKET_NAME}" > /dev/null 2>&1; then
    echo "Bucket gs://${BUCKET_NAME} already exists."
else
    gsutil mb -p "${PROJECT_ID}" -l "${REGION}" "gs://${BUCKET_NAME}"
    echo "Bucket gs://${BUCKET_NAME} created."
fi

# ============================
# Step 3: Create Artifact Registry Repository
# ============================

echo "Checking if Artifact Registry repository exists..."
if gcloud artifacts repositories describe "${ARTIFACT_REPO}" --location="${REGION}" --project="${PROJECT_ID}" > /dev/null 2>&1; then
    echo "Artifact Registry repository '${ARTIFACT_REPO}' already exists."
else
    echo "Creating Artifact Registry repository..."
    gcloud artifacts repositories create "${ARTIFACT_REPO}" \
        --repository-format=docker \
        --location="${REGION}" \
        --project="${PROJECT_ID}"
    echo "Artifact Registry repository created."
fi

# ============================
# Step 4: Create Folder Structures in GCS Bucket
# ============================

echo "Creating folder structure in the bucket..."
create_folder() {
    local folder_path=$1
    if gsutil ls "gs://${BUCKET_NAME}/${folder_path}/" > /dev/null 2>&1; then
        return
    fi
    local placeholder
    placeholder="$(mktemp)"
    gsutil cp "${placeholder}" "gs://${BUCKET_NAME}/${folder_path}/placeholder"
    rm -f "${placeholder}"
    echo "Created folder: gs://${BUCKET_NAME}/${folder_path}/"
}

create_folder "dataflow/streaming/templates"
create_folder "dataflow/streaming/temp"
create_folder "dataflow/streaming/staging"
create_folder "dataflow/streaming/dlq"

echo "Folder structures created."

BUILD_DIR="$(mktemp -d)"
trap 'rm -rf "$BUILD_DIR"' EXIT
python3 scripts/stage_template.py "$BUILD_DIR/context"
DIGEST="$(gcloud builds submit "$BUILD_DIR/context" --project "${PROJECT_ID}" \
    --region "${REGION}" --tag "${IMAGE_PATH}" --suppress-logs --format='value(results.images[0].digest)')"
if [[ ! "$DIGEST" =~ ^sha256:[0-9a-f]{64}$ ]]; then
    echo "Cloud Build did not return an image digest." >&2
    exit 1
fi
IMAGE_REF="${IMAGE_PATH%:*}@${DIGEST}"

echo "Building Streaming Flex Template from ${IMAGE_REF}..."
gcloud dataflow flex-template build "${TEMPLATE_SPEC_GCS_PATH}" \
    --project "${PROJECT_ID}" \
    --image "${IMAGE_REF}" \
    --sdk-language PYTHON \
    --metadata-file "${STREAMING_METADATA}"

echo "Streaming Flex Template built and uploaded to ${TEMPLATE_SPEC_GCS_PATH}."

# ============================
# Step 5: Run Template
# ============================

# Cloud Build may outlast a Functions rollout. Recheck before starting a job.
check_publisher_routes
echo "Running Streaming Flex Template..."
gcloud dataflow flex-template run "streaming-job-$(date +%Y%m%d-%H%M%S)" \
    --project "${PROJECT_ID}" \
    --template-file-gcs-location "${TEMPLATE_SPEC_GCS_PATH}" \
    --region "${REGION}" \
    --service-account-email "${DATAFLOW_WORKER_SA}" \
    --staging-location "${STAGING_LOCATION}" \
    --temp-location "${TEMP_LOCATION}" \
    --parameters temp_location="${TEMP_LOCATION}" \
    --parameters staging_location="${STAGING_LOCATION}" \
    --parameters service_account_email="${DATAFLOW_WORKER_SA}" \
    --parameters user_profile_updated_pubsub_topic="${IMMEDIATE_PUBSUB_TOPIC}" \
    --parameters pinecone_index="${PINECONE_INDEX}" \
    --parameters pinecone_region="${PINECONE_REGION}" \
    --parameters top_k="${TOP_K}" \
    --parameters matching_window_seconds="${MATCHING_WINDOW_SECONDS}" \
    --parameters adaptive_refresh_shadow="${ADAPTIVE_REFRESH_SHADOW}" \
    --parameters adaptive_refresh_live="${ADAPTIVE_REFRESH_LIVE}" \
    --parameters adaptive_rerank_model="${ADAPTIVE_RERANK_MODEL}" \
    --parameters adaptive_rerank_effort="${ADAPTIVE_RERANK_EFFORT}" \
    --parameters adaptive_rerank_temperature="${ADAPTIVE_RERANK_TEMPERATURE}" \
    --parameters adaptive_rerank_max_tokens="${ADAPTIVE_RERANK_MAX_TOKENS}" \
    --parameters pdf_bucket="${PDF_BUCKET}" \
    --parameters pdf_instructions_path="${PDF_INSTRUCTIONS_PATH}" \
    "${task_parameters[@]}" \
    --parameters dlq_gcs_path="${DLQ_GCS_PATH}"

echo "Streaming job started."

# ============================
# Step 6: Deployment Confirmation
# ============================

echo "Deployment script completed! Check the GCP console for job status."
echo "Template Spec: ${TEMPLATE_SPEC_GCS_PATH}"
