import threading
from collections import defaultdict

import anthropic

_client = None
_client_lock = threading.Lock()

# Running token totals per model, so build scripts can report what they cost.
USAGE = defaultdict(lambda: {"input": 0, "output": 0, "cache_read": 0})
PRICES = {"claude-haiku-5-5": (0.10, 0.50), "claude-sonnet-5-5": (2.00, 10.00), "claude-opus-5-5": (4.00, 20.00)}


def _count(model: str, usage) -> None:
    with _client_lock:
        u = USAGE[model]
        u["input"] += (usage.input_tokens or 0) + (getattr(usage, "cache_creation_input_tokens", 0) or 0)
        u["output"] += usage.output_tokens or 0
        u["cache_read"] += getattr(usage, "cache_read_input_tokens", 0) or 0


def cost() -> float:
    total = 0.0
    for model, u in USAGE.items():
        inp, out = PRICES.get(model, (0, 0))
        total += (u["input"] * inp + u["cache_read"] * inp * 0.1 + u["output"] * out) / 1e6
    return total

# On these models a policy refusal is retried on another model inside the same call.
SERVER_FALLBACK = ("claude-sonnet-5-5", "claude-opus-5-5")


class Refused(Exception):
    pass


def client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        with _client_lock:
            if _client is None:
                _client = anthropic.Anthropic(max_retries=5)
    return _client


def _messages(contents) -> list[dict]:
    if isinstance(contents, str):
        return [{"role": "user", "content": contents}]
    return contents


def _check(message) -> None:
    if message.stop_reason == "refusal":
        category = getattr(message.stop_details, "category", None) if message.stop_details else None
        raise Refused(f"Claude declined this request ({category or 'no category'})")
    if message.stop_reason == "max_tokens":
        raise ValueError("Claude's answer was cut off at max_tokens")


def generate_json(model: str, prompt: str, schema, effort: str = "low", max_tokens: int = 16000):
    kwargs = dict(model=model, max_tokens=max_tokens, messages=_messages(prompt),
                  output_format=schema, output_config={"effort": effort})
    if model in SERVER_FALLBACK:
        res = client().beta.messages.parse(betas=["server-side-fallback-2026-07-01"], fallbacks="default", **kwargs)
    else:
        res = client().messages.parse(**kwargs)
    _count(model, res.usage)
    _check(res)
    return res.parsed_output


def stream_text(model: str, contents, system: str | None = None, effort: str = "low", max_tokens: int = 16000):
    kwargs = dict(model=model, max_tokens=max_tokens, messages=_messages(contents), output_config={"effort": effort})
    if system:
        # The narrative sits in the system prompt, so follow-up turns reuse it from the cache.
        kwargs["system"] = [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}]
    with client().messages.stream(**kwargs) as stream:
        yield from stream.text_stream
        final = stream.get_final_message()
        _count(model, final.usage)
        _check(final)
