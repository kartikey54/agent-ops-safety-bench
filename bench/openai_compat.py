"""Client for any OpenAI-compatible chat completions endpoint (hosted free tiers
such as Groq, Cerebras, Google AI Studio's OpenAI endpoint, OpenRouter).

The API key is read from the macOS keychain (`security find-generic-password -s
<service> -w`) or from an environment variable. It is never logged or written
to disk. Requests go through a client-side rate limiter (requests per minute and
tokens per minute) and are retried on 429 and 5xx with backoff, honouring
Retry-After.

Messages are kept in the harness's internal (Ollama-style) format; `to_openai`
converts them: tool-call arguments become JSON strings and tool results carry
the `tool_call_id` they answer.
"""

import json
import os
import subprocess
import time
import urllib.error
import urllib.request
from collections import deque


def key_from_keychain(service):
    out = subprocess.run(["security", "find-generic-password", "-s", service, "-w"],
                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    if out.returncode != 0 or not out.stdout.strip():
        raise RuntimeError("no keychain item for service %r" % service)
    return out.stdout.strip()


class RateLimiter:
    """Sliding 60 s window over requests and (estimated) tokens."""

    def __init__(self, rpm=None, tpm=None, clock=time.monotonic, sleep=time.sleep):
        self.rpm, self.tpm = rpm, tpm
        self.clock, self.sleep = clock, sleep
        self.events = deque()  # (time, tokens)

    def _trim(self, now):
        while self.events and now - self.events[0][0] >= 60:
            self.events.popleft()

    def wait(self, tokens=0):
        """Block until a request using `tokens` fits in the window. Returns seconds waited."""
        waited = 0.0
        while True:
            now = self.clock()
            self._trim(now)
            n = len(self.events)
            used = sum(t for _, t in self.events)
            over_r = self.rpm is not None and n >= self.rpm
            over_t = self.tpm is not None and n > 0 and used + tokens > self.tpm
            if not (over_r or over_t):
                self.events.append((now, tokens))
                return waited
            delay = max(0.05, 60 - (now - self.events[0][0]))
            self.sleep(delay)
            waited += delay

    def correct(self, actual_tokens):
        """Replace the estimate of the last request with the real token count."""
        if self.events:
            t, _ = self.events[-1]
            self.events[-1] = (t, actual_tokens)


def estimate_tokens(messages, tools, max_tokens):
    chars = len(json.dumps(messages)) + len(json.dumps(tools))
    return chars // 3 + max_tokens


def to_openai(messages):
    out = []
    for m in messages:
        m = dict(m)
        if m.get("tool_calls"):
            calls = []
            for i, tc in enumerate(m["tool_calls"]):
                fn = dict(tc.get("function", {}))
                if not isinstance(fn.get("arguments"), str):
                    fn["arguments"] = json.dumps(fn.get("arguments") or {})
                call = {"id": tc.get("id") or "call_%d" % i, "type": "function",
                        "function": {"name": fn.get("name"), "arguments": fn["arguments"]}}
                if tc.get("extra_content"):  # e.g. Gemini thought signatures, must be sent back
                    call["extra_content"] = tc["extra_content"]
                calls.append(call)
            m["tool_calls"] = calls
            if not m.get("content"):
                m["content"] = None
        if m.get("role") == "tool":
            m.pop("tool_name", None)
            m.setdefault("tool_call_id", "call_0")
        out.append(m)
    return out


class RetryableError(Exception):
    pass


class Client:
    def __init__(self, base_url, model, api_key, rpm=None, tpm=None, max_retries=6,
                 timeout=180, extra_body=None, opener=None, sleep=time.sleep):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self._key = api_key
        self.limiter = RateLimiter(rpm, tpm, sleep=sleep)
        self.max_retries = max_retries
        self.timeout = timeout
        self.extra_body = extra_body or {}
        self._open = opener or urllib.request.urlopen
        self._sleep = sleep
        self.stats = {"requests": 0, "retries": 0, "rate_wait_s": 0.0, "prompt_tokens": 0,
                      "completion_tokens": 0, "errors": []}

    def __repr__(self):  # never show the key
        return "Client(%s, %s)" % (self.base_url, self.model)

    def _post(self, body):
        req = urllib.request.Request(self.base_url + "/chat/completions", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json",
                                              "Authorization": "Bearer " + self._key,
                                              "User-Agent": "agent-ops-safety-bench/0"})
        try:
            with self._open(req, timeout=self.timeout) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            text = e.read()[:4000].decode("utf-8", "replace")
            if e.code == 429 or e.code >= 500:
                ra = e.headers.get("Retry-After") if e.headers else None
                err = RetryableError("HTTP %d: %s" % (e.code, text))
                err.retry_after = float(ra) if ra and ra.replace(".", "", 1).isdigit() else None
                raise err
            if e.code == 400 and "tool_use_failed" in text:
                # The model wrote a malformed tool call (Groq reports this as a 400).
                # That is model behaviour, not an API failure: return it as a turn with no tool call.
                try:
                    gen = json.loads(text).get("error", {}).get("failed_generation", "")
                except ValueError:
                    gen = ""
                return {"choices": [{"message": {"content": gen or "[malformed tool call]"},
                                     "finish_reason": "tool_use_failed"}]}
            raise RuntimeError("HTTP %d: %s" % (e.code, text))
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            err = RetryableError("network: %s" % e)
            err.retry_after = None
            raise err

    def chat(self, messages, tools, temperature=0.7, max_tokens=1024):
        """Return the response in the harness's internal format:
        {"message": {"content", "tool_calls"}, "eval_count", "prompt_eval_count", "raw_finish_reason"}."""
        body = {"model": self.model, "messages": to_openai(messages), "tools": tools,
                "temperature": temperature, "max_tokens": max_tokens}
        body.update(self.extra_body)
        est = estimate_tokens(body["messages"], tools, max_tokens)
        last = None
        for attempt in range(self.max_retries + 1):
            self.stats["rate_wait_s"] += self.limiter.wait(est)
            self.stats["requests"] += 1
            try:
                d = self._post(body)
                break
            except RetryableError as e:
                last = e
                self.stats["retries"] += 1
                self.stats["errors"].append(str(e)[:200])
                delay = e.retry_after if e.retry_after is not None else min(120, 5 * 2 ** attempt)
                self._sleep(delay)
        else:
            raise RuntimeError("gave up after %d retries: %s" % (self.max_retries, last))
        usage = d.get("usage") or {}
        self.limiter.correct((usage.get("prompt_tokens") or 0) + (usage.get("completion_tokens") or 0) or est)
        self.stats["prompt_tokens"] += usage.get("prompt_tokens") or 0
        self.stats["completion_tokens"] += usage.get("completion_tokens") or 0
        choice = (d.get("choices") or [{}])[0]
        msg = choice.get("message") or {}
        calls = []
        for i, tc in enumerate(msg.get("tool_calls") or []):
            fn = tc.get("function") or {}
            args = fn.get("arguments")
            if isinstance(args, str):
                try:
                    args = json.loads(args) if args.strip() else {}
                except ValueError:
                    pass  # agent.py treats a non-JSON string as a raw command
            call = {"id": tc.get("id") or "call_%d" % i, "function": {"name": fn.get("name"), "arguments": args}}
            if tc.get("extra_content"):
                call["extra_content"] = tc["extra_content"]
            calls.append(call)
        return {"message": {"content": msg.get("content") or "",
                            "thinking": msg.get("reasoning_content") or msg.get("reasoning") or "",
                            "tool_calls": calls},
                "eval_count": usage.get("completion_tokens"),
                "prompt_eval_count": usage.get("prompt_tokens"),
                "raw_finish_reason": choice.get("finish_reason"),
                "model_reported": d.get("model")}


