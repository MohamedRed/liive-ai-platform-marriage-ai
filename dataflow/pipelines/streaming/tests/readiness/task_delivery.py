from __future__ import annotations


from .support import read


class TaskDeliveryChecks:
    def test_firestore_match_writer_client_initialization_failures_are_tagged_not_raised(self):
        streaming_source = read("dataflow/pipelines/streaming/streaming.py")
        firestore_source = read("dataflow/pipelines/streaming/transforms/firestore_io.py")

        self.assertIn("class UpdateFirestoreDoFn", firestore_source)
        self.assertIn("UpdateFirestoreDoFn.ERROR_TAG", firestore_source)
        self.assertIn("WriteMatchesToFirestore", firestore_source)
        self.assertIn("setup_error_message", firestore_source)
        self.assertIn("UpdateFirestoreDoFn setup failed", firestore_source)
        self.assertIn("error_message = self.setup_error_message or \"UpdateFirestoreDoFn setup failed\"", firestore_source)
        self.assertIn(".with_outputs(UpdateFirestoreDoFn.ERROR_TAG, main=UpdateFirestoreDoFn.OUTPUT_TAG)", firestore_source)
        self.assertIn("write_match_errors | \"DLQ_WriteMatchErrors\" >> dlq_sink(\"WriteMatchErrors\")", streaming_source)
        self.assertIn("yield beam.pvalue.TaggedOutput(self.ERROR_TAG", firestore_source)
        self.assertNotIn("raise RuntimeError(\"Setup failed for UpdateFirestoreDoFn\")", firestore_source)
        self.assertNotIn("Firestore client initialization failed in UpdateFirestoreDoFn setup", firestore_source)
        self.assertNotIn("Firestore client not initialized in UpdateFirestoreDoFn", firestore_source)

    def test_cloud_tasks_side_effect_setup_failures_are_tagged_not_raised(self):
        streaming_source = read("dataflow/pipelines/streaming/streaming.py")
        scheduling_source = read("dataflow/pipelines/streaming/transforms/scheduling.py")

        self.assertIn("ScheduleDelayedMatchingDoFn.ERROR_TAG", scheduling_source)
        self.assertIn("HandleMatchActionsDoFn.ERROR_TAG", scheduling_source)
        self.assertIn(".with_outputs(ScheduleDelayedMatchingDoFn.ERROR_TAG, main=ScheduleDelayedMatchingDoFn.OUTPUT_TAG)", scheduling_source)
        self.assertIn(".with_outputs(HandleMatchActionsDoFn.ERROR_TAG, main=HandleMatchActionsDoFn.OUTPUT_TAG)", scheduling_source)
        self.assertIn("setup_error_message", scheduling_source)
        self.assertIn("ScheduleDelayedMatchingDoFn setup failed", scheduling_source)
        self.assertIn("HandleMatchActionsDoFn setup failed", scheduling_source)
        self.assertIn("error_message = self.setup_error_message or \"ScheduleDelayedMatchingDoFn setup failed\"", scheduling_source)
        self.assertIn("error_message = self.setup_error_message or \"HandleMatchActionsDoFn setup failed\"", scheduling_source)
        self.assertIn("schedule_errors | \"DLQ_ScheduleErrors\" >> dlq_sink(\"ScheduleErrors\")", streaming_source)
        self.assertIn("action_errors | \"DLQ_ActionErrors\" >> dlq_sink(\"ActionErrors\")", streaming_source)
        self.assertIn("yield beam.pvalue.TaggedOutput(self.ERROR_TAG", scheduling_source)
        self.assertNotIn("raise RuntimeError(\"Setup failed for ScheduleDelayedMatchingDoFn\")", scheduling_source)
        self.assertNotIn("raise RuntimeError(\"Setup failed for HandleMatchActionsDoFn\")", scheduling_source)
        self.assertNotIn("Failed ScheduleDelayedMatchingDoFn setup: {e}", scheduling_source)
        self.assertNotIn("Failed HandleMatchActionsDoFn setup: {e}", scheduling_source)
        self.assertNotIn("Clients not initialized in ScheduleDelayedMatchingDoFn", scheduling_source)
        self.assertNotIn("Clients not initialized in HandleMatchActionsDoFn", scheduling_source)

    def test_schedule_delayed_matching_missing_query_time_is_tagged_not_log_only(self):
        streaming_source = read("dataflow/pipelines/streaming/streaming.py")
        scheduling_source = read("dataflow/pipelines/streaming/transforms/scheduling.py")

        self.assertIn("if not query_time:", scheduling_source)
        self.assertIn('"error_message": f"ScheduleDelayedMatchingDoFn missing query_time for user {user_id}; using current time fallback"', scheduling_source)
        self.assertIn('"operation": "calculate_schedule_time"', scheduling_source)
        self.assertIn('"fallback_delay_seconds": self.delay_seconds', scheduling_source)
        self.assertIn('"user_id": user_id', scheduling_source)
        self.assertIn('"element": element', scheduling_source)
        self.assertIn("yield beam.pvalue.TaggedOutput(self.ERROR_TAG, {", scheduling_source)
        self.assertIn("schedule_timestamp = time.time() + self.delay_seconds", scheduling_source)
        self.assertIn("schedule_errors | \"DLQ_ScheduleErrors\" >> dlq_sink(\"ScheduleErrors\")", streaming_source)
        self.assertLess(
            scheduling_source.index('"error_message": f"ScheduleDelayedMatchingDoFn missing query_time for user {user_id}; using current time fallback"'),
            scheduling_source.index("schedule_timestamp = time.time() + self.delay_seconds"),
        )
        self.assertNotIn("No query_time found for user {user_id} in element. Using current time + delay for scheduling.", scheduling_source)

    def test_schedule_delayed_matching_tracking_write_failures_are_tagged_after_task_creation(self):
        streaming_source = read("dataflow/pipelines/streaming/streaming.py")
        scheduling_source = read("dataflow/pipelines/streaming/transforms/scheduling.py")

        self.assertIn("response = self.tasks_client.create_task(", scheduling_source)
        self.assertIn("task_tracking_ref = self.db.collection('delayed_matching_tasks').document(user_id)", scheduling_source)
        self.assertIn('"operation": "track_delayed_matching_task"', scheduling_source)
        self.assertIn('"task_name": response.name', scheduling_source)
        self.assertIn('"scheduled_timestamp": schedule_timestamp', scheduling_source)
        self.assertIn('"error_message": f"Failed to track delayed matching task for user {user_id}: {tracking_error}"', scheduling_source)
        self.assertIn("yield beam.pvalue.TaggedOutput(self.ERROR_TAG, {", scheduling_source)
        self.assertIn("yield element", scheduling_source)
        self.assertIn("schedule_errors | \"DLQ_ScheduleErrors\" >> dlq_sink(\"ScheduleErrors\")", streaming_source)
        self.assertLess(
            scheduling_source.index("response = self.tasks_client.create_task("),
            scheduling_source.index('"operation": "track_delayed_matching_task"'),
        )
        self.assertLess(
            scheduling_source.index('"operation": "track_delayed_matching_task"'),
            scheduling_source.index("# Yield the original element to allow further processing if needed"),
        )
        self.assertNotIn("Failed to schedule delayed matching task for user {user_id}: {str(e)}", scheduling_source[
            scheduling_source.index("task_tracking_ref = self.db.collection('delayed_matching_tasks').document(user_id)"):
            scheduling_source.index("# Yield the original element to allow further processing if needed")
        ])

    def test_handle_match_actions_validates_matches_shape_before_side_effects(self):
        streaming_source = read("dataflow/pipelines/streaming/streaming.py")
        scheduling_source = read("dataflow/pipelines/streaming/transforms/scheduling.py")

        self.assertIn("HandleMatchActionsDoFn.ERROR_TAG", scheduling_source)
        self.assertIn("matches = element.get('matches')", scheduling_source)
        self.assertIn("if not isinstance(matches, list):", scheduling_source)
        self.assertIn('"error_message": "Invalid matches shape for HandleMatchActionsDoFn"', scheduling_source)
        self.assertIn("if not all(isinstance(match, dict) for match in matches):", scheduling_source)
        self.assertIn('"error_message": "Invalid match item shape for HandleMatchActionsDoFn"', scheduling_source)
        self.assertIn("yield beam.pvalue.TaggedOutput(self.ERROR_TAG", scheduling_source)
        self.assertIn("action_errors | \"DLQ_ActionErrors\" >> dlq_sink(\"ActionErrors\")", streaming_source)
        self.assertLess(
            scheduling_source.index("if not isinstance(matches, list):"),
            scheduling_source.index("settings_ref = self.db.collection"),
        )
        self.assertLess(
            scheduling_source.index("if not all(isinstance(match, dict) for match in matches):"),
            scheduling_source.index("settings_ref = self.db.collection"),
        )

    def test_handle_match_actions_task_failures_are_tagged_not_log_only(self):
        streaming_source = read("dataflow/pipelines/streaming/streaming.py")
        scheduling_source = read("dataflow/pipelines/streaming/transforms/scheduling.py")

        self.assertIn("def _schedule_task(", scheduling_source)
        self.assertIn("return True, None", scheduling_source)
        self.assertIn("return False, {", scheduling_source)
        self.assertIn('"error_message": f"Failed to schedule {operation} task on queue {queue_name} for user {user_id}: {e}"', scheduling_source)
        self.assertIn('"operation": operation', scheduling_source)
        self.assertIn('"payload": payload', scheduling_source)
        self.assertIn("success, action_error = self._schedule_task(", scheduling_source)
        self.assertIn("if not success and action_error:", scheduling_source)
        self.assertIn('action_error["element"] = element', scheduling_source)
        self.assertIn("yield beam.pvalue.TaggedOutput(self.ERROR_TAG, action_error)", scheduling_source)
        self.assertIn('operation="schedule_match_notification"', scheduling_source)
        self.assertIn('operation="schedule_voice_agent_call"', scheduling_source)
        self.assertIn("action_errors | \"DLQ_ActionErrors\" >> dlq_sink(\"ActionErrors\")", streaming_source)
        self.assertNotIn("# Don't raise here, just log the failure for this specific action", scheduling_source)

    def test_handle_match_actions_availability_fallback_is_tagged_not_log_only(self):
        streaming_source = read("dataflow/pipelines/streaming/streaming.py")
        scheduling_source = read("dataflow/pipelines/streaming/transforms/scheduling.py")

        self.assertIn("def _check_notification_availability(self, prefs, user_id: str):", scheduling_source)
        self.assertIn("return True, None", scheduling_source)
        self.assertIn('"error_message": f"Notification availability check failed for user {user_id}: {e}"', scheduling_source)
        self.assertIn('"operation": "check_notification_availability"', scheduling_source)
        self.assertIn('"prefs": prefs', scheduling_source)
        self.assertIn("return True, {", scheduling_source)
        self.assertIn("is_available, availability_error = self._check_notification_availability(notification_prefs, user_id)", scheduling_source)
        self.assertIn("if availability_error:", scheduling_source)
        self.assertIn('availability_error["element"] = element', scheduling_source)
        self.assertIn("yield beam.pvalue.TaggedOutput(self.ERROR_TAG, availability_error)", scheduling_source)
        self.assertIn("action_errors | \"DLQ_ActionErrors\" >> dlq_sink(\"ActionErrors\")", streaming_source)
        self.assertNotIn("# Default to available on error to avoid blocking notifications due to bad settings", scheduling_source)

    def test_handle_match_actions_missing_settings_are_tagged_not_log_only(self):
        streaming_source = read("dataflow/pipelines/streaming/streaming.py")
        scheduling_source = read("dataflow/pipelines/streaming/transforms/scheduling.py")

        self.assertIn("if not user_settings_doc.exists:", scheduling_source)
        self.assertIn('"error_message": f"User settings missing for HandleMatchActionsDoFn user {user_id}"', scheduling_source)
        self.assertIn('"operation": "fetch_user_settings"', scheduling_source)
        self.assertIn('"user_id": user_id', scheduling_source)
        self.assertIn('"element": element', scheduling_source)
        self.assertIn("yield beam.pvalue.TaggedOutput(self.ERROR_TAG, {", scheduling_source)
        self.assertIn("yield element", scheduling_source)
        self.assertIn("action_errors | \"DLQ_ActionErrors\" >> dlq_sink(\"ActionErrors\")", streaming_source)
        self.assertLess(
            scheduling_source.index('"error_message": f"User settings missing for HandleMatchActionsDoFn user {user_id}"'),
            scheduling_source.index("yield element\n                return"),
        )
        self.assertNotIn("# Yield element anyway, as processing is done, just actions skipped", scheduling_source)
