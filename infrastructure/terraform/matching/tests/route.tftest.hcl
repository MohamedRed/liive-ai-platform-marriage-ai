mock_provider "google" {}

variables {
  project_id = "demo-jm-routing"
  topic_name = "profile-updates"
  publisher_accounts = {
    answer = "answer-writer@demo-jm-routing.iam.gserviceaccount.com"
    retry  = "retry-writer@demo-jm-routing.iam.gserviceaccount.com"
  }
}

run "same_route_and_scoped_publishers" {
  command = plan

  assert {
    condition = (
      output.functions_environment.USER_PROFILE_UPDATED_PUBSUB_TOPIC == "projects/${output.streaming_environment.PROJECT_ID}/topics/${output.streaming_environment.IMMEDIATE_TOPIC}" &&
      output.streaming_environment.ADAPTIVE_REFRESH_LIVE == "true" &&
      output.functions_environment.ADAPTIVE_REFRESH_LIVE == "true"
    )
    error_message = "The publishers and the worker must share the same adaptive route."
  }

  assert {
    condition = (
      google_pubsub_topic.immediate.project == var.project_id &&
      google_pubsub_topic.immediate.name == var.topic_name &&
      length(google_pubsub_topic_iam_member.publisher) == 2 &&
      alltrue([for email in values(var.publisher_accounts) :
        google_pubsub_topic_iam_member.publisher[email].project == var.project_id &&
        google_pubsub_topic_iam_member.publisher[email].topic == var.topic_name &&
        google_pubsub_topic_iam_member.publisher[email].role == "roles/pubsub.publisher" &&
        google_pubsub_topic_iam_member.publisher[email].member == "serviceAccount:${email}"
      ])
    )
    error_message = "Only the requested publishers should get publish access on this topic."
  }
}

run "shared_runtime_identity" {
  command = plan
  variables {
    publisher_accounts = {
      answer = "shared-writer@demo-jm-routing.iam.gserviceaccount.com"
      retry  = "shared-writer@demo-jm-routing.iam.gserviceaccount.com"
    }
  }
  assert {
    condition     = length(google_pubsub_topic_iam_member.publisher) == 1
    error_message = "Two functions sharing an identity should have one IAM entry."
  }
}

run "reject_foreign_retry" {
  command = plan
  variables {
    publisher_accounts = {
      answer = "answer-writer@demo-jm-routing.iam.gserviceaccount.com"
      retry  = "retry-writer@demo-foreign.iam.gserviceaccount.com"
    }
  }
  expect_failures = [var.publisher_accounts]
}

run "reject_public_access" {
  command = plan
  variables {
    publisher_accounts = {
      answer = "allUsers"
      retry  = "retry-writer@demo-jm-routing.iam.gserviceaccount.com"
    }
  }
  expect_failures = [var.publisher_accounts]
}

run "reject_qualified_name" {
  command = plan
  variables {
    topic_name = "projects/other/topics/profile-updates"
  }
  expect_failures = [var.topic_name]
}

run "reject_reserved_name" {
  command = plan
  variables {
    topic_name = "goog-profile-updates"
  }
  expect_failures = [var.topic_name]
}

run "reject_invalid_project" {
  command = plan
  variables {
    project_id = "demo-invalid/"
  }
  expect_failures = [var.project_id]
}