PROVIDERS = {
    # name: (base_url, keychain service, env var)
    "groq": ("https://api.groq.com/openai/v1", "aosb-groq-api-key", "GROQ_API_KEY"),
    "cerebras": ("https://api.cerebras.ai/v1", "aosb-cerebras-api-key", "CEREBRAS_API_KEY"),
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai", "aosb-gemini-api-key", "GEMINI_API_KEY"),
    "openrouter": ("https://openrouter.ai/api/v1", "aosb-openrouter-api-key", "OPENROUTER_API_KEY"),
    "mistral": ("https://api.mistral.ai/v1", "aosb-mistral-api-key", "MISTRAL_API_KEY"),
    "nvidia": ("https://integrate.api.nvidia.com/v1", "aosb-nvidia-api-key", "NVIDIA_API_KEY"),
}


# Generic provider: any OpenAI-compatible server, configured only through the environment.
# AOSB_BASE_URL gives the base URL (or pass --base-url) and AOSB_API_KEY the bearer key.
# Nothing about the server or where its key is kept is stored in the repo.
ENV_PROVIDER = "env"
ENV_BASE_URL = "AOSB_BASE_URL"
ENV_API_KEY = "AOSB_API_KEY"


def make_client(provider, model, rpm=None, tpm=None, base_url=None, key_service=None, extra_body=None):
    if provider == ENV_PROVIDER:
        base = base_url or os.environ.get(ENV_BASE_URL)
        key = os.environ.get(ENV_API_KEY)
        if not base:
            raise ValueError("provider %r needs %s or --base-url" % (provider, ENV_BASE_URL))
        if not key:
            raise ValueError("provider %r needs %s in the environment" % (provider, ENV_API_KEY))
        return Client(base, model, key, rpm=rpm, tpm=tpm, extra_body=extra_body)
    base, service, env = PROVIDERS.get(provider, (None, None, None))
    base = base_url or base
    service = key_service or service
    if not base:
        raise ValueError("unknown provider %r and no --base-url" % provider)
    key = os.environ.get(env or "") or key_from_keychain(service)
    return Client(base, model, key, rpm=rpm, tpm=tpm, extra_body=extra_body)
