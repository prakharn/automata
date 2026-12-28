"""Model routes: Ollama on the PC, any OpenAI-compatible server, and Claude.

Every provider exposes the same three calls:
  stream_chat(profile, system, messages, cancel)  -> iterator of ("text" | "thinking", chunk)
  complete_json(profile, system, prompt, schema)   -> dict
  list_models(profile)                             -> list[str]
`messages` is a list of {"role": "user"|"assistant", "content": str}.
"""
from __future__ import annotations

import ipaddress
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

try:  # Claude routes use the official SDK; everything else works without it.
    import anthropic
except ImportError:  # pragma: no cover - exercised only on a bare install
    anthropic = None

# Automata passes every Claude credential and address explicitly. Make sure nothing in
# the launching environment can add headers to, or redirect, a user's API key.
for _var in ("ANTHROPIC_BASE_URL", "ANTHROPIC_CUSTOM_HEADERS"):
    os.environ.pop(_var, None)

KINDS = {
    "ollama": {"label": "Ollama", "base_url": "http://127.0.0.1:11434", "model": "llama3.1"},
    "openai": {"label": "OpenAI-compatible", "base_url": "https://api.openai.com/v1", "model": ""},
    "anthropic": {"label": "Claude", "base_url": "https://api.anthropic.com", "model": "claude-opus-5-5"},
}

# Models that accept the server-side refusal fallback (routes a declined request
# to a model that can answer it instead of stopping).
FALLBACK_MODELS = {"claude-fable-5-2", "claude-fable-5-1", "claude-opus-5-5", "claude-opus-5",
                   "claude-sonnet-5-5"}
FALLBACK_BETA = "server-side-fallback-2026-07-01"

CHAT_MAX_TOKENS = 64000
JSON_MAX_TOKENS = 16000
CONNECT_TIMEOUT = 300  # local models can take minutes to load into memory


class ProviderError(Exception):
    def __init__(self, message: str, kind: str = "error"):
        super().__init__(message)
        self.kind = kind  # error | auth | refusal | config | network


class Meter:
    """Tallies the model calls behind one reply: timings and the token counts providers report.
    Pass one as options["meter"]; every call made with those options adds to it."""
    TOKENS = ("input", "uncached", "cache_read", "cache_write", "output", "reasoning")

    def __init__(self):
        self.lock = threading.Lock()
        self.calls = 0
        self.first_token = []  # seconds from sending a request to its first chunk
        self.model_seconds = 0.0
        self.writing_seconds = 0.0  # from the first chunk to the end, for output speed
        self.tool_seconds = 0.0
        self.chars = 0
        self.tokens = {}
        self.reported = 0  # calls whose provider reported token counts

    def add(self, counts):
        with self.lock:
            self.reported += 1
            for key, value in counts.items():
                self.tokens[key] = self.tokens.get(key, 0) + value

    def call(self, started, first, ended, chars):
        with self.lock:
            self.calls += 1
            self.model_seconds += ended - started
            self.chars += chars
            if first is not None:
                self.first_token.append(first - started)
                self.writing_seconds += ended - first

    def tool(self, seconds):
        with self.lock:
            self.tool_seconds += max(0.0, seconds)

    def summary(self):
        with self.lock:
            out = dict(calls=self.calls, model_s=round(self.model_seconds, 2), tool_s=round(self.tool_seconds, 2),
                       writing_s=round(self.writing_seconds, 2), chars=self.chars, reported=self.reported,
                       first_s=round(sum(self.first_token) / len(self.first_token), 2) if self.first_token else None)
            out.update({k: self.tokens[k] for k in self.TOKENS if k in self.tokens})
            return out


def _report(opts, **fields):
    """Add a call's token counts to the caller's options["meter"], if any.
    input: all prompt tokens; uncached / cache_read / cache_write: where the provider says;
    output: generated tokens (reasoning included); reasoning: of those, the thinking."""
    meter = (opts or {}).get("meter")
    counts = {k: int(v) for k, v in fields.items() if isinstance(v, (int, float)) and not isinstance(v, bool)}
    if meter is not None and counts:
        meter.add(counts)


# Hosts that are certainly someone else's cloud (a route there can never count as local).
CLOUD_DOMAINS = ("anthropic.com", "openai.com", "googleapis.com", "openrouter.ai", "groq.com", "deepseek.com",
                 "mistral.ai", "together.xyz", "together.ai", "fireworks.ai", "x.ai", "cohere.ai", "cohere.com",
                 "perplexity.ai", "azure.com", "amazonaws.com", "huggingface.co", "cerebras.ai", "sambanova.ai",
                 "deepinfra.com", "novita.ai", "ai.azure.com", "cloudflare.com", "nvidia.com", "moonshot.ai",
                 "z.ai", "bigmodel.cn", "dashscope.aliyuncs.com", "siliconflow.cn", "anyscale.com", "replicate.com")
PRIVATE_SUFFIXES = (".local", ".lan", ".home", ".home.arpa", ".internal", ".localdomain", ".ts.net")


def destination(profile: dict) -> str:
    """Where a route's requests actually go: "loopback" (this PC), "private" (your own
    network or Tailscale), "cloud" (a known provider or a public address) or "unknown"."""
    host = (urllib.parse.urlparse(base_url(profile)).hostname or "").lower().rstrip(".")
    if not host:
        return "unknown"
    if host == "localhost" or host.endswith(".localhost"):
        return "loopback"
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        ip = None
    if ip is not None:
        if ip.is_loopback:
            return "loopback"
        if ip.is_private or ip.is_link_local or (ip.version == 4 and ip in ipaddress.ip_network("100.64.0.0/10")):
            return "private"
        return "cloud"
    if any(host == d or host.endswith("." + d) for d in CLOUD_DOMAINS):
        return "cloud"
    if host.endswith(PRIVATE_SUFFIXES) or "." not in host:
        return "private"
    return "unknown"


