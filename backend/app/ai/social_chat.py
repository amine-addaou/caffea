"""Recognize standalone social turns without intercepting café queries."""

import re
from typing import Literal

from app.schemas.phase8 import AILocale

SocialIntent = Literal["greeting", "identity"]

_GREETING = re.compile(
    r"(?:hi|hey|hello|good morning|bonjour|salut|bonsoir|salam|مرحبا|السلام عليكم)\b"
)
_CHECK_IN = re.compile(
    r"(?:how are you|how are you doing|how's it going|ça va|comment ça va|"
    r"labas|kidayr|kidayra|كيف حالك|لاباس)"
)
_IDENTITY = re.compile(
    r"(?:who are you|what are you|what's your name|what model are you|are you gemini|"
    r"qui es-tu|qui êtes-vous|chkon nta|chkon nti|شكون نتا|شكون نتي|من أنت)"
)


def social_intent(message: str) -> SocialIntent | None:
    words = re.sub(r"[.!?,;:؟،]+", " ", message.casefold().replace("\u2019", "'"))
    text = " ".join(words.split())
    greeting = _GREETING.match(text)
    remainder = text[greeting.end():].lstrip() if greeting else text
    if _IDENTITY.fullmatch(remainder):
        return "identity"
    if (greeting and not remainder) or _CHECK_IN.fullmatch(remainder):
        return "greeting"
    return None


LOCAL_GREETING: dict[AILocale, str] = {
    "en": "Hi! I'm doing well, thanks for asking. How can I help?",
    "fr": "Salut ! Ça va bien, merci. Comment puis-je t'aider ?",
    "ar": "مرحباً! أنا بخير، شكراً لسؤالك. كيف يمكنني مساعدتك؟",
    "ary": "Salam! Labas, lah y7fdek. Kifach n9der n3awnek?",
}
LOCAL_IDENTITY: dict[AILocale, str] = {
    "en": "I'm the CAFFÉA assistant. I'm using local replies right now. How can I help?",
    "fr": "Je suis l'assistant CAFFÉA. Je réponds en mode local pour le moment.",
    "ar": "أنا مساعد كافيا وأجيب حالياً باستخدام الردود المحلية. كيف أساعدك؟",
    "ary": "Ana l-mosa3id dyal CAFFÉA. Daba kanjawbek b mode local. Kifach n3awnek?",
}

SOCIAL_INSTRUCTION = (
    "This is a social chat. Respond warmly and briefly in the user's language. "
    "For greetings or small talk, reply naturally and invite the user to ask for help. "
    "If asked who you are, introduce yourself as Gemini, powering the CAFFÉA assistant. "
    "Do not claim to have checked café records or taken any action."
)
