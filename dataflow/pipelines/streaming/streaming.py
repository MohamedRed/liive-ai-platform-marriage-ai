#!/usr/bin/env python
#
# Copyright 2024 Marriage AI
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0

"""Assemble exactly one matching consumer for a configured Pub/Sub topic."""

from __future__ import annotations

import argparse
import logging
from contextlib import nullcontext

import apache_beam as beam
from apache_beam.io.gcp.pubsub import PubsubMessage
from apache_beam.options.pipeline_options import PipelineOptions, StandardOptions

from .common.delivery import validate_callback, validate_topics
from .legacy_profile import build_profile
from .legacy_questions import build_questions
from .legacy_retrieval import build_retrieval
from .legacy_selection import build_selection
from .transforms.common import WriteToDLQFn
from .transforms.live_refresh_scheduler import build_live_refresh

logger = logging.getLogger(__name__)


def parse_pipeline_options(argv=None):
    """Parse command-line arguments and configure PipelineOptions."""
    parser = argparse.ArgumentParser(allow_abbrev=False)
    # Add arguments required by the pipeline transforms and execution
    parser.add_argument('--project', required=True, help='GCP project ID')
    parser.add_argument('--region', required=True, help='GCP region for Dataflow job')
    parser.add_argument('--runner', required=True, help='Beam Runner (e.g., DataflowRunner, DirectRunner)')
    parser.add_argument('--temp_location', required=True, help='GCS path for temporary files (gs://...)')
    parser.add_argument('--staging_location', required=True, help='GCS path for staging files (gs://...)')
    parser.add_argument('--service_account_email', required=True, help='Service account email for Dataflow worker')
    parser.add_argument('--requirements_file', required=True, help='Path to requirements.txt for Flex Template')

    # PubSub Topics
    parser.add_argument('--user_profile_updated_pubsub_topic', required=True, help='PubSub topic for immediate events (projects/.../topics/...) - triggered on QA update')
    parser.add_argument('--delayed_matching_pubsub_topic', help='Legacy mode only. PubSub topic for delayed matching events (projects/.../topics/...)')

    # Pinecone Config
    parser.add_argument('--pinecone_index', required=True, help='Pinecone index name')
    parser.add_argument('--pinecone_region', required=True, help='Pinecone region (environment, e.g., us-west1-gcp)')
    parser.add_argument('--top_k', type=int, default=20, help='Number of nearest neighbors to query from Pinecone (per statement)')
    parser.add_argument('--matching_window_seconds', type=int, default=15,
                        help='Event-time user refresh window (seconds); pilot default 15')
    parser.add_argument('--adaptive_refresh_shadow', choices=('true', 'false'), default='false',
                        help='Evaluate alternative refresh intervals without changing live scheduling')
    parser.add_argument('--adaptive_refresh_live', choices=('true', 'false'), default='true',
                        help='Use the exclusive, versioned adaptive timer consumer (default true; false selects legacy mode)')
    parser.add_argument('--adaptive_rerank_model', default='gpt-6-luna',
                        help='Bootstrap approved reranking model for the adaptive pilot')
    parser.add_argument('--adaptive_rerank_effort', default='none', choices=('none', 'low', 'medium'))
    parser.add_argument('--adaptive_rerank_temperature', type=float, default=0.3)
    parser.add_argument('--adaptive_rerank_max_tokens', type=int, default=4096)

    # Scoreboard Weights (New)
    parser.add_argument('--weight_preference_fulfillment', type=float, default=1.0, help='Weight for AP/PA matches in scoreboard')
    parser.add_argument('--weight_attribute_similarity', type=float, default=0.4, help='Weight for AA matches in scoreboard')

    # Reranking Config
    parser.add_argument('--pdf_bucket', required=True, help='GCS bucket containing the AI instructions PDF')
    parser.add_argument('--pdf_instructions_path', default='agent-instructions-1.0.pdf', help='Path to AI instructions PDF within the bucket')
    parser.add_argument('--rerank_top_n', type=int, default=10, help='Number of top candidates from scoreboard to rerank')

    # Scheduling Config
    parser.add_argument('--tasks_location', default='us-central1', help='Cloud Tasks location')
    parser.add_argument('--delayed_matching_queue', default='delayed-matching', help='Cloud Tasks queue for delayed matching')
    parser.add_argument('--notification_queue', default='match-notifications', help='Cloud Tasks queue for notifications')
    parser.add_argument('--voice_agent_queue', default='voice-agent-calls', help='Cloud Tasks queue for voice agent calls')
    parser.add_argument('--notification_function_url', help='Legacy mode only. URL for the notification Cloud Function/Run service')
    parser.add_argument('--voice_agent_function_url', help='Legacy mode only. URL for the voice agent Cloud Function/Run service')
    parser.add_argument('--delayed_task_delay_seconds', type=int, default=300, help='Delay for scheduled delayed matching task')

    # DLQ Config
    parser.add_argument('--dlq_gcs_path', required=True, help='GCS path prefix for Dead Letter Queue files (gs://...)')

    # Keep the arguments for potential overrides or different configurations if needed elsewhere,
    # but the pipeline logic will now primarily use the definitions.py constants.
    parser.add_argument('--profiles_collection_arg', default=None, help='[DEPRECATED - Use definitions.py] Firestore collection for user profiles')
    parser.add_argument('--matches_collection_arg', default=None, help='[DEPRECATED - Use definitions.py] Firestore collection for storing matches')

    known_args, pipeline_args = parser.parse_known_args(argv)
    try:
        immediate = validate_topics(
            known_args.project, known_args.user_profile_updated_pubsub_topic,
            known_args.delayed_matching_pubsub_topic, known_args.adaptive_refresh_live,
        )
        if immediate != known_args.user_profile_updated_pubsub_topic:
            raise ValueError("Supply the full immediate topic path")
        if known_args.adaptive_refresh_live == "false":
            if not known_args.delayed_matching_pubsub_topic.startswith("projects/"):
                raise ValueError("Supply the full delayed topic path")
            validate_callback(known_args.notification_function_url)
            validate_callback(known_args.voice_agent_function_url)
            if known_args.delayed_task_delay_seconds <= 0:
                raise ValueError("Legacy task delay must be positive")
    except ValueError as exc:
        parser.error(str(exc))
    if known_args.matching_window_seconds <= 0:
        parser.error('--matching_window_seconds must be positive')
    if known_args.adaptive_refresh_live == 'true' and known_args.adaptive_refresh_shadow == 'true':
        parser.error('Shadow-only analysis requires --adaptive_refresh_live=false; live adaptive mode already learns automatically')

    if known_args.adaptive_refresh_live == "true":
        from .utils.matching_policy import defaults_from_args
        try:
            defaults_from_args(known_args)
        except ValueError as exc:
            parser.error(str(exc))

    # Log if deprecated args are used
    if known_args.profiles_collection_arg:
        logger.warning("Argument --profiles_collection_arg is deprecated. Collection name is now sourced from common/definitions.py (COLLECTIONS['USERS']['USER_INFO']).")
    if known_args.matches_collection_arg:
        logger.warning("Argument --matches_collection_arg is deprecated. Collection name is now sourced from common/definitions.py (COLLECTIONS['MARRIAGE']['MATCHES']).")

    pipeline_options = PipelineOptions(
        pipeline_args,
        runner=known_args.runner,
        project=known_args.project,
        region=known_args.region,
        temp_location=known_args.temp_location,
        staging_location=known_args.staging_location,
        service_account_email=known_args.service_account_email,
        requirements_file=known_args.requirements_file,
        streaming=True
    )
    pipeline_options.view_as(StandardOptions).streaming = True

    logger.info("Streaming graph configured, adaptive=%s", known_args.adaptive_refresh_live)

    return known_args, pipeline_options

