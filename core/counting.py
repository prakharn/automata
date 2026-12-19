"""Exact letter counts for questions like "how many r's are in strawberry?".

Models read text in chunks of several letters, so they miscount letters even in short
words. When a question asks for one, Automata counts it and hands the model the result.
"""
import re

_Q = "[\"'“”‘’`]"
_LETTER = r"(?:the\s+)?(?:(?:letter|character|char)s?\s+)?" + _Q + r"?(?<![a-z])([a-z])" + _Q + r"?(?:'?s)?\b"
# The text being counted: quoted (an apostrophe inside is fine), or one bare word.
_TEXT = (r"(?:the\s+(?:word|phrase|name|string|text)\s+)?"
         r"(\"[^\"\n]+\"|“[^”\n]+”|'[^\n]+?'(?!\w)|‘[^’\n]+’|`[^`\n]+`|[\w'-]+)")
PATTERNS = [
    # how many times does the letter e appear in "nevertheless"
    re.compile(r"how many times (?:does|do|is|are) " + _LETTER + r"\s+(?:appear|occur|show up|used)\s+in\s+" + _TEXT, re.I),
    # how many r's are in strawberry / how many letter r are there in the word "strawberry"
    re.compile(r"how many " + _LETTER + r"\s+(?:are\s+|is\s+|appear\s+|occur\s+)?(?:there\s+)?in\s+" + _TEXT, re.I),
    # count the e's in "nevertheless"
    re.compile(r"count (?:the )?(?:number of )?" + _LETTER + r"\s+in\s+" + _TEXT, re.I),
]


def facts(question):
    """A note with exact counts for each letter-count question in `question`, or ''."""
    notes = []
    for pattern in PATTERNS:
        for m in pattern.finditer(question[:2000]):
            letter, text = m.group(1).lower(), m.group(2)
            if len(text) > 1 and text[0] in "\"'“”‘’`" and text[-1] in "\"'“”‘’`":
                text = text[1:-1]
            if not text or len(text) > 300:
                continue
            spots = [i + 1 for i, ch in enumerate(text) if ch.lower() == letter]
            spelled = "-".join(ch for ch in text)
            note = (f'"{text}" is spelled {spelled}. The letter {letter} (either case) appears {len(spots)} '
                    f"time{'s' if len(spots) != 1 else ''}"
                    + (f" (character positions {', '.join(map(str, spots))})." if spots else "."))
            if note not in notes:
                notes.append(note)
    if not notes:
        return ""
    return "Automata counted these letters exactly; use these counts:\n" + "\n".join(notes)
