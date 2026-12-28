"""The four sample chats from the Automata prototype, with ready-made summaries."""
from __future__ import annotations

import datetime as dt

from .analysis import norm

TOPICS = {"reading": "Reading Views", "notes": "Notes & Sync", "parallel": "Parallel Timelines",
          "models": "Model Access", "design": "Design Language"}

# (time, event title, event detail, user message, answer, topic, decision or None)
CHATS = [
    ("Automata design", "layers", (2026, 12, 15),
     "Every chat opens with a short timeline. Keep the full transcript, jot down notes and connect related conversations when you choose.",
     "Leave the homepage layout open.\n\nKeep the full transcript one click away, even after linking chats.",
     [("10:02", "Two ways to read", "Open on the summary and jump to the original messages.",
       "I want two views. Keep the whole transcript, but when I reopen a chat I want a clean summary with a timeline.",
       "Each timeline entry can link directly to the message behind it. The complete conversation stays in Transcript.",
       "reading", "Open every chat on a summary timeline"),
      ("10:11", "A notepad for every chat", "Keep editable notes alongside the conversation.",
       "Give each chat a persistent notepad I can write in and Automata can refer to.",
       "Each chat gets its own editable page. We can keep your notes separate from the generated summary.",
       "notes", "Every chat gets its own notepad"),
      ("10:19", "Parallel timelines", "Suggest related chats and wait for approval before linking.",
       "Show me when two conversations overlap. Keep that suggestion around until I accept or dismiss it. I also want a graph of everything.",
       "The graph can connect topics to their sources. Accepting a suggestion puts two timelines side by side while keeping the original chats intact.",
       "parallel", "Link chats only after approval"),
      ("10:32", "Mobile access", "Reach the PC model or go straight to a cloud provider.",
       "Later I want a phone app that can connect to my PC for a local model or use the cloud directly.",
       "We can keep model selection separate from chat storage, so a direct cloud request can work even with the PC off.",
       "models", None)]),
    ("Mobile access", "phone", (2026, 12, 15),
     "Choose between a private connection to a PC and direct cloud access. Treat syncing chats and notes as a separate feature.",
     "Test both routes with the PC asleep.\n\nKeep the selected route visible. Never switch providers silently.",
     [("10:05", "Private PC connection", "Use a private network to reach the model on the PC.",
       "How would I use a locally running model from my phone?",
       "One option is to expose the local model only to your private network. The PC must be awake and reachable.",
       "models", None),
      ("10:13", "Direct cloud access", "The phone can contact the provider with the PC off.",
       "I also want to use cloud models directly, without keeping the computer on.",
       "A separate cloud route lets the phone contact the chosen provider independently. This does not transfer your PC history.",
       "models", None),
      ("10:22", "Sync has its own job", "Notes and dismissed suggestions need to follow the chat.",
       "Would notes and dismissed suggestions follow me to the other device?",
       "That would need separate sync for chats, notes and suggestion decisions. A backup alone does not keep two devices in sync.",
       "notes", "Sync notes and suggestion decisions"),
      ("10:36", "Explicit model choice", "Keep local work local until the user chooses another route.",
       "What happens if the PC is unreachable?",
       "I would show that the PC is offline and offer a manual switch. Nothing should automatically send a local chat to a cloud provider.",
       "models", "Never switch model routes silently")]),
    ("Visual identity", "spark", (2026, 12, 14),
     "A sharp cyberpunk identity with cel-shaded space noir, bright type and motion that helps you follow changes in the workspace.",
     "Keep Automata’s portrait away from the text.\n\nUse motion for transitions, then let the screen settle.",
     [("16:01", "Automata", "Give the workspace a name tied to memory.",
       "The app will be named Automata.",
       "Automata it is. That name fits a workspace built around remembering how an idea developed.",
       "design", "Name the app Automata"),
      ("16:10", "A cyberpunk palette", "Pair electric yellow with violet and deep, dark surfaces.",
       "I want it to feel very cyberpunk.",
       "Electric yellow can mark the current thread. Violet can identify a related chat without competing with the text.",
       "design", None),
      ("16:20", "Motion with a purpose", "Use sharp transitions as two conversations move into place.",
       "Use OFF+BRAND’s Lando Norris website as design inspiration.",
       "I’d use bold, tightly spaced titles and a quick transition when a second timeline opens. The reading surface can stay still.",
       "parallel", None),
      ("16:34", "Space noir", "Bring in a cel-illustrated companion and a vermilion sky.",
       "Mix in late-nineties space noir and an anime companion.",
       "An original radio operator can anchor the header, with a red jacket against a sunset and a small acid-yellow accent.",
       "design", "Use an original space-noir companion")]),
    ("Timeline layout", "timeline", (2026, 12, 14),
     "Open on the important moments, compare related threads in separate lanes and follow a decision back to the exact conversation.",
     "Keep the timeline readable on a phone.\n\nA link should be easy to undo.",
     [("16:03", "Start with the summary", "Show the main decisions as a sequence of events.",
       "How do we make a long chat easier to reopen?",
       "Start with a short overview and a timeline of the decisions. Keep every message in the transcript.",
       "reading", None),
      ("16:14", "Compare two threads", "Open a second lane only after the user accepts.",
       "I want similar chats brought together as parallel timelines.",
       "We can animate the related lane into place after you accept. Either chat still opens independently, and the link is reversible.",
       "parallel", "Make every link reversible"),
      ("16:27", "Jump to the source", "An event should lead to the message that started it.",
       "Can I still find the part where an idea first came up?",
       "Each entry can point to its source message. A return control takes you back to the original timeline.",
       "reading", None),
      ("16:39", "Homepage still open", "Choose the homepage layout later.",
       "Maybe use Zen as a homepage reference. Let’s think about that later.",
       "I’ll keep the homepage layout open while we explore the chat view.",
       "design", "Design the homepage later")]),
]

