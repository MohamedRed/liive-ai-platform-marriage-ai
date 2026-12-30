# Confirmed-answer route

This module describes one immediate Pub/Sub topic for the adaptive consumer. It grants the two existing Gen 2 runtime identities permission to publish on that topic. If both functions share an identity, there is one grant. Other members are preserved. No project IAM, secrets, worker roles, subscriptions, service accounts, Functions or running jobs are managed here.

Use the actual user-managed service accounts of `marriageFunctions-updateUserAnswers` and `marriageFunctions-republishPendingMatchingEvents` from the same project. Default compute accounts and cross-project identities are outside this module's scope. A shared account also grants access to any other workload that uses it. Review that scope before adoption.

## Local validation

Run these commands from this directory. The pinned provider is downloaded during initialization. Validation uses mock provider plans with fictional values, without a backend, Google credentials or a deployment.

```sh
terraform fmt -check -recursive
terraform init -backend=false -input=false -lockfile=readonly
terraform validate
terraform test
```

## Adoption under separate release approval

1. Confirm the target project, existing route, function identities, topic retention settings and ownership of IAM bindings. Check for an existing authoritative IAM policy or binding that would conflict with individual grants. Resolve ownership before adoption. Keep state in the approved protected backend for that environment.
2. Supply `project_id`, short `topic_name` and `publisher_accounts` with `answer` and `retry` email addresses through controlled inputs. Keep project files and state out of Git. Import any existing topic and managed grants into the appropriate state first. Review differences including retention, encryption, labels, filters and storage regions. Stop on any unexplained change. The topic has a destroy guard.
3. Review both outputs together. Use `functions_environment` on both functions in the selected project and the three keys in `streaming_environment` in the matching release config. Neither output changes a running service. Check the actual deployed identities against the reviewed inputs.
4. Follow the [streaming preflight](../../../dataflow/README.md#2-check-streaming-delivery-before-a-release). Confirm there is only one matching consumer. Effective permission, worker access and confirmed-answer recovery still need separate staging verification.

The workflow runs mock tests only. It has no cloud identity or apply step.
