variable "project_id" {
  description = "Google Cloud project shared by the two Gen 2 functions and the adaptive worker."
  type        = string
  nullable    = false

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{4,28}[a-z0-9]$", var.project_id))
    error_message = "Supply a project ID, without a resource prefix."
  }
}

variable "topic_name" {
  description = "Short name of the immediate confirmed-answer topic."
  type        = string
  nullable    = false

  validation {
    condition     = can(regex("^[a-zA-Z][a-zA-Z0-9_.~%+-]{2,254}$", var.topic_name)) && !startswith(var.topic_name, "goog")
    error_message = "Supply a valid Pub/Sub name without a project path or reserved goog prefix."
  }
}

variable "publisher_accounts" {
  description = "Existing user-managed service accounts for updateUserAnswers and republishPendingMatchingEvents."
  type = object({
    answer = string
    retry  = string
  })
  nullable = false

  validation {
    condition = alltrue([
      for email in values(var.publisher_accounts) :
      can(regex("^[a-z][a-z0-9-]{4,28}[a-z0-9]@${var.project_id}[.]iam[.]gserviceaccount[.]com$", email))
    ])
    error_message = "Both publisher identities must be service accounts in the selected project."
  }
}

resource "google_pubsub_topic" "immediate" {
  project = var.project_id
  name    = var.topic_name

  lifecycle {
    prevent_destroy = true
  }
}

resource "google_pubsub_topic_iam_member" "publisher" {
  for_each = toset(values(var.publisher_accounts))

  project = var.project_id
  topic   = google_pubsub_topic.immediate.name
  role    = "roles/pubsub.publisher"
  member  = "serviceAccount:${each.value}"
}

output "functions_environment" {
  description = "Set on both publishers in the selected project. The Functions runtime supplies GCLOUD_PROJECT."
  value = {
    USER_PROFILE_UPDATED_PUBSUB_TOPIC = "projects/${var.project_id}/topics/${google_pubsub_topic.immediate.name}"
    ADAPTIVE_REFRESH_LIVE             = "true"
  }
}

output "streaming_environment" {
  description = "Non-secret route settings for the streaming deployment configuration."
  value = {
    PROJECT_ID            = var.project_id
    IMMEDIATE_TOPIC       = google_pubsub_topic.immediate.name
    ADAPTIVE_REFRESH_LIVE = "true"
  }
}
