"""The to-do list a model keeps while it works on a bigger task.

The model writes the list itself, with the "todo" tool, and ticks steps with "done" on any later tool
request, so keeping it up to date costs no extra turns. The list is one entry in the reply's activity,
which is how it is shown, saved and carried into the next message. In Code it also fills the task's plan.
"""
import json
import re

from . import coding, commands

FEWEST, MOST, TEXT = 2, 15, 200
CALLS = 40  # list updates in one reply, so a model can't go round in circles
REMINDERS = 3  # in a row without anything new being done; the work itself has no limit (core/goals.py)
ROOM = 24  # tool requests after a list of three steps or more is finished

HELP = ('keep a to-do list, which the user watches while you work. Start with one when the task takes three or more '
        'separate pieces of work, such as making or changing something with several parts, research on several points, '
        'or several things to deliver. Give 3 to 8 short steps in order, each starting with a verb, and an intro: one '
        'sentence saying what you are about to do. Don\'t make one for a question, a conversation or anything you can '
        'do in one go')
EXAMPLE = {"tool": "todo", "intro": "I'll compare the three phones, then recommend one.",
           "steps": ["Look up current prices", "Compare the cameras", "Write the recommendation"]}
RULES = ('Tick a step as soon as it is finished by adding "done" with its number to your next tool request, whichever tool '
         'that is: @tool {"tool": "search", "arg": "...", "done": [1]}. Tick only work that is really finished. '
         'When your answer finishes the last steps, end it with this line: @tool {"tool": "todo", "done": "all"}. '
         'If the plan changes, send all the steps again. The user sees the list, so don\'t repeat it in your text.')
BIG = "The user's latest message looks like a bigger task. If it is, make the to-do list before anything else."
BUILD = "Before you start on the plan, put its steps in the to-do list."

STEP_KEYS = ("steps", "items", "todos", "tasks", "list", "plan")
_WORK = re.compile(r"\b(build|creat|mak|writ|add|fix|implement|research|compar|design|refactor|organi[sz]|convert|"
                   r"install|test|updat|find|summari[sz]|translat|draft|analy[sz]|renam|mov|clean|migrat|collect|"
                   r"check|review|set up|recommend|download|plan)(?:e|es|ing|s|ify)?\b", re.I)
_PROJECT = re.compile(r"\b(?:build|create|make|develop|implement|code|design)\b(?:\s+\S+){0,6}?\s+"
                      r"(?:app|application|website|web ?page|site|game|dashboard|project|extension|bot|library|portfolio)\b", re.I)
_ASKED = re.compile(r"\b(?:to-?do list|todos?|checklist)\b", re.I)
_QUESTION = re.compile(r"\s*(?:what|why|who|whom|whose|when|where|which|how|is|are|was|were|do|does|did|explain|define|"
                       r"tell me (?:about|why|how))\b", re.I)
_ITEM = re.compile(r"(?m)^\s*(?:[-*+•]|\d{1,2}[.)])\s+\S")
_GO_ON = re.compile(r"\W*(?:(?:yes|ok|okay|please|sure)\W+)*(?:continue|go on|go ahead|carry on|keep going|keep at it|proceed|"
                    r"resume|finish (?:it|the (?:list|rest|task)))\b", re.I)


def big(words):
    """Whether the user's own words look like work with several parts."""
    if commands.read(words)[0] == "build" or _GO_ON.match(words):
        return commands.read(words)[0] == "build"
    if _ASKED.search(words) and _WORK.search(words):
        return True
    if _QUESTION.match(words):
        return False
    verbs = {m[1].lower() for m in _WORK.finditer(words)}
    return bool(_PROJECT.search(words) or len(verbs) >= 3 and len(words.split()) >= 10
                or verbs and len(_ITEM.findall(words)) >= 3)


def _loads(value):
    if isinstance(value, str) and value.strip()[:1] in ("[", "{"):
        try:
            return json.loads(value)
        except (ValueError, RecursionError):
            pass
    return value


def _steps(value):
    value = _loads(value)
    if isinstance(value, str):
        value = value.splitlines()
    if not isinstance(value, list):
        return None
    out = []
    for item in value:
        done = False
        if isinstance(item, dict):
            state = item.get("done", item.get("status", item.get("completed")))
            done = state is True or isinstance(state, str) and state.lower() in ("done", "completed", "complete", "true")
            item = next((item[k] for k in ("text", "step", "content", "title", "task", "name")
                         if isinstance(item.get(k), str)), "")
        if not isinstance(item, str):
            continue
        text = " ".join(item.split())
        mark = re.match(r"(?:(?:[-*+•]|\d{1,2}[.)])\s+)?(?:\[([ xX])\]\s*)?", text)
        text = text[mark.end():].strip()
        if text:
            out.append(dict(text=text[:TEXT], done=done or (mark[1] or "").lower() == "x"))
    return out


