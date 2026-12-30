"""The assistant has no database client, Firebase credentials or save tool."""
from __future__ import annotations

from pathlib import Path

from livekit.agents import Agent, function_tool

from interview import Interview

LANGUAGES = {"en": "English", "fr": "French", "ar": "Arabic", "sv": "Swedish"}
VOICES = ("Puck", "Charon", "Kore", "Fenrir", "Aoede", "Leda", "Orus", "Zephyr")
ROOT = Path(__file__).parent


def instructions() -> str:
    rules = (ROOT / "agent_instructions.txt").read_text(encoding="utf-8").strip()
    bank = (ROOT / "question_bank.txt").read_text(encoding="utf-8").strip()
    if not rules or not bank:
        raise ValueError("Interview materials missing")
    return rules + "\n\nOptional question bank\n" + bank


class Counselor(Agent):
    def __init__(self, interview: Interview, model_factory, language: str, voice: str = "Puck", chat_ctx=None):
        prompt = instructions() + f"\n\nBegin the interview in {LANGUAGES[language]}."
        super().__init__(instructions=prompt, llm=model_factory(voice), chat_ctx=chat_ctx)
        self.interview = interview
        self.model_factory = model_factory
        self.voice = voice
        self.language = language

    @function_tool
    async def propose_answer(self, section: str, question: str, answer: str, question_id: str = "") -> str:
        """Offer one editable draft for on-screen review. Use question_id only for an existing answer."""
        return await self.interview.propose(section, question, answer, question_id)

    @function_tool
    async def get_user_profile(self) -> str:
        """Read the participant's confirmed interview answers."""
        return await self.interview.request("interview_profile", {})

    @function_tool
    async def verify_identity(self) -> str:
        """Check current participant identity status for conversation only."""
        reply = await self.interview.request("verify_identity", {})
        return "true" if reply == "true" else "false"

    @function_tool
    async def show_profile_modal(self) -> str:
        """Show the participant their profile."""
        return await self.interview.request("update_profile", {})

    @function_tool
    async def show_profile_question(self, section: str, question_id: str) -> str:
        """Open a specific confirmed question in the profile."""
        return await self.interview.request("show_profile_question", {"section": section, "questionId": question_id})

    @function_tool
    async def show_matches(self) -> str:
        """Open the participant's matches on request."""
        return await self.interview.request("show_matches", {})

    @function_tool
    async def manage_wali(self, action: str) -> str:
        """Open wali management on request."""
        if action not in ("create", "update"):
            return "Invalid action"
        return await self.interview.request("manage_wali", {"action": action})

    @function_tool
    async def change_voice(self, new_voice_name: str):
        """Switch to Puck, Charon, Kore, Fenrir, Aoede, Leda, Orus or Zephyr."""
        if new_voice_name not in VOICES or self.interview.reviewing:
            return "Voice change unavailable"
        if self.voice == new_voice_name:
            return "Already using that voice"
        return Counselor(self.interview, self.model_factory, self.language, new_voice_name, self.chat_ctx.copy())
