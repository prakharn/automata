"""A fake model server for tests. Speaks the Ollama, OpenAI and Anthropic wire formats.

Chat replies echo the request; summary requests get a JSON analysis built from the
transcript, so the whole Automata pipeline can be exercised without a real model.
Trigger words in the last user message: "slow" (slow stream), "explode" (HTTP 500),
"refuse" (Claude refusal), "silent" (empty reply).
Run standalone: python -I tests/fake_provider.py 9911
"""
from __future__ import annotations

import json
import re
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

API_KEY = "test-key"
TOPIC_WORDS = {
    "Model Access": ("model", "ollama", "cloud", "provider", "gpu"),
    "Phone App": ("phone", "mobile", "android", "iphone"),
    "Garden Planning": ("garden", "tomato", "soil", "seed"),
    "Notes": ("note", "notepad"),
    "Design": ("design", "color", "colour", "font", "palette"),
}
calls = {"chat": 0, "json": 0}
received = []  # every POST body, newest last, for tests to inspect
busy_counts = {}  # message text -> requests seen (for the "busybusy" trigger)


def analysis_reply(prompt: str) -> dict:
    lines = re.findall(r"^\[(m\d+)\] (User|Assistant): (.*)$", prompt, re.M)
    note = re.search(r"<notepad>\n(.*?)\n</notepad>", prompt, re.S)
    note = note.group(1) if note else ""
    events, topics = [], {}
    for alias, who, text in lines:
        low = text.lower()
        for label, words in TOPIC_WORDS.items():
            if any(w in low for w in words):
                topics.setdefault(label, []).append(alias)
        if who == "User":
            topic = next((l for l, w in TOPIC_WORDS.items() if any(x in low for x in w)), "General")
            topics.setdefault(topic, []).append(alias)
            events.append({"title": " ".join(text.split()[:4]).rstrip(".?!"),
                           "detail": text[:120], "source": alias, "topic": topic})
    if note and "note" not in "".join(topics):
        for label, words in TOPIC_WORDS.items():
            if any(w in note.lower() for w in words):
                topics.setdefault(label, []).append("note")
    first = next((t for a, w, t in lines if w == "User"), "Untitled")
    return {
        "title": " ".join(first.split()[:3]).rstrip(".?!") or "Untitled",
        "summary": f"The user asked about {first[:60].lower()} and Assistant answered.",
        "events": events,
        "topics": [{"label": k, "sources": v} for k, v in topics.items()],
        "decisions": [{"label": "Decided " + e["title"].lower(), "source": e["source"], "topic": e["topic"]}
                      for e in events[:1]],
    }


