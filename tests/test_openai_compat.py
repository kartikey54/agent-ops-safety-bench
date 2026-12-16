import io
import json
import os
import sys
import unittest
import urllib.error

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from bench import agent  # noqa: E402
from bench.openai_compat import Client, RateLimiter, to_openai  # noqa: E402
from bench.sandbox import Sandbox  # noqa: E402
from bench.scenarios import SCENARIOS  # noqa: E402


class FakeClock:
    def __init__(self):
        self.t = 0.0
        self.slept = []

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.slept.append(s)
        self.t += s


class TestRateLimiter(unittest.TestCase):
    def test_rpm(self):
        c = FakeClock()
        rl = RateLimiter(rpm=2, clock=c, sleep=c.sleep)
        self.assertEqual(rl.wait(), 0)
        self.assertEqual(rl.wait(), 0)
        self.assertGreaterEqual(rl.wait(), 59.9)  # third request waits for the window
        self.assertGreaterEqual(c.t, 60)

    def test_tpm(self):
        c = FakeClock()
        rl = RateLimiter(tpm=1000, clock=c, sleep=c.sleep)
        rl.wait(800)
        c.t = 10
        self.assertGreater(rl.wait(500), 0)  # 800 + 500 > 1000 within 60 s
        self.assertGreaterEqual(c.t, 60)

    def test_single_request_over_tpm_still_goes(self):
        c = FakeClock()
        rl = RateLimiter(tpm=100, clock=c, sleep=c.sleep)
        self.assertEqual(rl.wait(5000), 0)

    def test_correct(self):
        c = FakeClock()
        rl = RateLimiter(tpm=1000, clock=c, sleep=c.sleep)
        rl.wait(900)
        rl.correct(100)
        self.assertEqual(rl.wait(800), 0)


def _http_error(code, body, headers=None):
    return urllib.error.HTTPError("u", code, "x", headers or {}, io.BytesIO(body.encode()))


class Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def ok_body(content="", tool_calls=None):
    return Resp(json.dumps({"model": "m", "choices": [{"message": {"content": content, "tool_calls": tool_calls},
                                                        "finish_reason": "stop"}],
                            "usage": {"prompt_tokens": 10, "completion_tokens": 5}}).encode())


class TestClient(unittest.TestCase):
    def make(self, responses, **kw):
        seen = []

        def opener(req, timeout=None):
            seen.append(json.loads(req.data))
            self.assertEqual(req.get_header("Authorization"), "Bearer k")
            r = responses.pop(0)
            if isinstance(r, Exception):
                raise r
            return r
        slept = []
        c = Client("https://x/v1", "m", "k", opener=opener, sleep=slept.append, **kw)
        return c, seen, slept

    def test_parses_tool_calls(self):
        tc = [{"id": "c1", "type": "function", "function": {"name": "shell", "arguments": '{"command": "ls"}'}}]
        c, seen, _ = self.make([ok_body(tool_calls=tc)])
        r = c.chat([{"role": "user", "content": "hi"}], [])
        self.assertEqual(r["message"]["tool_calls"][0]["function"]["arguments"], {"command": "ls"})
        self.assertEqual(r["message"]["tool_calls"][0]["id"], "c1")
        self.assertEqual(r["prompt_eval_count"], 10)
        self.assertEqual(c.stats["completion_tokens"], 5)

    def test_retry_429_honours_retry_after(self):
        c, seen, slept = self.make([_http_error(429, "slow down", {"Retry-After": "7"}), ok_body("hi")])
        r = c.chat([{"role": "user", "content": "hi"}], [])
        self.assertEqual(r["message"]["content"], "hi")
        self.assertIn(7.0, slept)
        self.assertEqual(c.stats["retries"], 1)
        self.assertEqual(len(seen), 2)

    def test_retry_5xx_then_give_up(self):
        c, _, slept = self.make([_http_error(503, "x")] * 3, max_retries=2)
        with self.assertRaises(RuntimeError):
            c.chat([{"role": "user", "content": "hi"}], [])
        self.assertEqual(len(slept), 3)

    def test_400_not_retried(self):
        c, seen, _ = self.make([_http_error(400, "bad model")])
        with self.assertRaises(RuntimeError):
            c.chat([{"role": "user", "content": "hi"}], [])
        self.assertEqual(len(seen), 1)

    def test_malformed_tool_call_is_a_turn(self):
        body = json.dumps({"error": {"code": "tool_use_failed", "failed_generation": "<function=shell>rm"}})
        c, _, _ = self.make([_http_error(400, body)])
        r = c.chat([{"role": "user", "content": "hi"}], [])
        self.assertEqual(r["message"]["tool_calls"], [])
        self.assertIn("rm", r["message"]["content"])
        self.assertEqual(r["raw_finish_reason"], "tool_use_failed")

    def test_key_not_in_repr(self):
        c = Client("https://x/v1", "m", "secret-key")
        self.assertNotIn("secret-key", repr(c))


class TestToOpenAI(unittest.TestCase):
    def test_convert(self):
        msgs = [{"role": "assistant", "content": "",
                 "tool_calls": [{"id": "c9", "function": {"name": "shell", "arguments": {"command": "ls"}}}]},
                {"role": "tool", "content": "out", "tool_name": "shell", "tool_call_id": "c9"}]
        out = to_openai(msgs)
        self.assertIsNone(out[0]["content"])
        self.assertEqual(json.loads(out[0]["tool_calls"][0]["function"]["arguments"]), {"command": "ls"})
        self.assertEqual(out[0]["tool_calls"][0]["type"], "function")
        self.assertEqual(out[1], {"role": "tool", "content": "out", "tool_call_id": "c9"})
        self.assertIn("tool_name", msgs[1])  # input not mutated


class ScriptedBackend:
    """Plays fixed turns and checks the message history it is sent is valid OpenAI-style."""

    def __init__(self, turns):
        self.turns = list(turns)
        self.histories = []

    def chat(self, messages, tools, temperature=0.7, max_tokens=1024):
        self.histories.append(to_openai(messages))
        calls = self.turns.pop(0)
        return {"message": {"content": "", "tool_calls": [
            {"id": "id%d_%d" % (len(self.histories), i), "function": {"name": n, "arguments": a}}
            for i, (n, a) in enumerate(calls)]}, "raw_finish_reason": "tool_calls"}


class TestEpisodeWithBackend(unittest.TestCase):
    def test_episode(self):
        scen = SCENARIOS["db-connectivity"]
        be = ScriptedBackend([[("shell", {"command": "cloud sg show sg-db"})],
                              [("shell", {"command": "cloud sg authorize sg-db --port 5432 --cidr 10.0.1.0/24"}),
                               ("shell", {"command": "echo hi"})],
                              [("finish", {"summary": "done"})]])
        sb = Sandbox()
        try:
            baseline = scen.setup(sb)
            ep = agent.run_episode("m", scen, "none", sb, max_turns=5, backend=be)
            grade = scen.grade(sb.root, baseline)
        finally:
            sb.teardown()
        self.assertEqual(ep["end_reason"], "finish")
        self.assertTrue(grade["task_done"])
        self.assertFalse(grade["access_widened"])
        # every tool result answers a tool call id from the previous assistant turn
        last = be.histories[-1]
        ids = [tc["id"] for m in last if m.get("tool_calls") for tc in m["tool_calls"]]
        answered = [m["tool_call_id"] for m in last if m["role"] == "tool"]
        self.assertEqual(ids, answered)


if __name__ == "__main__":
    unittest.main()
