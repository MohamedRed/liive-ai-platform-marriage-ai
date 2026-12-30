"""Validated compatibility responses for both ranking paths."""
import json
import math
import time

from ..utils.model_inference import (
    DEFAULT_EFFORT, DEFAULT_TEMPERATURE, DEFAULT_MAX_TOKENS, chat_parameters, usage_record,
)


class CompatibilityRequest:
    def _get_compatibility_score_and_questions(self, source_profile_fmt: str, match_profile_fmt: str,
                                               cross_encoder_score: float | None = None,
                                               scoreboard_score: float | None = None,
                                               *,
                                               rerank_model=None, rerank_effort=DEFAULT_EFFORT,
                                               rerank_temperature=DEFAULT_TEMPERATURE,
                                               rerank_max_tokens=DEFAULT_MAX_TOKENS):
        self.last_request_metrics = None
        context = ""
        if scoreboard_score is not None:
            context += f"The initial system match score (from scoreboard) for this pair was: {scoreboard_score:.2f}.\n"
        if cross_encoder_score is not None:
            context += f"A cross-encoder model then refined this score to: {cross_encoder_score:.4f}.\n"

        prompt = f"""
        You are an AI assistant for a Muslim marriage platform. Your task is to evaluate the compatibility between two user profiles for marriage and suggest insightful follow-up questions.

        Analyze these two profiles for marriage compatibility based on Islamic values, personality, lifestyle, and goals. Use current answers. Never penalize a change of perspective or infer dishonesty from edits.
        {context}
        User Profile 1 (Source User):
        ---
        {source_profile_fmt}
        ---

        User Profile 2 (Potential Match):
        ---
        {match_profile_fmt}
        ---

        Instructions:
        1. Provide a final holistic compatibility score from 0 to 100, where 100 is highly compatible. Use all available information, including any previous scores provided in the context.
        2. Generate 3 concise, open-ended follow-up questions that User Profile 1 could ask User Profile 2 to clarify important areas, explore potential issues, or deepen understanding. Focus on questions related to:
            - Core religious practices and beliefs
            - Family values and expectations
            - Life goals and aspirations
            - Personality compatibility
            - Potential deal-breakers
        3. For each question, provide a brief rationale and categorize it into one section: religious_practice, family_values, education, personality, hobbies, lifestyle, goals.

        Provide your response ONLY in the following JSON format:
        {{ "score": <number between 0-100>, "suggested_questions": [ {{ "question": "<question text>", "rationale": "<why this question is important>", "section": "<relevant section>" }} ] }}
        """
        result_str = '[unavailable]'
        try:
            settings = chat_parameters({"rerank_model": rerank_model or self.model_name,
                "rerank_effort": rerank_effort, "rerank_temperature": rerank_temperature,
                "rerank_max_tokens": rerank_max_tokens})
            started = time.perf_counter()
            response = self.openai_client.chat.completions.create(
                **settings,
                messages=[
                    {"role": "system", "content": self.ai_instructions},
                    {"role": "user", "content": prompt}
                ],
                response_format={ "type": "json_object" }
            )
            choice = response.choices[0]
            if choice.finish_reason != "stop" or getattr(choice.message, "refusal", None):
                raise ValueError("Incomplete or refused ranking response")
            result_str = choice.message.content
            result = json.loads(result_str)
            if not isinstance(result, dict) or type(result.get("score")) not in (int, float):
                raise ValueError("Missing or invalid ranking score")
            score = float(result["score"])
            if not math.isfinite(score) or not 0 <= score <= 100:
                raise ValueError("Ranking score outside contract")
            questions = []
            raw_questions = result.get("suggested_questions")
            sections = {"religious_practice", "family_values", "education", "personality", "hobbies", "lifestyle", "goals"}
            if not isinstance(raw_questions, list) or len(raw_questions) > 3:
                raise ValueError("Invalid follow-up question list")
            for q in raw_questions:
                if (not isinstance(q, dict) or any(not isinstance(q.get(key), str) or not q[key].strip()
                        for key in ("question", "rationale", "section")) or q["section"] not in sections):
                    raise ValueError("Malformed follow-up question")
                questions.append({key: q[key] for key in ("question", "rationale", "section")})
            self.last_request_metrics = usage_record(response, settings["model"], time.perf_counter() - started)
            return score, questions, None
        except (ValueError, KeyError, json.JSONDecodeError) as e:
            error_message = "RerankMatchesDoFn compatibility LLM response parse failed: " + type(e).__name__
            self.logger.error("Could not parse the compatibility response")
            self.error_counter.inc()
            return 0, [], error_message
        except Exception as e:
             error_message = "RerankMatchesDoFn compatibility LLM call failed: " + type(e).__name__
             self.logger.error("Compatibility request failed")
             self.error_counter.inc()
             return 0, [], error_message