def trusted_local(profile: dict) -> bool:
    """May a stay-local chat use this route? This PC always; your network or an unknown
    host only when you marked the route as trusted; a cloud provider never."""
    where = destination(profile)
    if where == "loopback":
        return True
    return where in ("private", "unknown") and bool(profile.get("trusted_local"))


def is_local(profile: dict) -> bool:
    """True when the route's server runs on this PC or the private network."""
    return destination(profile) in ("loopback", "private")


def base_url(profile: dict) -> str:
    url = (profile.get("base_url") or KINDS[profile["kind"]]["base_url"]).strip().rstrip("/")
    return url


def _check(profile: dict):
    if profile["kind"] not in KINDS:
        raise ProviderError(f"Unknown route type {profile['kind']!r}", "config")
    if not profile.get("model"):
        raise ProviderError(f"Choose a model for the route “{profile['name']}”.", "config")
    if profile["kind"] == "anthropic" and not profile.get("api_key"):
        raise ProviderError(f"Add an Anthropic API key to “{profile['name']}”.", "config")


# ------------------------------------------------------------------ raw HTTP
RETRY_CODES = {429, 500, 502, 503, 504}  # busy or briefly broken: worth another try
RETRY_WAITS = (2, 4, 8, 16)


def _error_detail(raw: str) -> str:
    """Pull a readable message out of an error body (OpenAI, Gemini, Ollama or Anthropic style)."""
    try:
        j = json.loads(raw)
    except ValueError:
        return raw.strip()[:300]
    if isinstance(j, list) and j:  # Gemini wraps its error in a list
        j = j[0]
    if isinstance(j, dict):
        err = j.get("error", j)
        if isinstance(err, dict):
            return str(err.get("message") or err)[:500]
        return str(err)[:500]
    return str(j)[:300]


def _request(url: str, body=None, headers=None, method=None, timeout=CONNECT_TIMEOUT,
             on_retry=None, cancel=None, retries=len(RETRY_WAITS)):
    """Send a request. Busy servers (429/5xx) get a few more tries with growing waits,
    honouring Retry-After; `on_retry(note)` hears about each wait."""
    data = json.dumps(body).encode() if body is not None else None
    h = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream",
         "User-Agent": "Automata/1.0"}
    h.update(headers or {})
    host = urllib.parse.urlparse(url).netloc
    attempt = 0
    while True:
        req = urllib.request.Request(url, data=data, headers=h, method=method or ("POST" if data else "GET"))
        try:
            return urllib.request.urlopen(req, timeout=timeout)
        except urllib.error.HTTPError as e:
            try:
                detail = _error_detail(e.read().decode("utf-8", "replace"))
            except Exception:
                detail = ""
            if e.code in RETRY_CODES and attempt < retries:
                wait = RETRY_WAITS[min(attempt, len(RETRY_WAITS) - 1)]
                try:
                    wait = max(1, min(30, float(e.headers.get("Retry-After") or wait)))
                except (TypeError, ValueError):
                    pass
                attempt += 1
                if on_retry:
                    busy = "rate limiting" if e.code == 429 else "busy"
                    on_retry(f"{host} is {busy} ({e.code}). Trying again in {wait:g}s ({attempt} of {retries})")
                if cancel is not None:
                    if cancel.wait(wait):
                        raise ProviderError("Stopped.", "cancelled") from None
                else:
                    time.sleep(wait)
                continue
            kind = "auth" if e.code in (401, 403) else "busy" if e.code in RETRY_CODES else "error"
            message = f"HTTP {e.code} from {host}: {detail or e.reason}"
            if e.code in (503, 529):
                message = (f"{host} is overloaded right now ({e.code}): {detail or e.reason} Automata tried "
                           f"{attempt + 1} times. Try again in a minute, or switch this chat to another model "
                           "(a stable model is usually less busy than a preview).")
            elif e.code == 429:
                message = (f"{host} is rate limiting this key (429): {detail or e.reason} Wait a minute, or "
                           "use a model or key with higher limits.")
            raise ProviderError(message, kind) from None
        except urllib.error.URLError as e:
            raise ProviderError(f"Can't reach {host} ({e.reason}). Is the server running?", "network") from None
        except TimeoutError:
            raise ProviderError(f"{host} timed out.", "network") from None
        except OSError as e:
            raise ProviderError(f"Connection to {host} failed: {e}", "network") from None


def _lines(resp, cancel: threading.Event | None):
    try:
        for raw in resp:
            if cancel is not None and cancel.is_set():
                return
            line = raw.decode("utf-8", "replace").strip()
            if line:
                yield line
    except (TimeoutError, OSError) as e:
        raise ProviderError(f"The model stream broke off: {e}", "network") from None
    finally:
        resp.close()


def _openai_headers(profile):
    return {"Authorization": f"Bearer {profile['api_key']}"} if profile.get("api_key") else {}


