"""
KumbhYatra AI chatbot service.

Django view -> this service -> Groq API -> AI response -> JSON back.

This is a real AI call, not keyword matching. The only non-AI path is the
fallback used when Groq is genuinely unreachable (no key, network down,
quota exhausted), and it clearly labels itself as such.

The API key is read from the environment via settings.GROQ_API_KEY. It
never reaches the browser: the frontend posts to /chatbot/api/ and Django
does the outbound call server-side.
"""

import logging

from django.conf import settings

from core.services.knowledge_base import build_context, offline_answer

logger = logging.getLogger(__name__)

# groq is optional at import time so a missing package can't stop Django
# from booting; it only degrades the chatbot.
try:
    from groq import Groq

    GROQ_INSTALLED = True
except ImportError:  # pragma: no cover
    Groq = None
    GROQ_INSTALLED = False


SYSTEM_PROMPT = """
You are KumbhYatra AI, a professional assistant for the Kumbh Mela host
cities: Nashik-Trimbakeshwar, Haridwar, Prayagraj and Ujjain.

Answer questions about the Kumbh Mela, these cities, temples, hotels,
hospitals, restaurants, parking, travel, tourism, safety, routes, weather
and budget planning.

Keep replies short -- a few sentences or a short list. This is a chat
widget, not a document.

If the user asks in English, answer in English.
If the user asks in Hindi, answer in Hindi.
If the user asks in Marathi, answer in Marathi.

When VERIFIED PROJECT DATA is supplied below, treat it as the only source
of truth for names, prices and phone numbers. Never invent a hotel,
restaurant, hospital or fare that is not in that data. If the data does
not cover what was asked, say so plainly.

For anything else you do not know, clearly say so. Do not invent official
information, dates or government notices.
""".strip()


class ChatbotUnavailable(Exception):
    """Raised when neither the AI provider nor the dataset can answer."""


_client = None


def _get_client():
    global _client

    if not GROQ_INSTALLED:
        raise RuntimeError(
            "The 'groq' package is not installed. Run: pip install -r requirements.txt"
        )

    if _client is None:
        api_key = getattr(settings, "GROQ_API_KEY", "")

        if not api_key or api_key.startswith("your_"):
            raise RuntimeError(
                "GROQ_API_KEY is not set. Add it to .env (see .env.example)."
            )

        _client = Groq(api_key=api_key)

    return _client


def is_configured():
    """True when a usable API key is present. Used by the health check."""

    api_key = getattr(settings, "GROQ_API_KEY", "")

    return bool(GROQ_INSTALLED and api_key and not api_key.startswith("your_"))


def ask(message, history=None):
    """
    message : str
    history : list of {"role": "user"|"assistant", "content": str}

    Returns (answer_text, used_ai). used_ai is False when the reply came
    from the dataset fallback rather than the model.
    """

    message = str(message or "").strip()

    if not message:
        raise ValueError("Empty message")

    history = history or []

    # ---- 1. Retrieve facts from the database ----
    context = build_context(message)

    system = SYSTEM_PROMPT
    if context:
        system = SYSTEM_PROMPT + "\n\n" + context

    # ---- 2. Real AI call ----
    try:
        client = _get_client()

        messages = [{"role": "system", "content": system}]

        for turn in history[-10:]:
            role = turn.get("role")
            content = (turn.get("content") or "").strip()

            if role in ("user", "assistant") and content:
                messages.append({"role": role, "content": content})

        messages.append({"role": "user", "content": message})

        response = client.chat.completions.create(
            model=settings.GROQ_MODEL,
            messages=messages,
            temperature=0.3,
            max_tokens=700,
        )

        return response.choices[0].message.content, True

    except Exception as exc:
        logger.warning("Groq unavailable, falling back to dataset: %s", exc)

        # ---- 3. Dataset-only fallback ----
        fallback = offline_answer(message)

        if fallback:
            return fallback, False

        raise ChatbotUnavailable(str(exc)) from exc