def ticks(value):
    """The steps a "done" field names: a set of numbers, "all", or None."""
    value = _loads(value)
    if value is True or isinstance(value, str) and value.strip().lower() in ("all", "true", "everything"):
        return "all"
    if isinstance(value, str):
        value = re.findall(r"\d+", value)
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        value = [value]
    if not isinstance(value, list):
        return None
    found = {int(v) for v in value if not isinstance(v, bool) and
             (isinstance(v, int) or isinstance(v, str) and re.fullmatch(r"\s*\d{1,2}\s*", v))}
    return found or None


def parse(obj):
    """A "todo" request as (request, problem)."""
    steps = next((s for k in STEP_KEYS + ("arg",) if (s := _steps(obj[k]) if isinstance(_loads(obj.get(k)), list) or
                                                     k != "arg" and isinstance(obj.get(k), str) else None)), None)
    done = ticks(obj.get("done", obj.get("completed")))
    if steps is None and done is None:
        return None, 'todo needs "steps" with the steps in order, or "done" with the numbers of finished steps'
    request = dict(tool="todo", arg="to-do list")
    if steps:
        request["steps"] = steps
        intro = next((obj[k] for k in ("intro", "introduction", "summary", "arg") if isinstance(obj.get(k), str)), "")
        request["intro"] = " ".join(intro.split())[:300]
    if done:
        request["done"] = done
    return request, None


def _same(text):
    return " ".join(re.sub(r"[*`_]", "", text.casefold()).split()).rstrip(".")


def _saved(message):
    """The list in a stored reply, or None."""
    try:
        log = json.loads(message.get("activity") or "[]")
    except ValueError:
        return None
    return next((a for a in (log if isinstance(log, list) else []) if isinstance(a, dict) and a.get("tool") == "todo" and check(a)), None)


def check(entry):
    """A list entry with only the fields this app writes, or None. Used for backups too."""
    steps = entry.get("steps")
    if not isinstance(steps, list) or not 1 <= len(steps) <= 30 or not all(
            isinstance(s, dict) and isinstance(s.get("text"), str) and s["text"].strip() for s in steps):
        return None
    intro = entry.get("arg")
    return dict(tool="todo", arg=intro[:300] if isinstance(intro, str) else "", ok=True,
                steps=[dict(text=s["text"][:500], done=s.get("done") is True) for s in steps])


def clean(activity):
    """The list in a backup's reply, as saved text."""
    found = _saved(dict(activity=activity if isinstance(activity, str) and len(activity) < 400_000 else ""))
    return json.dumps([check(found)], ensure_ascii=False) if found else ""


