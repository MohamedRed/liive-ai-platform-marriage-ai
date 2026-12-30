"""Legacy matching graph, selection stage."""

import apache_beam as beam
from .common.definitions import COLLECTIONS
from .transforms.common import DebugLogDoFn, FetchUserHistoryDoFn
from .transforms.reranking import RerankAndScoreMatches, CrossEncodeCandidates
from .transforms.next_question import (
    Layer1CandidateDoFn, Layer2CandidateDoFn, Layer3CandidateDoFn, Layer4CandidateDoFn,
    SelectBestQuestionDoFn, UpdateNextQuestionDoFn,
)
from .transforms.firestore_io import WriteMatchesToFirestore
from .transforms.final_eligibility import ApplyFinalMatchEligibilityGate
from .transforms.scheduling import ScheduleDelayedMatching, HandleMatchActions
from .transforms.match_percentage import CalculateAdjustedTopMatchPercentage
from .transforms.llm_rerank_input import PrepareForLLMRerank
from .transforms.final_selection_input import FlattenFinalSelectionInput
from .transforms.match_side_effect_input import FilterNonEmptyMatchesForSideEffects
from .transforms.refresh_metrics import ObserveRefreshDoFn, StampRefreshWindowDoFn


def build_selection(
    user_history_keyed, top_candidates_for_reranking, all_candidates_and_history,
    known_args, dlq_sink,
):
    user_info_collection = COLLECTIONS['USERS']['USER_INFO']
    matches_collection = COLLECTIONS['MARRIAGE']['MATCHES']
    profile_summaries_collection = COLLECTIONS['MARRIAGE_APP_SPECIFIC']['PROFILE_SUMMARIES']
    cross_encoded_candidates_results = (
        top_candidates_for_reranking
        | "CrossEncodeTopCandidates" >> CrossEncodeCandidates(
            project_id=known_args.project,
            profiles_collection=user_info_collection,
            profile_summaries_collection=profile_summaries_collection,
            model_name='cross-encoder/ms-marco-MiniLM-L-6-v2' # Explicitly set, can be arg later
        )
    )
    cross_encoded_candidates_results.error | "DLQ_CrossEncodeErrors" >> dlq_sink("CrossEncodeErrors")
    cross_encoded_candidates = cross_encoded_candidates_results.main
    cross_encoded_candidates | "DebugLogCrossEncodedCandidates" >> beam.ParDo(DebugLogDoFn("CrossEncodedCandidates"))

    CROSS_ENCODED_TAG = 'cross_encoded_candidates'
    USER_HISTORY_TAG = 'user_history_for_rerank'

    inputs_for_llm_rerank = (
        {
            CROSS_ENCODED_TAG: cross_encoded_candidates, # (triggering_user_id, list_of_candidates)
            USER_HISTORY_TAG: user_history_keyed      # (triggering_user_id, user_qas_list)
        }
        | "CoGroupForLLMRerank" >> beam.CoGroupByKey()
    )

    prepared_for_llm_rerank_results = (
        inputs_for_llm_rerank
        | "PrepareForLLMRerank" >> PrepareForLLMRerank(
            cross_encoded_tag=CROSS_ENCODED_TAG,
            user_history_tag=USER_HISTORY_TAG,
        )
    )
    prepared_for_llm_rerank_results.error | "DLQ_FormatForLLMRerankErrors" >> dlq_sink("FormatForLLMRerankErrors")
    prepared_for_llm_rerank = prepared_for_llm_rerank_results.main
    prepared_for_llm_rerank = (
        prepared_for_llm_rerank
        | "ObserveRerankRequests" >> beam.ParDo(ObserveRefreshDoFn("rerank_requests"))
    )

    prepared_for_llm_rerank | "DebugLogPreparedForLLMRerank" >> beam.ParDo(DebugLogDoFn("PreparedForLLMRerank"))

    reranked_matches_data_results = (
        prepared_for_llm_rerank
        | "RerankTopCandidatesWithLLM" >> RerankAndScoreMatches(
            project_id=known_args.project,
            profiles_collection=user_info_collection,
            pdf_bucket=known_args.pdf_bucket,
            pdf_instructions_path=known_args.pdf_instructions_path
        )
    )
    reranked_matches_data_results.error | "DLQ_LLMRerankingErrors" >> dlq_sink("LLMRerankingErrors")
    reranked_matches_data = reranked_matches_data_results.main # Get main output

    final_match_eligibility_results = (
        reranked_matches_data
        | "ApplyFinalMatchEligibilityGate" >> ApplyFinalMatchEligibilityGate(
            project_id=known_args.project
        )
    )
    final_match_eligibility_results.error | "DLQ_FinalMatchEligibilityErrors" >> dlq_sink("FinalMatchEligibilityErrors")
    final_eligible_matches_data = final_match_eligibility_results.main

    match_percentage_results = (
        final_eligible_matches_data # Authoritatively filtered before percentage calculation and side effects
        | "CalculateAdjustedTopMatchPercentage" >> CalculateAdjustedTopMatchPercentage()
    )
    match_percentage_results.error | "DLQ_MatchPercentageErrors" >> dlq_sink("MatchPercentageErrors")
    matches_with_percentage = match_percentage_results.main
    matches_with_percentage = (
        matches_with_percentage
        | "StampMatchRefreshWindow" >> beam.ParDo(StampRefreshWindowDoFn())
    )
    keyed_reranking_results = (
        matches_with_percentage
        | "KeyRerankingResultsForFinalSelection" >> beam.Map(
            lambda match_data: (match_data['user_id'], match_data)
        )
    )

    RERANKING_RESULTS_TAG = 'reranking_results'
    all_inputs_for_final_selection = (
        {

            'candidates_and_history_grouped': all_candidates_and_history, # (user_id, {tag: [values], ...})
            RERANKING_RESULTS_TAG: keyed_reranking_results # (user_id, reranked_match_data_dict)
        }
        | "CombineAllInputsForFinalSelection" >> beam.CoGroupByKey()
    )
    all_inputs_for_final_selection | "DebugLogCombinedForFinalSelect" >> beam.ParDo(DebugLogDoFn("CombinedForAllInputsFinalSelect"))

    flattened_input_results = (
        all_inputs_for_final_selection
        | "FlattenFinalSelectionInput" >> FlattenFinalSelectionInput(
            layer1_tag=Layer1CandidateDoFn.OUTPUT_CANDIDATES_TAG,
            layer2_tag=Layer2CandidateDoFn.__name__,
            layer3_tag=Layer3CandidateDoFn.OUTPUT_CANDIDATES_TAG,
            layer4_tag=Layer4CandidateDoFn.OUTPUT_CANDIDATES_TAG,
            history_tag=FetchUserHistoryDoFn.HISTORY_TAG,
            reranking_results_tag=RERANKING_RESULTS_TAG,
        )
    )
    flattened_input_results.error | "DLQ_FlattenFinalSelectionInputErrors" >> dlq_sink("FlattenFinalSelectionInputErrors")
    flattened_input_for_final_selection = flattened_input_results.main

    flattened_input_for_final_selection | "DebugLogFlattenedFinalSelect" >> beam.ParDo(DebugLogDoFn("FlattenedInputForFinalSelect"))

    selected_next_question_final, selection_errors_final = (
        flattened_input_for_final_selection  # Use the flattened input
        | "SelectBestNextQuestionFinalPass" >> beam.ParDo(SelectBestQuestionDoFn(
            project_id=known_args.project,
            location=known_args.region,
            reranking_results_tag=RERANKING_RESULTS_TAG # Pass the tag name
        ))
        .with_outputs(SelectBestQuestionDoFn.OUTPUT_ERROR_TAG, main='main')
    )
    selection_errors_final | "DLQ_SelectionErrorsFinalPass" >> dlq_sink("SelectionErrorsFinalPass") # Changed DLQ label

    _, update_next_q_errors = ( # This uses the final selected question
         selected_next_question_final
        | "StampQuestionRefreshWindow" >> beam.ParDo(StampRefreshWindowDoFn())
        | "ObserveQuestionRefreshes" >> beam.ParDo(ObserveRefreshDoFn("question_refreshes"))
        | "UpdateNextQuestionSuggestion" >> beam.ParDo(UpdateNextQuestionDoFn(
            project_id=known_args.project
        )).with_outputs(UpdateNextQuestionDoFn.OUTPUT_ERROR_TAG, main='main')
    )
    update_next_q_errors | "DLQ_UpdateNextQErrors" >> dlq_sink("UpdateNextQErrors")

    write_match_results = (
        matches_with_percentage # Use the result from Branch A
        | "WriteMatchesToFirestore" >> WriteMatchesToFirestore(
            project_id=known_args.project,
            collection_name=matches_collection
        )
    )
    write_match_errors = write_match_results.error
    write_match_errors | "DLQ_WriteMatchErrors" >> dlq_sink("WriteMatchErrors")
    successful_match_writes = write_match_results.main
    successful_match_writes = (
        successful_match_writes
        | "ObserveCommittedMatches" >> beam.ParDo(ObserveRefreshDoFn("committed_matches"))
    )

    side_effect_filter_results = (
        successful_match_writes
        | "FilterNonEmptyMatchesForSideEffects" >> FilterNonEmptyMatchesForSideEffects()
    )
    side_effect_filter_results.error | "DLQ_MatchSideEffectInputErrors" >> dlq_sink("MatchSideEffectInputErrors")
    non_empty_matches_for_side_effects = side_effect_filter_results.main

    schedule_results = (
        non_empty_matches_for_side_effects
        | "ScheduleDelayedMatching" >> ScheduleDelayedMatching(
             project_id=known_args.project,
             location=known_args.tasks_location,
             queue_name=known_args.delayed_matching_queue,
            topic_name=known_args.delayed_matching_pubsub_topic,
            delay_seconds=known_args.delayed_task_delay_seconds,
            service_account_email=known_args.service_account_email
         )
    )
    schedule_errors = schedule_results.error
    schedule_errors | "DLQ_ScheduleErrors" >> dlq_sink("ScheduleErrors")

    action_results = (
         non_empty_matches_for_side_effects
         | "HandleMatchActions" >> HandleMatchActions(
            project_id=known_args.project,
            location=known_args.tasks_location,
            notification_queue=known_args.notification_queue,
            voice_agent_queue=known_args.voice_agent_queue,
            notification_function_url=known_args.notification_function_url,
            voice_agent_function_url=known_args.voice_agent_function_url,
            service_account_email=known_args.service_account_email
         )
     )
    action_errors = action_results.error
    action_errors | "DLQ_ActionErrors" >> dlq_sink("ActionErrors")