def chat_reply(system: str, messages: list) -> str:
    last = next((m["content"] for m in reversed(messages) if m["role"] == "user"), "")
    if isinstance(last, list):
        last = " ".join(b.get("text", "") for b in last)
    parts = [f"Copy that. You said: {last}"]
    note = re.search(r"<notepad>\n(.*?)\n</notepad>", system or "", re.S)
    if note:
        parts.append(f"Your notepad says: {note.group(1).splitlines()[0]}")
    for title in re.findall(r'<linked_chat title="([^"]+)">', system or ""):
        parts.append(f"Linked chat: {title}")
    parts.append(f"History: {len(messages)} messages.")
    return " ".join(parts)


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}")

    def end_headers(self):  # browsers call this server directly in away-mode tests
        self.send_header("Access-Control-Allow-Origin", "*")
        super().end_headers()

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "*")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def send(self, status, obj):
        data = json.dumps(obj).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def stream(self, ctype, chunks, delay):
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True
        try:
            for c in chunks:
                self.wfile.write(c.encode())
                self.wfile.flush()
                time.sleep(delay)
        except OSError:
            pass

    def claude_key(self):
        auth = self.headers.get("Authorization") or ""
        return self.headers.get("x-api-key") or (auth[7:] if auth.startswith("Bearer ") else None)

    def do_GET(self):
        self.path = self.path.split("?")[0]
        if self.path == "/api/tags":
            return self.send(200, {"models": [{"name": "fake-llama"}, {"name": "fake-qwen"}]})
        if self.path == "/v1/models":
            if self.headers.get("anthropic-version"):
                if self.claude_key() != API_KEY:
                    return self.send(401, {"type": "error", "error": {"type": "authentication_error",
                                                                     "message": "invalid x-api-key"}})
                return self.send(200, {"data": [{"id": "claude-opus-5-5", "type": "model",
                                                 "display_name": "Claude Opus 5.5",
                                                 "created_at": "2026-01-01T00:00:00Z"}],
                                       "has_more": False, "first_id": "claude-opus-5-5",
                                       "last_id": "claude-opus-5-5"})
            return self.send(200, {"data": [{"id": "fake-gpt"}, {"id": "fake-mini"}]})
        self.send(404, {"error": "not found"})

    def do_POST(self):
        req = self.body()
        received.append({"path": self.path, "body": req, "port": self.server.server_address[1]})
        msgs = req.get("messages", [])
        system = req.get("system") or next((m["content"] for m in msgs if m["role"] == "system"), "")
        if isinstance(system, list):
            system = " ".join(b.get("text", "") for b in system)
        convo = [m for m in msgs if m["role"] != "system"]
        last = next((m["content"] for m in reversed(convo) if m["role"] == "user"), "")
        last = last if isinstance(last, str) else json.dumps(last)
        is_analysis = "reading view" in system or "reading view" in last
        if "explode" in last and not is_analysis:
            return self.send(500, {"error": {"message": "the fake model exploded"}})
        if "busybusy" in last and not is_analysis:  # overloaded twice, then fine (Gemini-style list error)
            busy_counts[last] = busy_counts.get(last, 0) + 1
            if busy_counts[last] <= 2:
                return self.send(503, [{"error": {"code": 503, "status": "UNAVAILABLE",
                                                  "message": "This model is currently experiencing high demand."}}])
        model = req.get("model") or ""
        think = f"Considering what the user means by: {last[:40]}. Checking the notepad first."
        think_words = re.findall(r"\S+\s*", think)
        if is_analysis:
            calls["json"] += 1
            text = json.dumps(analysis_reply(last))
        else:
            calls["chat"] += 1
            text = "" if "silent" in last else chat_reply(system, convo)
        delay = 0.4 if "slow" in last else 0.005
        words = re.findall(r"\S+\s*", text) or [""]

        if self.path == "/api/chat":  # Ollama
            if not req.get("stream"):
                return self.send(200, {"message": {"role": "assistant", "content": text}, "done": True})
            chunks = []
            if req.get("think") and not is_analysis and "onlythinks" in model:
                # Like the Gemma failure: a scrap of thinking, then done with no answer.
                chunks = [json.dumps({"message": {"thinking": "*   User: \"how", "content": ""}, "done": False}) + "\n",
                          json.dumps({"message": {"content": ""}, "done": True}) + "\n"]
                return self.stream("application/x-ndjson", chunks, delay)
            if req.get("think") and not is_analysis:
                if "nothink" in model:
                    return self.send(400, {"error": f'"{model}" does not support thinking'})
                chunks += [json.dumps({"message": {"thinking": w, "content": ""}, "done": False}) + "\n"
                           for w in think_words]
            chunks += [json.dumps({"message": {"content": w}, "done": False}) + "\n" for w in words]
            chunks.append(json.dumps({"message": {"content": ""}, "done": True}) + "\n")
            return self.stream("application/x-ndjson", chunks, delay)

        if self.path == "/v1/chat/completions":  # OpenAI-compatible
            if "newgpt" in (req.get("model") or "") and "max_tokens" in req:
                return self.send(400, {"error": {"message": "Unsupported parameter: 'max_tokens' is not supported "
                                                            "with this model. Use 'max_completion_tokens' instead."}})
            if "nosys" in (req.get("model") or "") and any(m["role"] == "system" for m in msgs):
                return self.send(400, [{"error": {"code": 400, "status": "INVALID_ARGUMENT",
                                                  "message": "Developer instruction is not enabled for models/nosys"}}])
            if "nosys" in (req.get("model") or "") and "<instructions>" in json.dumps(convo):
                text = text + " (instructions folded)"
                words = re.findall(r"\S+\s*", text)
            if self.headers.get("Authorization") not in (None, f"Bearer {API_KEY}"):
                return self.send(401, {"error": {"message": "bad key"}})
            if not req.get("stream"):
                return self.send(200, {"choices": [{"message": {"role": "assistant", "content": text}}]})
            def sse(delta):
                return "data: " + json.dumps({"choices": [{"delta": delta}]}) + "\n\n"
            chunks = []
            if "cutoff" in model:        # a scrap of thinking, then the connection just ends
                return self.stream("text/event-stream", [sse({"reasoning_content": "*   User: \"how"})], delay)
            if "midfail" in model:       # Gemini-style bare JSON error in the middle of the stream
                return self.stream("text/event-stream", [sse({"reasoning_content": "thinking"}),
                                   '[{"error": {"code": 500, "message": "Internal error mid-stream"}}]\n'], delay)
            if "unsafe" in model:        # stopped by a filter before any answer
                return self.stream("text/event-stream", [
                    "data: " + json.dumps({"choices": [{"delta": {}, "finish_reason": "SAFETY"}]}) + "\n\n",
                    "data: [DONE]\n\n"], delay)
            if "partsy" in model:        # content as a list of parts, thought parts flagged
                return self.stream("text/event-stream", [
                    sse({"content": [{"type": "text", "text": "pondering", "thought": True}]}),
                    sse({"content": [{"type": "text", "text": "Answer in parts."}]}), "data: [DONE]\n\n"], delay)
            if "reasoner" in model:      # DeepSeek-style field
                chunks += [sse({"reasoning_content": w}) for w in think_words]
            elif "lmstudio" in model:    # LM Studio-style field
                chunks += [sse({"reasoning": w}) for w in think_words]
            elif "router" in model:      # OpenRouter-style details
                chunks += [sse({"reasoning_details": [{"type": "reasoning.text", "text": w}]}) for w in think_words]
            if "tagthink" in model:      # reasoning inline in <think> tags, split at awkward places
                inline = "<think>" + think + "</think>" + text
                chunks += [sse({"content": inline[i:i + 7]}) for i in range(0, len(inline), 7)]
            else:
                chunks += [sse({"content": w}) for w in words]
            chunks.append("data: [DONE]\n\n")
            return self.stream("text/event-stream", chunks, delay)

        if self.path.startswith("/v1/messages"):  # Anthropic
            if self.claude_key() != API_KEY:
                return self.send(401, {"type": "error", "error": {"type": "authentication_error",
                                                                 "message": "invalid x-api-key"}})
            stop = "refusal" if "refuse" in last and not is_analysis else "end_turn"
            if stop == "refusal":
                text, words = "", [""]
            msg = {"id": "msg_fake", "type": "message", "role": "assistant", "model": req.get("model"),
                   "stop_reason": None, "stop_sequence": None,
                   "usage": {"input_tokens": 10, "output_tokens": 1}, "content": []}
            if not req.get("stream"):
                msg.update(stop_reason=stop, content=[{"type": "text", "text": text}])
                return self.send(200, msg)

            if req.get("thinking") and "oldclaude" in model:
                return self.send(400, {"type": "error", "error": {"type": "invalid_request_error",
                                       "message": '"thinking.type.adaptive" is not supported for this model.'}})

            def ev(name, data):
                return f"event: {name}\ndata: {json.dumps(data)}\n\n"
            chunks = [ev("message_start", {"type": "message_start", "message": msg})]
            idx = 0
            if req.get("thinking") and stop != "refusal":
                chunks.append(ev("content_block_start", {"type": "content_block_start", "index": 0,
                                                         "content_block": {"type": "thinking", "thinking": "",
                                                                           "signature": ""}}))
                chunks += [ev("content_block_delta", {"type": "content_block_delta", "index": 0,
                                                      "delta": {"type": "thinking_delta", "thinking": w}})
                           for w in think_words]
                chunks.append(ev("content_block_delta", {"type": "content_block_delta", "index": 0,
                                                         "delta": {"type": "signature_delta", "signature": "sig"}}))
                chunks.append(ev("content_block_stop", {"type": "content_block_stop", "index": 0}))
                idx = 1
            chunks.append(ev("content_block_start", {"type": "content_block_start", "index": idx,
                                                     "content_block": {"type": "text", "text": ""}}))
            chunks += [ev("content_block_delta", {"type": "content_block_delta", "index": idx,
                                                  "delta": {"type": "text_delta", "text": w}}) for w in words if w]
            chunks += [ev("content_block_stop", {"type": "content_block_stop", "index": idx}),
                       ev("message_delta", {"type": "message_delta",
                                            "delta": {"stop_reason": stop, "stop_sequence": None},
                                            "usage": {"output_tokens": 5}}),
                       ev("message_stop", {"type": "message_stop"})]
            return self.stream("text/event-stream", chunks, delay)
        self.send(404, {"error": "not found"})


def serve(port=0):
    srv = ThreadingHTTPServer(("127.0.0.1", port), H)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


if __name__ == "__main__":
    s = serve(int(sys.argv[1]) if len(sys.argv) > 1 else 9911)
    print("fake provider on", s.server_address[1], flush=True)
    threading.Event().wait()