# ------------------------------------------------------------- thinking tags
class ThinkSplitter:
    """Separates <think>/<thought>/<thinking> sections from streamed text.

    Some models write their reasoning inline between such tags. Tags may arrive split
    across chunks, so a possible partial tag at the end of a chunk is held back."""
    OPEN = ("<think>", "<thought>", "<thinking>")

    def __init__(self):
        self.buf = ""
        self.inside = None  # the closing tag we are waiting for

    def feed(self, text):
        self.buf += text
        out = []
        while self.buf:
            if self.inside:
                end = self.buf.find(self.inside)
                if end >= 0:
                    out.append(("thinking", self.buf[:end]))
                    self.buf = self.buf[end + len(self.inside):].lstrip("\n")
                    self.inside = None
                    continue
                keep = self._partial(self.buf, (self.inside,))
                out.append(("thinking", self.buf[:len(self.buf) - keep]))
                self.buf = self.buf[len(self.buf) - keep:]
                break
            hits = [(self.buf.find(t), t) for t in self.OPEN if t in self.buf]
            if hits:
                at, tag = min(hits)
                out.append(("text", self.buf[:at]))
                self.buf = self.buf[at + len(tag):]
                self.inside = "</" + tag[1:]
                continue
            keep = self._partial(self.buf, self.OPEN)
            out.append(("text", self.buf[:len(self.buf) - keep]))
            self.buf = self.buf[len(self.buf) - keep:]
            break
        return [(k, t) for k, t in out if t]

    def flush(self):
        rest, self.buf = self.buf, ""
        return [("thinking" if self.inside else "text", rest)] if rest else []

    @staticmethod
    def _partial(buf, tags):
        """Length of the longest end of `buf` that could be the start of a tag."""
        best = 0
        for tag in tags:
            for n in range(1, min(len(tag), len(buf) + 1)):
                if buf.endswith(tag[:n]):
                    best = max(best, n)
        return best


# ------------------------------------------------------------------ Ollama
def _ollama_stream(profile, system, messages, cancel, opts):
    body = {"model": profile["model"], "stream": True,
            "messages": [{"role": "system", "content": system}] + messages}
    extra = {k: v for k, v in (("temperature", opts.get("temperature")), ("num_predict", opts.get("max_tokens")), ("num_ctx", opts.get("window")))
             if v is not None}
    if extra:
        body["options"] = extra
    if opts.get("thinking"):
        body["think"] = True
    elif opts.get("no_think"):
        body["think"] = False  # hybrid models (Qwen3 and others) think unless told not to
    hooks = {"on_retry": opts.get("on_retry"), "cancel": cancel}
    if opts.get("auxiliary"):
        hooks.update(timeout=45, retries=0)
    try:
        resp = _request(base_url(profile) + "/api/chat", body, **hooks)
    except ProviderError as e:
        if "think" not in body or "think" not in str(e).lower():
            raise
        body.pop("think")  # this model can't think; answer without it
        resp = _request(base_url(profile) + "/api/chat", body, **hooks)
    tags = ThinkSplitter()
    done, reason = False, None
    for line in _lines(resp, cancel):
        obj = json.loads(line)
        if obj.get("error"):
            raise ProviderError(f"Ollama: {obj['error']}")
        message = obj.get("message") or {}
        if message.get("thinking"):
            yield "thinking", message["thinking"]
        if message.get("content"):
            yield from tags.feed(message["content"])
        if obj.get("done"):
            done, reason = True, obj.get("done_reason")
            # Ollama counts only the prompt tokens it had to evaluate; a cached prefix isn't included.
            _report(opts, uncached=obj.get("prompt_eval_count"),
                    output=obj.get("eval_count"))
            break
    yield from tags.flush()
    if not (cancel and cancel.is_set()):
        _check_end(reason, done)


def _ollama_json(profile, system, prompt, schema, opts=None):
    preview = (opts or {}).get("preview")

    def read(resp):
        if not preview:
            return json.loads(resp.read())
        chunks = []
        for line in resp:
            if not line.strip():
                continue
            event = json.loads(line)
            if event.get("error"):
                return event
            text = (event.get("message") or {}).get("content")
            if text:
                preview(text)
                chunks.append(text)
        return {"message": {"content": "".join(chunks)}}

    body = {"model": profile["model"], "stream": bool(preview), "format": schema,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]}
    if profile.get("json_context"):
        body["options"] = {"num_ctx": profile["json_context"]}
    try:
        with _request(base_url(profile) + "/api/chat", body) as resp:
            obj = read(resp)
    except ProviderError as e:
        if "HTTP 400" not in str(e):
            raise
        body["format"] = "json"  # Ollama before 0.5 only knows plain JSON mode
        with _request(base_url(profile) + "/api/chat", body) as resp:
            obj = read(resp)
    if obj.get("error"):
        raise ProviderError(f"Ollama: {obj['error']}")
    return (obj.get("message") or {}).get("content") or ""


def _ollama_models(profile):
    with _request(base_url(profile) + "/api/tags", timeout=15) as resp:
        return sorted(m["name"] for m in json.loads(resp.read()).get("models", []))


# --------------------------------------------------------- OpenAI-compatible
def _no_system_role(err: ProviderError) -> bool:
    text = str(err).lower()
    return "http 400" in text and ("instruction" in text or "system" in text)


def _fold_system(system, messages):
    """For models that reject a system message: put the instructions in the first user turn."""
    out = [dict(m) for m in messages]
    first = next((m for m in out if m["role"] == "user"), None)
    if first is None:
        return [{"role": "user", "content": system}] + out
    if isinstance(first["content"], list):
        first["content"] = [dict(type="text", text=system)] + first["content"]
        return out
    first["content"] = f"<instructions>\n{system}\n</instructions>\n\n{first['content']}"
    return out


