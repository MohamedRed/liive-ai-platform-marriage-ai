"""Legacy matching graph, retrieval stage."""

import apache_beam as beam
from .common.definitions import COLLECTIONS
from .transforms.common import DebugLogDoFn
from .transforms.embedding import GenerateEmbeddingsForStatements
from .transforms.pinecone_ops import (
    DeleteStaleQuestionVectors, QueryMatchesFromPinecone, StoreIndividualEmbeddingsInPinecone,
)
from .transforms.scoreboard import WriteToScoreboard
from .transforms.scoreboard_cleanup import DeleteStaleScoreboardEvidence
from .transforms.scoreboard_candidates import FetchTopCandidatesFromScoreboard
from .transforms.answer_parsing import ParseAnswerIntoStatements
from .transforms.scoreboard_update_input import ExtractTriggeringUserIdAfterScoreboardUpdate


def build_retrieval(processed_profile_data, known_args, dlq_sink):
    match_candidate_scoreboard_collection = COLLECTIONS['MARRIAGE_APP_SPECIFIC']['MATCH_CANDIDATE_SCOREBOARD']
    parsed_statements_results = (
        processed_profile_data  # verified profiles only; preserves user_id/question_id/question_text/answer_text
        | "ParseAnswerToStatements" >> ParseAnswerIntoStatements(
              project_id=known_args.project
          )
    )
    parsed_statements_results.error | "DLQ_ParseStatementsErrors" >> dlq_sink("ParseStatementsErrors")
    parsed_statements_results.main | "DebugLogParsedStatementsElement" >> beam.ParDo(DebugLogDoFn("ParsedStatementsElement"))

    stale_scoreboard_cleanup_results = (
        parsed_statements_results.main
        | "DeleteStaleScoreboardEvidence" >> DeleteStaleScoreboardEvidence(
            project_id=known_args.project,
            collection_name=match_candidate_scoreboard_collection
        )
    )
    stale_scoreboard_cleanup_results.error | "DLQ_StaleScoreboardCleanupErrors" >> dlq_sink("StaleScoreboardCleanupErrors")

    stale_vector_cleanup_results = (
        stale_scoreboard_cleanup_results.main
        | "DeleteStaleQuestionVectors" >> DeleteStaleQuestionVectors(
            project_id=known_args.project,
            pinecone_region=known_args.pinecone_region,
            pinecone_index=known_args.pinecone_index
        )
    )
    stale_vector_cleanup_results.error | "DLQ_StaleVectorCleanupErrors" >> dlq_sink("StaleVectorCleanupErrors")

    statement_embedding_results = (
        stale_vector_cleanup_results.main
        | "GenerateStatementEmbeddings" >> GenerateEmbeddingsForStatements(
            project_id=known_args.project
          )
    )
    statement_embedding_results.error | "DLQ_StatementEmbeddingErrors" >> dlq_sink("StatementEmbeddingErrors")
    statement_embeddings = statement_embedding_results.main
    statement_embeddings | "DebugLogStatementEmbeddings" >> beam.ParDo(DebugLogDoFn("StatementEmbeddingsGenerated"))

    store_statement_embeddings_results = (
        statement_embeddings
        | "StoreStatementEmbeddings" >> StoreIndividualEmbeddingsInPinecone(
            project_id=known_args.project,
            pinecone_region=known_args.pinecone_region,
            pinecone_index=known_args.pinecone_index
        )
    )
    store_statement_embeddings_results.error | "DLQ_StoreStatementEmbeddingsErrors" >> dlq_sink("StoreStatementEmbeddingsErrors")
    store_statement_embeddings_results.main | "DebugLogStoredStatementEmbeddings" >> beam.ParDo(DebugLogDoFn("StoredStatementEmbeddings"))

    statement_match_hits_results = (
        store_statement_embeddings_results.main
        | "QueryStatementMatches" >> QueryMatchesFromPinecone(
            project_id=known_args.project,
            pinecone_region=known_args.pinecone_region,
            pinecone_index=known_args.pinecone_index,
            top_k=known_args.top_k
        )
    )
    statement_match_hits_results.error | "DLQ_StatementQueryErrors" >> dlq_sink("StatementQueryErrors")
    statement_match_hits_results.main | "DebugLogStatementMatchHits" >> beam.ParDo(DebugLogDoFn("StatementMatchHits"))

    scoreboard_update_results = (
        statement_match_hits_results.main
        | "UpdateMatchScoreboard" >> WriteToScoreboard(
            project_id=known_args.project,
            collection_name=match_candidate_scoreboard_collection,
            weight_preference_fulfillment=known_args.weight_preference_fulfillment,
            weight_attribute_similarity=known_args.weight_attribute_similarity
        )
    )
    scoreboard_update_results.error | "DLQ_ScoreboardUpdateErrors" >> dlq_sink("ScoreboardUpdateErrors")
    scoreboard_update_results.main | "DebugLogScoreboardUpdates" >> beam.ParDo(DebugLogDoFn("ScoreboardUpdatePColl")) # Debug the pass-through elements

    triggering_user_extraction_results = (
        scoreboard_update_results.main
        | "ExtractTriggeringUserIdAfterScoreboardUpdate" >> ExtractTriggeringUserIdAfterScoreboardUpdate()
    )
    triggering_user_extraction_results.error | "DLQ_ScoreboardTriggerUserExtractionErrors" >> dlq_sink("ScoreboardTriggerUserExtractionErrors")
    distinct_triggering_users = (
        triggering_user_extraction_results.main
        | "DistinctTriggeringUsersAfterScoreboardUpdate" >> beam.Distinct()
    )
    distinct_triggering_users | "DebugLogDistinctUsersForRerank" >> beam.ParDo(DebugLogDoFn("DistinctTriggeringUsersForRerank"))

    top_candidates_for_reranking_results = (
        distinct_triggering_users
        | "FetchTopCandidatesFromScoreboard" >> FetchTopCandidatesFromScoreboard(
             project_id=known_args.project,
            collection_name=match_candidate_scoreboard_collection,
            top_n=known_args.rerank_top_n
        )
    )
    top_candidates_for_reranking_results.error | "DLQ_FetchTopCandidatesErrors" >> dlq_sink("FetchCandidatesErrors") # Reused DLQ label for now

    top_candidates_for_reranking = top_candidates_for_reranking_results.main
    top_candidates_for_reranking | "DebugLogTopCandidatesForReranking" >> beam.ParDo(DebugLogDoFn("TopCandidatesForReranking"))
    return top_candidates_for_reranking