def run_streaming_pipeline(argv=None, *, build_only=False):
    """Build the streaming graph; optionally return it without starting a job.

    build_only exists for credential-free graph validation in CI.
    """
    known_args, pipeline_options = parse_pipeline_options(argv)

    pipeline = beam.Pipeline(options=pipeline_options)
    with (nullcontext(pipeline) if build_only else pipeline):
        def dlq_sink(label):
            # The caller supplies a unique outer transform label.
            return beam.ParDo(WriteToDLQFn(known_args.dlq_gcs_path, label))

        # --- Branch 1: Immediate Profile Updates (Triggered by Answer Update) ---
        immediate_events = (
            pipeline
            | "ReadImmediateEvents" >> beam.io.ReadFromPubSub(
                topic=known_args.user_profile_updated_pubsub_topic,
                with_attributes=True,
                id_label=None if known_args.adaptive_refresh_live == "true" else "event_id"
            ).with_output_types(PubsubMessage)
        )
        if known_args.adaptive_refresh_live == "true":
            # Exclusive alternative: no legacy event-time joins or destructive
            # cleanup stages run alongside generation-fenced refreshes.
            _, adaptive_decode_errors = build_live_refresh(immediate_events, known_args)
            adaptive_decode_errors | "DLQ_AdaptiveWakeupErrors" >> dlq_sink("AdaptiveWakeupErrors")
            return pipeline

        processed_profile_data, user_history_keyed = build_profile(immediate_events, known_args, dlq_sink)
        top_candidates_for_reranking = build_retrieval(processed_profile_data, known_args, dlq_sink)
        all_candidates_and_history = build_questions(
            processed_profile_data, user_history_keyed, top_candidates_for_reranking,
            known_args, dlq_sink,
        )
        build_selection(
            user_history_keyed, top_candidates_for_reranking, all_candidates_and_history,
            known_args, dlq_sink,
        )

    return pipeline

if __name__ == "__main__":
    run_streaming_pipeline()