REASONS = [
    "Both chats cover how the phone can reach a PC model or use the cloud directly.",
    "Both explore how motion can make two linked conversations easier to follow.",
]


def load(store) -> list[str]:
    """Insert the sample chats (idempotent: skips if samples already exist)."""
    if any(c["sample"] for c in store.chats()):
        return []
    ids = []
    for title, glyph, (y, mo, d), summary, memo, rows in CHATS:
        first = dt.datetime(y, mo, d, *map(int, rows[0][0].split(":"))).timestamp()
        chat = store.create_chat(title, glyph=glyph, created_at=first, sample=True)
        cid = chat["id"]
        events, facts = [], []
        for (hm, etitle, short, user, answer, topic, decision) in rows:
            t = dt.datetime(y, mo, d, *map(int, hm.split(":"))).timestamp()
            u = store.add_message(cid, "user", user, created_at=t)
            store.add_message(cid, "assistant", answer, created_at=t + 60)
            label = TOPICS[topic]
            events.append({"title": etitle, "short": short, "message_id": u["id"], "topic": label})
            facts.append({"kind": "topic", "label": label, "norm": norm(label), "topic": label,
                          "message_id": u["id"]})
            if decision:
                facts.append({"kind": "decision", "label": decision, "norm": norm(decision),
                              "topic": label, "message_id": u["id"]})
        store.save_note(cid, memo, None)
        store.replace_analysis(cid, summary=summary, title=None, events=events, facts=facts,
                               analyzed_upto=len(rows) * 2)
        last = dt.datetime(y, mo, d, *map(int, rows[-1][0].split(":"))).timestamp() + 60
        store.update_chat(cid, title_locked=1, updated_at=last)
        ids.append(cid)
    store.set_link(ids[0], ids[1], "suggested", REASONS[0], 0.8)
    store.set_link(ids[2], ids[3], "suggested", REASONS[1], 0.8)
    return ids