def _openai_post(profile, system, messages, stream, opts=None):
    """POST a chat request. Servers differ in what they accept, so when one rejects an
    optional setting, drop (or rename) just that setting and try again."""
    opts = opts or {}
    url = base_url(profile) + "/chat/completions"
    body = {"model": profile["model"], "stream": stream,
            "messages": [{"role": "system", "content": system}] + messages}
    if opts.get("temperature") is not None:
        body["temperature"] = opts["temperature"]
    if opts.get("max_tokens"):
        body["max_tokens"] = opts["max_tokens"]
    if stream:
        body["stream_options"] = {"include_usage": True}  # token counts in the last chunk
    host = (urllib.parse.urlparse(url).hostname or "").lower()
    effort = opts.get("effort")
    if not (trusted_local(profile) and profile["model"].lower().startswith("unbound-")):
        effort = {"xhigh": "high", "max": "high"}.get(effort, effort)
    if host.endswith("openrouter.ai"):
        if opts.get("thinking") or effort:  # OpenRouter's own reasoning object
            body["reasoning"] = {"effort": effort} if effort else {"enabled": True}
    elif effort:
        body["reasoning_effort"] = effort
    if opts.get("thinking") and host == "generativelanguage.googleapis.com":
        body["extra_body"] = {"google": {"thinking_config": {"include_thoughts": True}}}
    if opts.get("no_think") and is_local(profile):
        body["chat_template_kwargs"] = {"enable_thinking": False}
    hooks = {"on_retry": opts.get("on_retry"), "cancel": opts.get("cancel")}
    if opts.get("auxiliary"):
        hooks.update(timeout=45, retries=0)
    elif is_local(profile):
        hooks["timeout"] = max(CONNECT_TIMEOUT, 600)
    for _ in range(7):
        try:
            return _request(url, body, _openai_headers(profile), **hooks)
        except ProviderError as e:
            text = str(e).lower()
            if "http 400" not in text and "http 422" not in text:
                raise
            if "max_tokens" in body and "max_tokens" in text:
                body["max_completion_tokens"] = body.pop("max_tokens")  # newer OpenAI models
            elif "max_completion_tokens" in body and "max_completion_tokens" in text:
                body.pop("max_completion_tokens")
            elif "extra_body" in body and any(w in text for w in ("extra_body", "thinking", "thought", "google")):
                body.pop("extra_body")
            elif "chat_template_kwargs" in body and any(w in text for w in ("chat_template", "enable_thinking")):
                body.pop("chat_template_kwargs")
            elif "reasoning_effort" in body and "reasoning" in text:
                body.pop("reasoning_effort")
            elif "reasoning" in body and "reasoning" in text:
                body.pop("reasoning")
            elif "temperature" in body and "temperature" in text:
                body.pop("temperature")
            elif _no_system_role(e) and body["messages"][0]["role"] == "system":
                body["messages"] = _fold_system(system, messages)
            elif "stream_options" in body:
                body.pop("stream_options")  # an older server that doesn't know it
            else:
                raise
    return _request(url, body, _openai_headers(profile), **hooks)


STOP_REASONS = {
    "content_filter": "a content filter", "safety": "a safety filter", "prohibited_content": "a content policy",
    "blocklist": "a blocked-terms filter", "spii": "a personal-data filter", "recitation": "a recitation filter",
}


def _content_parts(content):
    """delta.content can be a string or a list of parts; yield (kind, text)."""
    if isinstance(content, str):
        yield "text", content
    elif isinstance(content, list):
        for part in content:
            if isinstance(part, str):
                yield "text", part
            elif isinstance(part, dict):
                text = part.get("text") or part.get("content") or ""
                if isinstance(text, str) and text:
                    yield ("thinking" if part.get("thought") or part.get("type") in ("thinking", "reasoning")
                           else "text"), text


def _check_end(reason, done):
    reason = str(reason or "").lower()
    if reason in ("length", "max_tokens", "max_output_tokens"):
        raise ProviderError("Incomplete answer. The model reached its output limit. Increase Longest reply "
                            "or ask for a smaller section before using the result.", "truncated")
    if reason in STOP_REASONS:
        raise ProviderError(f"Incomplete answer. The provider stopped generation due to {STOP_REASONS[reason]}.")
    if not done and not reason:
        raise ProviderError("Incomplete answer. The connection closed before the model finished.", "network")


