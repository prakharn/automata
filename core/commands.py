"""What the user typed into a message besides the question: /plan, /build and /review in ordinary
chats, "/goal ..." (core/goals.py), and the word "ultrathink" anywhere.

They are read from the message itself, so retrying, queueing or regenerating it does the same again.
Code has its own plan and review modes (core/coding.py); "ultrathink" works there too.
"""
import re

# Files that were pasted into the message follow it as "[name · detail]" blocks.
_FILE = re.compile(r"(?:^|\n\n)\[[^\n]{1,400}\](?:\n|$)")
_COMMAND = re.compile(r"\s*/(plan|build|review)(?=\s|$)", re.I)
_ULTRA = re.compile(r"\bultrathink\b", re.I)

GUIDES = {
    "plan": "The user's latest message starts with /plan. Only plan: look up what you need, but change no files and run no "
            "commands. Give numbered steps in order, what each one produces, and any question or risk worth settling "
            "first. Don't carry the plan out yet; the user starts it with /build.",
    "build": "The user's latest message starts with /build: carry out the plan already agreed in this chat, with anything "
             "the message adds. Work through every step instead of repeating the plan, then say briefly what is done and "
             "what is left.",
    "review": "The user's latest message starts with /review: check the work in this chat, or what the message names, "
              "critically and without changing files or running commands. List the real problems, most serious first: "
              "mistakes, gaps, unsupported claims and risks, each with where it is and how to fix it. If it holds up, say so.",
}
ULTRA = ("The word \"ultrathink\" in the user's latest message asks for your most careful thinking: look at the problem from "
         "several angles, check your reasoning and your result, then answer. Don't mention the word.")


def typed(content):
    """The user's own words in a stored message, without the files pasted after them."""
    return _FILE.split(content, maxsplit=1)[0]


def read(words):
    """(command or None, whether to think as hard as possible)."""
    found = _COMMAND.match(words)
    return found[1].lower() if found else None, bool(_ULTRA.search(words))
