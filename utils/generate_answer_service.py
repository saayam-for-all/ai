"""
Answer generation service using the configured model chain.
Python 3.14+ compatible.
"""

from utils.chat_service import GroqAnswerGenerationService


def generate_ai_answer(
    category: str,
    subject: str,
    description: str,
    location: str | None = None,
    gender: str | None = None,
    age: str | None = None,
    conversation_history: list[dict[str, str]] | None = None,
    memory_context: str | None = None,
) -> str:
    """Legacy function wrapper for backward compatibility."""
    service = GroqAnswerGenerationService()
    return service.generate_answer(
        category=category,
        subject=subject,
        description=description,
        location=location,
        gender=gender,
        age=age,
        conversation_history=conversation_history,
        memory_context=memory_context,
    )