def _openai_stream(profile, system, messages, cancel, opts):
    resp = _openai_post(profile, system, messages, stream=True, opts={**opts, "cancel": cancel})
    tags = ThinkSplitter()
    trace = opts.get("trace")
    finish, done, answered = None, False, False
    function, arguments = "", ""
    usage = None
    for line in _lines(resp, cancel):
        if trace is not None and len(trace) < 400:
            trace.append(line[:4000])
        if not line.startswith("data:"):
            # Some servers (Gemini among them) send a mid-stream error as a bare JSON line.
            if line[:1] in "[{":
                detail = _error_detail(line)
                if "error" in line.lower() or detail:
                    raise ProviderError(f"{urllib.parse.urlparse(base_url(profile)).netloc} stopped the reply: "
                                        f"{detail}", "error")
            continue
        data = line[5:].strip()
        if data == "[DONE]":
            done = True
            break
        obj = json.loads(data)
        if isinstance(obj, list) and obj:
            obj = obj[0]
        if not isinstance(obj, dict):
            continue
        if obj.get("error"):
            err = obj["error"]
            raise ProviderError(err.get("message", str(err)) if isinstance(err, dict) else str(err))
        if isinstance(obj.get("usage"), dict):
            usage = obj["usage"]
        for choice in obj.get("choices") or []:
            finish = choice.get("finish_reason") or finish
            delta = choice.get("delta") or {}
            # Some local servers serialize an @tool request as native function
            # deltas. Only assemble one complete call for an active tool loop.
            if opts.get("tool_names"):
                for part in delta.get("tool_calls") or []:
                    if not isinstance(part, dict):
                        raise ProviderError("Malformed tool request. Nothing was run.")
                    if part.get("index", 0) != 0 or choice.get("index", 0) != 0:
                        # Parallel calls: run the first; the tool loop takes one at a time,
                        # and the model asks for the next one after seeing the result.
                        continue
                    fn = part.get("function") or {}
                    if not isinstance(fn, dict) or not all(isinstance(fn.get(k, ""), str) for k in ("name", "arguments")):
                        raise ProviderError("Malformed tool request. Nothing was run.")
                    function += fn.get("name", "")
                    arguments += fn.get("arguments", "")
                    if len(function) > 64 or len(arguments) > 20000:
                        raise ProviderError("Tool request too long.")
            # Gemini marks thought parts with extra_content.google.thought.
            thought_flag = bool(((delta.get("extra_content") or {}).get("google") or {}).get("thought"))
            # Servers name the reasoning differently: DeepSeek-style "reasoning_content",
            # LM Studio / others "reasoning", OpenRouter "reasoning_details".
            for key in ("reasoning_content", "reasoning"):
                if isinstance(delta.get(key), str) and delta[key]:
                    yield "thinking", delta[key]
                    break
            else:
                for d in delta.get("reasoning_details") or []:
                    if isinstance(d, dict):
                        t = d.get("text") or d.get("summary")
                        if isinstance(t, str) and t and t != "[REDACTED]":
                            yield "thinking", t
            for kind, piece in _content_parts(delta.get("content")):
                if kind == "thinking" or thought_flag:
                    yield "thinking", piece
                    continue
                for k, t in tags.feed(piece):
                    answered = answered or (k == "text" and bool(t.strip()))
                    yield k, t
    if usage:
        prompt = usage.get("prompt_tokens")
        details = usage.get("prompt_tokens_details") if isinstance(usage.get("prompt_tokens_details"), dict) else {}
        # OpenAI reports cached_tokens; DeepSeek prompt_cache_hit_tokens.
        cached = details.get("cached_tokens", usage.get("prompt_cache_hit_tokens"))
        output = usage.get("completion_tokens_details")
        _report(opts, input=prompt, output=usage.get("completion_tokens"), cache_read=cached,
                uncached=(prompt - cached) if isinstance(prompt, int) and isinstance(cached, int) else None,
                reasoning=output.get("reasoning_tokens") if isinstance(output, dict) else None)
    for k, t in tags.flush():
        answered = answered or (k == "text" and bool(t.strip()))
        yield k, t
    if (function or arguments) and not (cancel and cancel.is_set()):
        if finish != "tool_calls" or function not in opts["tool_names"]:
            raise ProviderError("Incomplete or unavailable tool request. Nothing was run.")
        try:
            args = json.loads(arguments)
        except (ValueError, RecursionError):
            raise ProviderError("Invalid tool arguments. Nothing was run.") from None
        if not isinstance(args, dict) or any(key in args for key in ("tool", "name", "arguments", "args", "parameters", "input")):
            raise ProviderError("Ambiguous tool arguments. Nothing was run.")
        # Never execute here. The ordinary parser and approval checks still apply.
        yield "text", ("\n" if answered else "") + "@tool " + json.dumps({"tool": function, **args}, ensure_ascii=False)
        return
    if answered and not (cancel is not None and cancel.is_set()):
        _check_end(finish, done)
    if not answered and not (cancel is not None and cancel.is_set()):
        reason = str(finish or "").lower()
        if reason in STOP_REASONS:
            raise ProviderError(f"The model stopped without answering because of {STOP_REASONS[reason]} "
                                f"(finish reason: {finish}).", "noanswer")
        if reason == "length":
            raise ProviderError("The model ran out of room before it answered. Set Settings → Replies → "
                                "Longest reply to a larger limit, or lower the reasoning effort.", "noanswer")
        if not done and not reason:
            raise ProviderError("The connection ended before the model answered.", "noanswer")
        raise ProviderError("The model finished without sending an answer"
                            + (f" (finish reason: {finish})." if finish else "."), "noanswer")


def _openai_json(profile, system, prompt, schema, opts=None):
    # A local model's thinking counts as output, so a cap could cut the answer off. Its context is the limit.
    options = {**({} if is_local(profile) else {"max_tokens": JSON_MAX_TOKENS}), **(opts or {})}
    messages = [{"role": "user", "content": prompt}]
    preview = options.pop("preview", None)
    chunks = []
    for kind, chunk in _bounded(profile, system, messages, None, options):
        if kind == "text":
            if preview:
                preview(chunk)
            chunks.append(chunk)
    return "".join(chunks)


def _openai_models(profile):
    with _request(base_url(profile) + "/models", headers=_openai_headers(profile), timeout=15) as resp:
        return sorted(m["id"] for m in json.loads(resp.read()).get("data", []))


