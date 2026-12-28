"""Certificates for answers a program can check.

For a maths, counting or logic problem with one exact answer, the model has to run a short
program through the python tool before Automata shows its answer: `def certificate():` that
re-derives the answer from the problem statement, checks it with assert and returns it.
Automata reads the result from the sandbox, not from the model's claim. No passing
certificate means the answer is held back and the model is told why, at most twice.

Why: on 40 hard generated problems with Qwen 4 35B-A3B (the ~/harness benchmark,
December 2026), Python tools alone scored 65% and tools plus a certificate 82.5%. Asking
the model whether its answer looked right helped far less than making it run a check.
"""
import difflib
import re

MAX_REMINDERS = 2

RULES = (
    "\n\n# Certificate\n"
    "If the question has one exact answer that a program can check (a number, a count, a "
    "puzzle solution), check it before your final reply. Run one program with the python tool "
    "that defines `def certificate():`, re-derives the answer independently from the problem "
    "statement, checks it with `assert` (reproduce every given example with your rule, plug the "
    "answer into every condition, or recompute it a second way), returns the answer itself and "
    "ends with `print(certificate())`. If an assert fails, your answer is wrong: fix it and run "
    "the certificate again. Then give the certified answer. Automata only shows an answer like "
    "this after a certificate has passed.")

UNTRIED = (
    "Automata hasn't shown this answer: no certificate ran. Run one now with the python tool: "
    "`def certificate():` with asserts that re-derive the answer from the problem, returning the "
    "answer and ending with `print(certificate())`. Then give your final answer. If this question "
    "has no exact answer a program can check, reply with only NOTHING TO CHECK, and Automata shows "
    "the answer you just wrote.")

FAILED = (
    "Automata hasn't shown this answer: the certificate didn't pass.\n{why}\n"
    "Find the mistake, in the answer or in the certificate, fix it, run the certificate again, "
    "then give your final answer.")

# Words that mark a puzzle or a problem with numbers to work out. Facts, writing and
# opinions get no certificate; writing code has its own generated checks.
_PUZZLE = re.compile(r"(?i)\b(?:puzzles?|riddles?|clues?|deduce|logic grid|who (?:owns|has|lives|drinks|keeps)"
                     r"|which (?:house|person|box|door|one is))\b")
_MATH = re.compile(r"(?i)\b(?:how many|how much|what is|what's|find|compute|calculate|count|sum|total|"
                   r"product|minimum|maximum|smallest|largest|least|greatest|number of|probability|"
                   r"expected value|remainder|divisible|primes?|integers?|digits?|equations?|solve|"
                   r"sequence|permutations?|combinations?|ways)\b")
# Problem words strong enough on their own; the rest need numbers and a longer question.
_STRONG = re.compile(r"(?i)\b(?:how many (?:ways|distinct|different)|probability|expected value|remainder|"
                     r"divisible|divisors?|primes?|permutations?|combinations?|factorial|"
                     r"(?:smallest|largest|least|greatest) (?:positive )?(?:integer|number|n|k|x))\b")
_WRITE_CODE = re.compile(r"(?i)\b(?:write|implement|fix|debug|refactor|review|explain)\b.{0,40}"
                         r"\b(?:code|function|program|script|class|method|module|app)\b")
_TRIVIAL = re.compile(r"(?i)\b(?:true|false|none|done|ok)\b")


def wanted(question):
    """Does this question look like a problem with one exact, checkable answer?"""
    text = question[:6000]
    if not text.strip() or _WRITE_CODE.search(text):
        return False
    if _PUZZLE.search(text):
        return True
    numbers = len(re.findall(r"\d+(?:\.\d+)?", text))  # 1.4 is one number, not two
    if numbers and _STRONG.search(text):
        return True
    # "What is 2+2?" is the calculator's job; a worded problem with several numbers is not.
    return bool(numbers >= 2 and len(text.strip()) >= 50 and _MATH.search(text))


def keeps(reply, earlier):
    """After UNTRIED: does this reply mean "show the answer I just wrote"? Either it says so, or it
    copies an older message of the chat, which some models do when asked for an answer again."""
    if re.match(r"(?i)\W*nothing to check\b", reply):
        return True
    words = reply.split()[:3000]
    return len(words) >= 30 and any(
        difflib.SequenceMatcher(None, words, old.split()[:3000], autojunk=False).ratio() >= .85
        for old in earlier[-4:])


def _tokens(text):
    text = re.sub(r"(?<=\d)[,_   ](?=\d{3}\b)", "", text.lower())
    return re.findall(r"[a-z]+|\d+(?:\.\d+)?", text)


class Certificate:
    """What the certificate runs in one reply showed, and whether the answer may be shown."""

    def __init__(self):
        self.tried = False
        self.value = None  # what the latest passing certificate printed
        self.failure = ""  # output of the latest certificate that didn't pass
        self.reminders = 0
        self.asked_untried = False
        self.source = ""  # "certificate", or "calculator" for Automata's exact calculator

    def exact(self, value):
        """Automata's own calculator computed this, so an answer that states it counts as checked."""
        if self.value is None and not self.tried:
            self.value, self.failure, self.source = value, "", "calculator"

    def observe(self, program, status, result):
        """Record a python tool run. Only programs that define certificate() and assert count."""
        if not re.search(r"\bdef certificate\s*\(", program) or "assert" not in program:
            return
        self.tried = True
        output = result.split("\n", 1)[1] if "\n" in result else ""
        lines = [line.strip() for line in output.splitlines() if line.strip()]
        value = lines[-1] if lines else ""
        if status != 0:
            self.value, self.failure = None, output.strip()[-1500:]
        elif not _tokens(value) or all(_TRIVIAL.fullmatch(t) for t in _tokens(value)):
            self.value = None
            self.failure = (f"certificate() printed {value[:200]!r}. It has to return the answer itself, "
                            "not True, None or 'done', and the program must end with print(certificate()).")
        else:
            self.value, self.failure, self.source = value[:2000], "", "certificate"

    def waiting(self):
        """Hold the reply back while it may still need a reminder. A calculator result may be only
        one step of the working, so the answer still has to be compared with it."""
        return (self.value is None or self.source == "calculator") and self.reminders < MAX_REMINDERS

    def review(self, answer):
        """The reminder to send instead of showing this answer, or None to show it."""
        if self.reminders >= MAX_REMINDERS:
            return None
        if self.value is not None and (self.source != "calculator" or self.matches(answer)):
            return None
        if not self.tried:
            if self.asked_untried:
                return None  # asked once, and the model kept its answer: nothing here to check
            self.asked_untried = True
            self.reminders += 1
            return UNTRIED
        self.reminders += 1
        return FAILED.format(why=self.failure or "(no output)")

    def matches(self, answer):
        have = set(_tokens(answer))
        return all(t in have for t in _tokens(self.value or "")[:40])

    def certified(self, answer):
        """A passing certificate, and the answer states its result."""
        return self.value is not None and self.source == "certificate" and self.matches(answer)

    def note(self, answer):
        if self.value is not None and self.source == "calculator":
            return ""  # the calculation is already listed in the activity
        if self.value is not None:
            if self.matches(answer):
                return "Certificate passed."
            return f"Certificate passed, but the answer doesn't state its result ({self.value[:80]})."
        if self.tried:
            return "Certificate did not pass. Answer unverified."
        return ""
