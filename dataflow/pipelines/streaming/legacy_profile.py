"""Legacy matching graph, profile stage."""

import apache_beam as beam
from apache_beam.transforms.window import FixedWindows
from .common.definitions import COLLECTIONS
from .transforms.common import (
    ParseFirestoreTriggerEventDoFn, DebugLogDoFn, FetchUserHistoryDoFn, FetchFullQAsForUser,
)
from .transforms.profile_processing import ProcessAndValidateProfile
from .transforms.reranking import CalculateLyingScoreDoFn, UpdateLyingScoreDoFn
from .transforms.profile_summarization import GenerateAndStoreProfileSummary
from .transforms.lying_score_input import FormatForLyingScore
from .transforms.refresh_metrics import ObserveRefreshDoFn
from .transforms.adaptive_refresh import AnalyzeRefreshTiming


def build_profile(immediate_events, known_args, dlq_sink):
    user_info_collection = COLLECTIONS['USERS']['USER_INFO']
    qa_collection_name = COLLECTIONS['MARRIAGE']['QAS']
    profile_summaries_collection = COLLECTIONS['MARRIAGE_APP_SPECIFIC']['PROFILE_SUMMARIES']
    parsed_event_data, parsing_errors = (
         immediate_events
         | "ParseTriggerEvent" >> beam.ParDo(ParseFirestoreTriggerEventDoFn())
           .with_outputs(ParseFirestoreTriggerEventDoFn.OUTPUT_ERROR_TAG, main="main")
    )
    parsing_errors | "DLQ_ParsingErrors" >> dlq_sink("ParsingErrors")
    parsed_event_data = (
        parsed_event_data
        | "ObserveIncomingAnswers" >> beam.ParDo(ObserveRefreshDoFn("incoming_answers"))
        | "AssignMatchingRefreshWindows" >> beam.WindowInto(
            FixedWindows(known_args.matching_window_seconds), allowed_lateness=0
        )
    )
    parsed_event_data | "DebugLogParsedEvent" >> beam.ParDo(DebugLogDoFn("ParsedEventData"))

    processed_profile_results = (
        parsed_event_data # Contains user_id and potentially changed fields
        | "ProcessUserProfileData" >> ProcessAndValidateProfile(
            project_id=known_args.project,
            collection_name=user_info_collection
        )
    )
    processed_profile_results.error | "DLQ_ProfileProcessingErrors" >> dlq_sink("ProfileProcessingErrors")
    processed_profile_data = processed_profile_results.main

    processed_profile_data | "DebugLogProcessedProfile" >> beam.ParDo(DebugLogDoFn("ProcessedProfileData"))
    if known_args.adaptive_refresh_shadow == "true":
        processed_profile_data | "AdaptiveRefreshShadow" >> AnalyzeRefreshTiming()

    history_refresh_users = (
        processed_profile_data
        | "KeyHistoryRefreshUsers" >> beam.Map(lambda event: event["user_id"]).with_output_types(str)
        | "DistinctHistoryRefreshUsers" >> beam.Distinct()
        | "ObserveHistoryRefreshes" >> beam.ParDo(ObserveRefreshDoFn("history_refreshes"))
        | "HistoryRefreshRequest" >> beam.Map(lambda user_id: {"user_id": user_id})
    )
    user_history_results = (
        history_refresh_users
        | "FetchUserHistoryData" >> beam.ParDo(FetchUserHistoryDoFn(
            project_id=known_args.project,
            qa_collection_name=qa_collection_name
        )).with_outputs(FetchUserHistoryDoFn.ERROR_TAG, main='main')
    )
    user_history_results[FetchUserHistoryDoFn.ERROR_TAG] | "DLQ_UserHistoryErrors" >> dlq_sink("UserHistoryErrors")
    user_history_keyed = user_history_results['main']
    user_history_keyed | "DebugLogUserHistory" >> beam.ParDo(DebugLogDoFn("UserHistoryKeyed"))

    profile_with_qas_data, fetch_qas_errors = (
        processed_profile_data
        | "FetchFullQAs" >> FetchFullQAsForUser(
            project_id=known_args.project,
            qa_collection_name=qa_collection_name
        )
    )
    fetch_qas_errors | "DLQ_FetchQAsErrors" >> dlq_sink("FetchQAsErrors")
    profile_with_qas_data | "DebugLogProfileWithQAs" >> beam.ParDo(DebugLogDoFn("ProfileWithQAsData"))

    summary_results_tuple = (
        profile_with_qas_data # Input: (user_id, profile_data_dict_with_qas)
        | "GenerateAndStoreSummary" >> GenerateAndStoreProfileSummary(
            project_id=known_args.project,
            profile_summaries_collection=profile_summaries_collection,
        )
    )
    summary_results_tuple.generation_errors | "DLQ_SummaryGenerationErrors" >> dlq_sink("SummaryGenerationErrors")
    summary_results_tuple.storage_errors | "DLQ_SummaryStorageErrors" >> dlq_sink("SummaryStorageErrors")
    summary_results_tuple.main | "DebugLogStoredSummaries" >> beam.ParDo(DebugLogDoFn("StoredSummaries"))

    lying_score_input_results = (
        parsed_event_data
        | "FormatForLyingScore" >> FormatForLyingScore()
    )
    lying_score_input_results.error | "DLQ_LyingScoreInputErrors" >> dlq_sink("LyingScoreInputErrors")
    lying_score_input = lying_score_input_results.main

    lying_score_input | "DebugLogLyingScoreInput" >> beam.ParDo(DebugLogDoFn("LyingScoreInput"))

    calculated_lying_scores_results = (
        lying_score_input
        | "CalculateLyingScores" >> beam.ParDo(CalculateLyingScoreDoFn(project_id=known_args.project))
          .with_outputs(CalculateLyingScoreDoFn.OUTPUT_ERROR_TAG, main='main')
    )
    lying_score_errors = calculated_lying_scores_results[CalculateLyingScoreDoFn.OUTPUT_ERROR_TAG]
    lying_score_errors | "DLQ_LyingScoreErrors" >> dlq_sink("LyingScoreErrors")
    calculated_lying_scores = calculated_lying_scores_results.main
    calculated_lying_scores | "DebugLogCalculatedLyingScores" >> beam.ParDo(DebugLogDoFn("CalculatedLyingScores"))

    update_lying_score_results = ( # Sink operation
        calculated_lying_scores
        | "UpdateLyingScoresInProfile" >> beam.ParDo(UpdateLyingScoreDoFn(project_id=known_args.project))
          .with_outputs(UpdateLyingScoreDoFn.OUTPUT_ERROR_TAG, main='main')
    )
    update_lying_score_errors = update_lying_score_results[UpdateLyingScoreDoFn.OUTPUT_ERROR_TAG]
    update_lying_score_errors | "DLQ_UpdateLyingScoreErrors" >> dlq_sink("UpdateLyingScoreErrors")
    return processed_profile_data, user_history_keyed