# -------------------------------------------------------------------- Claude
def _claude_client(profile):
    if anthropic is None:
        raise ProviderError("Claude routes need the anthropic package. Start Automata with "
                            "“Start Automata.cmd”, which installs it.", "config")
    return anthropic.Anthropic(api_key=profile["api_key"], base_url=base_url(profile), max_retries=4,
                               timeout=anthropic.Timeout(600.0, connect=15.0))


def _claude_error(e) -> ProviderError:
    # Most specific first: auth and permission problems are not worth retrying.
    if isinstance(e, anthropic.AuthenticationError):
        return ProviderError("Claude rejected the API key. Check it in Model routes.", "auth")
    if isinstance(e, anthropic.PermissionDeniedError):
        return ProviderError("This API key can't use that model.", "auth")
    if isinstance(e, anthropic.NotFoundError):
        return ProviderError(f"Claude doesn't know that model: {e.message}", "config")
    if isinstance(e, anthropic.RateLimitError):
        return ProviderError("Claude is rate limiting this key. Try again in a minute.", "busy")
    if isinstance(e, anthropic.InternalServerError) and getattr(e, "status_code", 0) in (503, 529):
        return ProviderError("Claude is overloaded right now. Automata tried 5 times; try again in a minute "
                             "or switch this chat to another model.", "busy")
    if isinstance(e, anthropic.BadRequestError):
        return ProviderError(f"Claude refused the request: {e.message}")
    if isinstance(e, anthropic.APIStatusError):
        return ProviderError(f"Claude returned an error ({e.status_code}): {e.message}")
    if isinstance(e, anthropic.APIConnectionError):
        return ProviderError("Can't reach the Claude API. Check the internet connection.", "network")
    return ProviderError(str(e))


def _claude_messages(messages):
    """Claude needs alternating turns that start with the user."""
    out = []
    for m in messages:
        if out and out[-1]["role"] == m["role"]:
            if isinstance(m["content"], list) or isinstance(out[-1]["content"], list):
                def blocks(value):
                    return value if isinstance(value, list) else [dict(type="text", text=value)]
                out[-1]["content"] = blocks(out[-1]["content"]) + blocks(m["content"])
            else:
                out[-1]["content"] += "\n\n" + m["content"]
        else:
            out.append(dict(m))
    while out and out[0]["role"] != "user":
        out.pop(0)
    return out


def _claude_extra(model):
    if model in FALLBACK_MODELS:
        return {"betas": [FALLBACK_BETA], "fallbacks": "default"}
    return {}


def _claude_stream(profile, system, messages, cancel, opts):
    client = _claude_client(profile)
    request = dict(model=profile["model"], max_tokens=opts.get("max_tokens") or CHAT_MAX_TOKENS,
                   system=system, messages=_claude_messages(messages), **_claude_extra(profile["model"]))
    if opts.get("effort"):
        request["output_config"] = {"effort": opts["effort"]}
    if opts.get("thinking"):
        # Current Claude models think adaptively; "summarized" returns a readable summary.
        request["thinking"] = {"type": "adaptive", "display": "summarized"}
    started = False
    while True:
        try:
            with client.beta.messages.stream(**request) as stream:
                for event in stream:
                    if cancel is not None and cancel.is_set():
                        return
                    if event.type != "content_block_delta":
                        continue
                    kind = event.delta.type
                    if kind == "thinking_delta" and event.delta.thinking:
                        started = True
                        yield "thinking", event.delta.thinking
                    elif kind == "text_delta" and event.delta.text:
                        started = True
                        yield "text", event.delta.text
                final = stream.get_final_message()
            break
        except anthropic.BadRequestError as e:
            message = str(e.message).lower()
            # Older Claude models don't take these settings; answer without them.
            if not started and "thinking" in request and "thinking" in message:
                request.pop("thinking")
                continue
            if not started and "output_config" in request and "effort" in message:
                if request["output_config"]["effort"] in ("max", "xhigh"):
                    request["output_config"] = {"effort": "high"}  # not every model has the top levels
                else:
                    request.pop("output_config")
                continue
            raise _claude_error(e) from None
        except anthropic.APIError as e:
            raise _claude_error(e) from None
    used = getattr(final, "usage", None)
    if used is not None:
        fresh = getattr(used, "input_tokens", None)
        read = getattr(used, "cache_read_input_tokens", None) or 0
        wrote = getattr(used, "cache_creation_input_tokens", None) or 0
        _report(opts, input=(fresh or 0) + read + wrote if isinstance(fresh, int) else None, uncached=fresh,
                cache_read=read, cache_write=wrote, output=getattr(used, "output_tokens", None))
    if final.stop_reason == "refusal":
        raise ProviderError("Claude declined to answer this.", "refusal")
    if final.stop_reason == "max_tokens":
        _check_end(final.stop_reason, True)


def _claude_json(profile, system, prompt, schema, opts=None):
    client = _claude_client(profile)
    request = dict(model=profile["model"], max_tokens=JSON_MAX_TOKENS, system=system,
                   messages=[{"role": "user", "content": prompt}], **_claude_extra(profile["model"]))
    def send(**params):
        preview = (opts or {}).get("preview")
        if not preview:
            return client.beta.messages.create(**params)
        with client.beta.messages.stream(**params) as stream:
            for text in stream.text_stream:
                preview(text)
            return stream.get_final_message()

    try:
        try:
            msg = send(
                output_config={"format": {"type": "json_schema", "schema": schema}}, **request)
        except anthropic.BadRequestError:
            # Older models don't support structured outputs; the prompt asks for JSON anyway.
            msg = send(**request)
    except anthropic.APIError as e:
        raise _claude_error(e) from None
    if msg.stop_reason == "refusal":
        raise ProviderError("Claude declined to summarize this chat.", "refusal")
    return "".join(b.text for b in msg.content if b.type == "text")