class Board:
    """The list of one reply."""

    def __init__(self, gen, words, project):
        self.gen, self.project = gen, project
        self.steps, self.intro, self.shown = [], "", False
        self.calls = self.reminders = 0
        self.sign = None
        store = gen.app.store
        # A reply that started over, or goes on after the output limit, still has its list.
        now = next((a for a in gen.activity if a.get("tool") == "todo"), None)
        if now:
            self.steps, self.intro, self.shown = [dict(s) for s in now["steps"]], now["arg"], True
        else:
            rows = [m for m in store.messages(gen.chat_id) if m["role"] == "assistant" and m["id"] != gen.message["id"]]
            last = check(_saved(rows[-1]) or {}) if rows else None
            panel = self._panel()
            # The user can edit the plan in Code, so it wins when both are about the same work.
            if panel and not (last and self._open(last["steps"]) and not self._overlap(panel, last["steps"])):
                last = dict(steps=panel, arg="")
            if last and self._open(last["steps"]):
                self.steps, self.intro = last["steps"], last["arg"]
        self.carried = bool(self.steps)
        if self.carried and not self.shown and _GO_ON.match(words):
            self._show()

    @classmethod
    def offered(cls, gen, project):
        """Lists are for replies that can work through one: not small models, reviews or background runs."""
        return (hasattr(gen, "keep") and not gen.small and not gen.replay and not gen.hands_off and not gen.council
                and not (project and (gen.plan or gen.review or gen.test_only)))

    def _panel(self):
        row = self.project and self.gen.app.store._row("SELECT steps FROM code_tasks WHERE chat_id=?", (self.gen.chat_id,))
        return json.loads(row["steps"]) if row else []

    @staticmethod
    def _overlap(a, b):
        return bool({_same(s["text"]) for s in a} & {_same(s["text"]) for s in b})

    @staticmethod
    def _open(steps):
        return [i for i, s in enumerate(steps, 1) if not s["done"]]

    @property
    def left(self):
        return self._open(self.steps)

    def after(self, done):
        """The steps still open once these are ticked."""
        return [] if done == "all" else [i for i in self.left if i not in (done or ())]

    def stuck(self, useful):
        """Whether reminders stopped helping: no new tool request and no step ticked since the first of them."""
        sign = (useful, len(self.left))
        if sign != self.sign:
            self.sign, self.reminders = sign, 0
        return self.reminders >= REMINDERS

    @property
    def unfinished(self):
        """Steps still open in a list this reply is working on."""
        return self.left if self.shown else []

    def now(self):
        """The list as it stands, when this reply is working on one."""
        return self.lines() if self.shown else ""

    def lines(self):
        return "\n".join(f"{i}. [{'x' if s['done'] else ' '}] {s['text']}" for i, s in enumerate(self.steps, 1))

    def rules(self, words):
        text = "\n\n# To-do list\n" + RULES
        if self.carried:
            text += ("\nThe to-do list from your earlier work in this chat still has open steps:\n" + self.lines() +
                     "\nIf the user's latest message goes on with that work, carry on from the first open step and tick "
                     "steps in this list. If it is about something else, ignore the list.")
        elif commands.read(words)[0] == "build":
            text += "\n" + BUILD
        elif big(words):
            text += "\n" + BIG
        return text

    def _show(self):
        self.shown = True
        self.gen.keep(dict(tool="todo", arg=self.intro, ok=True, steps=[dict(s) for s in self.steps]))
        if self.project:
            panel = self._panel()
            # A plan the user is still working on isn't replaced by a list about something else.
            if not self._open(panel) or self._overlap(panel, self.steps):
                self.gen.app.store._exec("UPDATE code_tasks SET steps=? WHERE chat_id=?",
                                         (json.dumps(self.steps), self.gen.chat_id))

    def tick(self, done):
        """Tick steps named by "done" on any request. Returns the numbers that don't exist."""
        if not self.steps or not done:
            return []
        numbers = set(range(1, len(self.steps) + 1)) if done == "all" else done
        changed = not self.shown
        for i in numbers:
            if 1 <= i <= len(self.steps) and not self.steps[i - 1]["done"]:
                self.steps[i - 1]["done"] = changed = True
        if changed:
            self._show()
        return sorted(i for i in numbers if not 1 <= i <= len(self.steps))

    def apply(self, request):
        """Carry out a "todo" request. Returns what the model is told; raises ValueError with the reason if it can't."""
        self.calls += 1
        if steps := request.get("steps"):
            if len(steps) > MOST:
                raise ValueError(f"a to-do list has at most {MOST} steps. Combine some")
            if len(steps) < FEWEST:
                raise ValueError("this is a single step, so it needs no to-do list. Just do it")
            finished = {_same(s["text"]) for s in self.steps if s["done"]}
            self.steps = [dict(s, done=s["done"] or _same(s["text"]) in finished) for s in steps]
            self.intro = request.get("intro") or (self.intro if self.shown else "")
            self._show()
        elif not self.steps:
            raise ValueError('there is no to-do list yet. Send "steps" to make one')
        wrong = self.tick(request.get("done"))
        text = "To-do list:\n" + self.lines()
        if wrong:
            text += "\nThere is no step " + ", ".join(map(str, wrong)) + "."
        if self.left:
            return text + f"\nNow do step {self.left[0]}."
        return text + "\nEvery step is ticked. Write the final answer, without repeating anything you already wrote."

    def reminder(self):
        """What to say when the model stops with steps open."""
        self.reminders += 1
        return ("What you just wrote is already shown to the user. The to-do list still has open steps:\n" + self.lines() +
                "\nIf a step is in fact finished, reply with only the tool request that ticks it. If there is work left you "
                "can do, carry on with it now, with a tool request if it needs one. " +
                ("Nothing new was done since the last reminder, so try a different way. " if self.reminders > 1 else "") +
                "If you need something from the user first, reply with only the word WAIT. "
                "If a step can't be done, say why in one sentence and go on with the next. Don't repeat what you wrote.")


def waiting(text):
    return bool(re.fullmatch(r"\W*wait(?:ing)?\W*", text, re.I))
