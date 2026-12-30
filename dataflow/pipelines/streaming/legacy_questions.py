"""Legacy matching graph, questions stage."""

import apache_beam as beam
from .common.definitions import COLLECTIONS
from .transforms.common import DebugLogDoFn, FetchUserHistoryDoFn
from .transforms.next_question import (
    Layer1CandidateDoFn, Layer2CandidateDoFn, Layer3CandidateDoFn, Layer4CandidateDoFn,
)
from .transforms.next_question_input import FormatInputForLayer3, KeyLayer2Candidates


def build_questions(
    processed_profile_data, user_history_keyed, top_candidates_for_reranking,
    known_args, dlq_sink,
):
    user_info_collection = COLLECTIONS['USERS']['USER_INFO']
    qa_collection_name = COLLECTIONS['MARRIAGE']['QAS']
    layer1_candidates_tagged, layer1_errors = (
        processed_profile_data
        | "GenerateLayer1Candidates" >> beam.ParDo(Layer1CandidateDoFn(
            project_id=known_args.project,
            location=known_args.region, # Use region as location for Vertex
            qa_collection_name=qa_collection_name
        )).with_outputs(Layer1CandidateDoFn.OUTPUT_CANDIDATES_TAG, Layer1CandidateDoFn.OUTPUT_ERROR_TAG)
    )
    layer1_errors | "DLQ_Layer1Errors" >> dlq_sink("Layer1Errors")

    layer2_results = (
        processed_profile_data
        | "GenerateLayer2Candidates" >> beam.ParDo(Layer2CandidateDoFn(
            project_id=known_args.project,
            profiles_collection=user_info_collection
        )).with_outputs(Layer2CandidateDoFn.OUTPUT_ERROR_TAG, main='main')
    )
    layer2_keying_results = (
        layer2_results['main']
        | "KeyLayer2Candidates" >> KeyLayer2Candidates()
    )
    layer2_keying_results.error | "DLQ_Layer2KeyingErrors" >> dlq_sink("Layer2KeyingErrors")
    layer2_candidates_tagged = layer2_keying_results.main
    layer2_errors = layer2_results[Layer2CandidateDoFn.OUTPUT_ERROR_TAG]
    layer2_errors | "DLQ_Layer2Errors" >> dlq_sink("Layer2Errors")

    layer3_input_results = (
        top_candidates_for_reranking
        | "FormatInputForLayer3" >> FormatInputForLayer3()
    )
    layer3_input_results.error | "DLQ_Layer3InputErrors" >> dlq_sink("Layer3InputErrors")
    layer3_input = layer3_input_results.main
    layer3_input | "DebugLogLayer3Input" >> beam.ParDo(DebugLogDoFn("Layer3Input"))

    layer3_results = (
        layer3_input
        | "GenerateLayer3Candidates" >> beam.ParDo(Layer3CandidateDoFn(
            project_id=known_args.project,
            location=known_args.region, # Ensure location is passed if needed by LLM client
            profiles_collection=user_info_collection, # Pass relevant collections
            qa_collection_name=qa_collection_name
        )).with_outputs(Layer3CandidateDoFn.OUTPUT_CANDIDATES_TAG, Layer3CandidateDoFn.OUTPUT_ERROR_TAG)
    )
    layer3_errors = layer3_results[Layer3CandidateDoFn.OUTPUT_ERROR_TAG]
    layer3_candidates_tagged = layer3_results[Layer3CandidateDoFn.OUTPUT_CANDIDATES_TAG] # This is (user_id, list_of_L3_cands])

    layer3_errors | "DLQ_Layer3Errors" >> dlq_sink("Layer3Errors")
    layer3_candidates_tagged | "DebugLogLayer3Candidates" >> beam.ParDo(DebugLogDoFn("Layer3CandidatesOutput"))

    layer4_results = (
         user_history_keyed # Input is (user_id, list_of_qa_dicts)
         | "GenerateLayer4Candidates" >> beam.ParDo(Layer4CandidateDoFn(
             project_id=known_args.project
         )).with_outputs(Layer4CandidateDoFn.OUTPUT_CANDIDATES_TAG, Layer4CandidateDoFn.OUTPUT_ERROR_TAG)
    )
    layer4_candidates_tagged = layer4_results[Layer4CandidateDoFn.OUTPUT_CANDIDATES_TAG]
    layer4_errors = layer4_results[Layer4CandidateDoFn.OUTPUT_ERROR_TAG]
    layer4_errors | "DLQ_Layer4Errors" >> dlq_sink("Layer4Errors") # DLQ sink for layer 4

    all_candidates_and_history = (
        {
            Layer1CandidateDoFn.OUTPUT_CANDIDATES_TAG: layer1_candidates_tagged,
            Layer2CandidateDoFn.__name__: layer2_candidates_tagged,
            Layer3CandidateDoFn.OUTPUT_CANDIDATES_TAG: layer3_candidates_tagged,
            Layer4CandidateDoFn.OUTPUT_CANDIDATES_TAG: layer4_candidates_tagged,
            FetchUserHistoryDoFn.HISTORY_TAG: user_history_keyed,
        }
        | "CombineAllCandidatesAndHistory" >> beam.CoGroupByKey()
    )
    all_candidates_and_history | "DebugLogCombinedCandidates" >> beam.ParDo(DebugLogDoFn("CombinedCandidatesForNextQ"))
    return all_candidates_and_history