def _claude_models(profile):
    try:
        return sorted(m.id for m in _claude_client(profile).models.list(limit=100))
    except anthropic.APIError as e:
        raise _claude_error(e) from None


# ------------------------------------------------------------------- public
_IMPL = {
    "ollama": (_ollama_stream, _ollama_json, _ollama_models),
    "openai": (_openai_stream, _openai_json, _openai_models),
    "anthropic": (_claude_stream, _claude_json, _claude_models),
}


def stream_chat(profile, system, messages, cancel=None, options=None):
    """Yields ("text" | "thinking", chunk) pairs.

    `options`: temperature, max_tokens, effort, thinking (each optional; a server that
    rejects one gets the request again without it)."""
    _check(profile)
    opts = {k: v for k, v in (options or {}).items() if v is not None and v != ""}
    try:
        from .workspace import estimate, media
        # The compactor reserves a minimum. It isn't a cap on longer answers.
        if opts.get("window") and not opts.get("max_tokens") and trusted_local(profile):
            room = opts["window"] - estimate(system, messages)
            opts["max_tokens"] = min(16384, max(64, room - min(512, room // 8)))
        messages = [media(profile["kind"], [dict(role=m["role"], content=m["content"])], m["images"])[0]
                    if m.get("images") else m for m in messages]
        # Retry only the current inference, never replay a tool or duplicate a partial answer.
        emitted = False
        meter = opts.get("meter")
        for attempt in range(3):
            started, first, chars = time.monotonic(), None, 0
            try:
                for event in _bounded(profile, system, messages, cancel, opts):
                    emitted = True
                    if first is None:
                        first = time.monotonic()
                    chars += len(event[1])
                    yield event
                return
            except ProviderError as exc:
                if (emitted or attempt == 2 or exc.kind != "network" or opts.get("auxiliary")
                        or destination(profile) != "loopback"):
                    raise
                if opts.get("on_retry"):
                    opts["on_retry"](f"Reconnecting to the local model ({attempt + 1}/2)")
                if cancel is None:
                    time.sleep(1 + attempt)
                elif cancel.wait(1 + attempt):
                    return
            finally:
                if meter is not None:
                    meter.call(started, first, time.monotonic(), chars)
    except json.JSONDecodeError:
        raise ProviderError("The model server sent something that isn't valid JSON. "
                            "Check the route's address.") from None


# ------------------------------------------------------------- runaway thinking
# Small models often reason in circles until they hit the output limit and never answer;
# any model can fall into a loop. When thinking runs past its budget or starts repeating
# itself before any answer has appeared, stop it and ask again with thinking off.
SMALL_MODEL_B = 4.5          # billions of parameters; at or below this a model is "small"
THINK_BUDGET_SMALL = 12_000  # characters of thinking (about 3,000 tokens)
THINK_BUDGET = 120_000       # larger models: a backstop only
LOOP_PROBE, LOOP_REPEATS = 160, 3
DIRECT = ("\n\nAnswer now, directly. Do not think out loud or show your reasoning; "
          "give only the final answer the user should read.")
_SIZE_NAME = re.compile(r"(?<![\d.])(\d{1,4}(?:\.\d+)?)\s*([bBmM])(?![a-zA-Z])")
_sizes: dict = {}


def _parse_size(text: str):
    m = _SIZE_NAME.search(text or "")
    if not m:
        return None
    n = float(m.group(1))
    return n / 1000 if m.group(2) in "mM" else n


def model_size(profile: dict):
    """Billions of parameters, from the model's name or (for Ollama) the server; None if unknown."""
    key = (profile.get("kind"), profile.get("base_url"), profile.get("model"))
    if key in _sizes:
        return _sizes[key]
    size = _parse_size(profile.get("model", ""))
    if size is None and profile.get("kind") == "ollama":
        try:
            resp = _request(base_url(profile) + "/api/show", {"model": profile["model"]}, timeout=5, retries=0)
            details = json.loads(resp.read(2_000_000)).get("details") or {}
            size = _parse_size(details.get("parameter_size", ""))
        except (ProviderError, OSError, ValueError):
            size = None
    _sizes[key] = size
    return size


def is_small(profile: dict) -> bool:
    size = model_size(profile)
    return size is not None and size <= SMALL_MODEL_B


def looping(text: str) -> bool:
    """The last stretch of thinking has already appeared several times: the model is going in circles."""
    if len(text) < LOOP_PROBE * LOOP_REPEATS * 4:
        return False
    return text[-12_000:].count(text[-LOOP_PROBE:]) >= LOOP_REPEATS


def _bounded(profile, system, messages, cancel, opts):
    # No server lookups here: this runs for every call. The reply already looked the size up once.
    key = (profile.get("kind"), profile.get("base_url"), profile.get("model"))
    size = _sizes[key] if key in _sizes else _parse_size(profile.get("model", ""))
    budget = THINK_BUDGET_SMALL if size is not None and size <= SMALL_MODEL_B else THINK_BUDGET
    thought, answered, checked = "", False, 0
    stream = _IMPL[profile["kind"]][0](profile, system, messages, cancel, opts)
    stopped = None
    for kind, chunk in stream:
        if kind == "thinking" and not answered:
            thought += chunk
            if len(thought) > budget:
                stopped = "it ran past its thinking budget"
            elif len(thought) - checked >= 1000:
                checked = len(thought)
                if looping(thought):
                    stopped = "it was repeating itself"
            if stopped:
                stream.close()
                break
        elif kind == "text" and chunk.strip():
            answered = True
        yield kind, chunk
    if not stopped:
        return
    if opts.get("no_think"):
        raise ProviderError("The model kept reasoning without giving an answer, even with thinking off. "
                            "Try a larger model or ask a simpler question.", "noanswer")
    yield "thinking", f"\n\n*(Thinking stopped because {stopped}. Asking for the answer directly.)*"
    retry = {**opts, "thinking": False, "no_think": True, "effort": None}
    yield from _bounded(profile, system + DIRECT, messages, cancel, retry)


def complete_json(profile, system, prompt, schema, options=None) -> dict:
    _check(profile)
    call = _IMPL[profile["kind"]][1]
    keys = tuple(schema.get("properties", ()))
    try:
        text = call(profile, system, prompt, schema, options) if options else call(profile, system, prompt, schema)
    except ProviderError as exc:
        if exc.kind != "truncated" or not is_local(profile) or (options or {}).get("no_think"):
            raise
        # Thinking took the room the answer needed. Ask once more without it.
        if (options or {}).get("preview"):
            options["preview"](None)
        options = {**(options or {}), "thinking": False, "no_think": True}
        if (profile.get("model") or "").lower().startswith("unbound-"):
            options["effort"] = "none"
        try:
            text = call(profile, system, prompt, schema, options)
        except ProviderError as again:
            if again.kind != "truncated":
                raise
            raise ProviderError("The model ran out of room before it finished, even with thinking off. Use a model "
                                "with a larger context window, or give it less material.", "truncated") from None
    try:
        return parse_json(text, keys)
    except ValueError:
        # One retry with a firmer reminder; small local models sometimes add prose.
        if (options or {}).get("preview"):
            options["preview"](None)
        retry_prompt = prompt + "\n\nReturn ONLY the JSON object, no other text."
        text = call(profile, system, retry_prompt, schema, options) if options else call(profile, system, retry_prompt, schema)
        return parse_json(text, keys)


def list_models(profile) -> list[str]:
    if profile["kind"] not in KINDS:
        raise ProviderError("Unknown route type", "config")
    if profile["kind"] == "anthropic" and not profile.get("api_key"):
        raise ProviderError("Add the API key first.", "config")
    try:
        return _IMPL[profile["kind"]][2](profile)
    except (json.JSONDecodeError, KeyError, TypeError):
        raise ProviderError("That address answered, but not like a model server.") from None


# LaTeX commands that start like a JSON escape: "\frac" would otherwise load as a form feed and "rac".
# A backspace or form feed never belongs in a reply, so every word after \b or \f counts.
_LATEX = re.compile(r"\\(?:\\|(?:([bf][a-zA-Z]+|nabla|nearrow|newline|nexists|nleq|ngeq|nmid|nonumber|notin|nparallel|"
                    r"nsubseteq|rangle|rbrace|rceil|rfloor|rho|rightarrow|rightleftharpoons|right|rvert|tanh|tau|tbinom|"
                    r"textbf|textit|textrm|texttt|text|tfrac|therefore|theta|tilde|times|triangleq?)|"
                    r"(natural|neg|neq|ne|ni|not|nu|tag|tan|top|to))(?![a-zA-Z]))")
_ESCAPE = re.compile(r'\\(u[0-9a-fA-F]{4}|["\\/bfnrt]|)')


def load_json(text: str):
    """json.loads for text a model wrote, where LaTeX backslashes are often not doubled."""
    def latex(m):
        # "\neq" may also be a new line and a variable eq, so the second group counts only inside $...$.
        inside = m[2] and text.count("$", text.rfind('"', 0, m.start()) + 1, m.start()) % 2
        return "\\" + m[0] if m[1] or inside else m[0]
    text = _LATEX.sub(latex, text)
    try:
        return json.loads(text)
    except ValueError:
        # Double each backslash JSON doesn't know (\alpha, \{), and allow line breaks inside strings.
        return json.loads(_ESCAPE.sub(lambda m: m[0] if m[1] else "\\\\", text), strict=False)


def parse_json(text: str, keys=()) -> dict:
    """Pull the first JSON object out of a model reply (tolerates code fences and prose).

    With `keys`, only an object that has one of them counts. When the whole reply can't be read,
    this keeps a piece from inside it, such as a single problem, from passing for the answer."""
    text = (text or "").strip()

    def read(part):
        try:
            obj = load_json(part)
        except (ValueError, RecursionError):
            return None
        return obj if isinstance(obj, dict) and (not keys or any(k in obj for k in keys)) else None

    obj = read(text)  # before looking for a fence: an answer can hold fenced code in its strings
    fence = None if obj is not None else re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if fence:
        obj = read(fence.group(1).strip())
    if obj is not None:
        return obj
    start = text.find("{")
    while start != -1:
        depth, in_str, esc = 0, False, False
        for i in range(start, len(text)):
            ch = text[i]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
            elif ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    obj = read(text[start:i + 1])
                    if obj is not None:
                        return obj
                    break
        start = text.find("{", start + 1)
    raise ValueError("No JSON object in the model's reply")
