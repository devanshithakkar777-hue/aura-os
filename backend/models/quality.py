"""Answer-quality helpers shared by chat and missions: how hard a request is (to pick a model),
whether it is sensitive (never leaves the PC), Hinglish detection, and cleanup of model output."""
from __future__ import annotations

import re

HARD = re.compile(
    r"\b(?:plan|planning|strategy|strateg\w+|roadmap|compare|comparison|analy[sz]\w*|research|evaluate|assess|"
    r"pros and cons|trade-?offs?|step[- ]by[- ]step|explain (?:why|how)|why does|how does|derive|prove|"
    r"essay|report|proposal|cover letter|sop|statement of purpose|thesis|pitch|business plan|"
    r"code|debug|bug|algorithm|architecture|design a|system design|optimi[sz]e|calculate|estimate|"
    r"summari[sz]e (?:this|the following)|review (?:my|this))\b", re.I)
SENSITIVE = re.compile(
    r"\b(?:password|passcode|pin|otp|cvv|aadhaa?r|pan card|pan number|passport|bank account|account number|ifsc|"
    r"credit card|debit card|upi pin|salary slip|medical|diagnos\w*|prescription|therapy|therapist|"
    r"mental health|depress\w*|suicid\w*|pregnan\w*|private key|seed phrase|secret key)\b|\b\d{12,19}\b", re.I)
HINGLISH_WORDS = {
    "hai", "hain", "kya", "kaise", "kaisa", "kaisi", "kyun", "kyon", "mujhe", "mera", "meri", "mere", "tum", "aap",
    "nahi", "nahin", "haan", "karo", "karna", "karu", "karun", "kar", "hoon", "hu", "yaar", "bhai", "acha",
    "accha", "theek", "thik", "aaj", "kal", "chahiye", "batao", "bata", "samjha", "samajh", "abhi", "kuch",
    "bahut", "bohot", "lekin", "matlab", "wala", "wali", "raha", "rahi", "rahe", "gaya", "gayi", "hoga", "hogi",
    "kaun", "kab", "kahan", "kitna", "kitne", "sab", "dena", "lena", "jaldi", "achha", "bilkul", "zaroor",
    "padhai", "naukri", "paisa", "paise", "ghar", "dost", "ko", "ka", "ki", "ke", "se", "mein", "par", "bhi",
}
STRONG_HINGLISH = HINGLISH_WORDS - {"ko", "ka", "ki", "ke", "se", "par", "bhi", "hu", "kar", "sab", "kal"}


def difficulty(text: str, history_turns: int = 0) -> str:
    """'hard' requests go to the strongest model you allowed; everything else stays fast and local."""
    words = len(text.split())
    if words > 70 or HARD.search(text) or text.count("\n") > 6 or "```" in text:
        return "hard"
    if history_turns > 10 and words > 25:
        return "hard"
    return "simple"


def is_sensitive(text: str) -> bool:
    return bool(SENSITIVE.search(text))


def is_hinglish(text: str) -> bool:
    if re.search(r"[ऀ-ॿ]", text):
        return False  # Devanagari: plain Hindi
    tokens = re.findall(r"[a-z]+", text.lower())
    if not tokens:
        return False
    strong = sum(t in STRONG_HINGLISH for t in tokens)
    any_ = sum(t in HINGLISH_WORDS for t in tokens)
    return strong >= 2 or (strong >= 1 and any_ >= 3) or (len(tokens) <= 4 and strong >= 1)


_THINK_BLOCK = re.compile(r"<think(?:ing)?>.*?</think(?:ing)?>", re.S | re.I)
_ROLE_PREFIX = re.compile(r"^\s*(?:\*\*)?(?:assistant|aura|answer|response)(?:\*\*)?\s*:\s*", re.I)
_AGENT_OPENER = re.compile(r"^\s*(?:as (?:your|the) [\w\s]{2,40}?(?:agent|assistant),?\s*)", re.I)
_FILLER_END = re.compile(r"\n+\s*(?:let me know if (?:you (?:need|have|want)|there(?:'s| is)) [^\n]{0,80}|"
                         r"i hope this helps[^\n]{0,40}|feel free to ask[^\n]{0,60})[.!]?\s*$", re.I)


def clean_response(text: str) -> str:
    """Remove leaked reasoning, role labels and boilerplate openers/closers. Never changes content."""
    t = _THINK_BLOCK.sub("", text or "")
    if re.search(r"</think(?:ing)?>", t, re.I):          # closing tag only: drop everything before it
        t = re.split(r"</think(?:ing)?>", t, flags=re.I)[-1]
    if re.match(r"\s*<think(?:ing)?>", t, re.I):          # unclosed: the model never finished thinking
        t = re.sub(r"^\s*<think(?:ing)?>", "", t, flags=re.I)
    t = _ROLE_PREFIX.sub("", t.strip())
    t = _AGENT_OPENER.sub("", t)
    if t[:1].islower():
        t = t[:1].upper() + t[1:]
    t = _FILLER_END.sub("", t)
    return t.strip()
