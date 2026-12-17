"""Claude calls with JSON parsing, retries and an offline mock mode (SHIPDAILY_MOCK=1 uses tests/fixtures)."""
import base64
import json
import re
import time

import config as C

_client = None
USAGE = {"in": 0, "out": 0}


def _get():
    global _client
    if _client is None:
        if not C.ANTHROPIC_API_KEY:
            raise SystemExit("ANTHROPIC_API_KEY missing in .env (run ./setup.sh to copy it from forex-bot).")
        import anthropic
        _client = anthropic.Anthropic(api_key=C.ANTHROPIC_API_KEY)
    return _client


def extract_json(text):
    """Pull the first JSON object/array out of a reply, even if wrapped in ``` or prose."""
    text = re.sub(r"```(?:json)?", "", text)
    starts = [i for i in (text.find("{"), text.find("[")) if i >= 0]
    if not starts:
        raise ValueError("no JSON in reply")
    start = min(starts)
    opener = text[start]
    closer = "}" if opener == "{" else "]"
    depth, in_str, esc = 0, False, False
    for i in range(start, len(text)):
        ch = text[i]
        if in_str:
            esc = (ch == "\\" and not esc)
            if ch == '"' and not esc:
                in_str = False
            elif ch != "\\":
                esc = False
            continue
        if ch == '"':
            in_str = True
        elif ch == opener:
            depth += 1
        elif ch == closer:
            depth -= 1
            if depth == 0:
                return json.loads(text[start:i + 1])
    raise ValueError("unterminated JSON in reply")


def ask(prompt, *, kind, system="", model=None, max_tokens=8000, images=(), want_json=True):
    """kind names the call (used for mock fixtures and logs)."""
    if C.MOCK:
        raw = (C.ROOT / "tests" / "fixtures" / f"{kind}.txt").read_text()
        return extract_json(raw) if want_json else raw
    content = []
    for img in images:
        content.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                     "data": base64.b64encode(open(img, "rb").read()).decode()}})
    content.append({"type": "text", "text": prompt})
    last = None
    for attempt in range(3):
        try:
            text, stop = _complete(content, system, model or C.MODEL, max_tokens)
            # long pages can hit the length limit: ask Claude to carry on from where it stopped
            conts = 0
            while stop == "max_tokens" and conts < 3:
                conts += 1
                print(f"   (reply was long, continuing part {conts + 1})")
                more, stop = _complete(content, system, model or C.MODEL, max_tokens, partial=text)
                text += more
            if C.DEBUG_DIR:
                (C.DEBUG_DIR / f"last_{kind}.txt").write_text(text)
            return extract_json(text) if want_json else text
        except (ValueError, json.JSONDecodeError) as e:
            last = e
            content[-1] = {"type": "text", "text": prompt + "\n\nIMPORTANT: reply with valid JSON only."}
        except Exception as e:                      # rate limit / overload: back off and retry
            last = e
            print(f"   (Claude call failed: {str(e)[:120]}; retrying)")
            time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"Claude call '{kind}' failed: {last}")


def _complete(content, system, model, max_tokens, partial=None):
    """One streamed call (streaming avoids timeouts on long replies). Returns (text, stop_reason)."""
    messages = [{"role": "user", "content": content}]
    if partial:
        messages += [{"role": "assistant", "content": partial.rstrip()},
                     {"role": "user", "content": "Continue exactly where you stopped. No repetition, no preamble."}]
    kw = dict(model=model, max_tokens=max_tokens, messages=messages)
    if system:
        kw["system"] = system
    with _get().messages.stream(**kw) as st:
        msg = st.get_final_message()
    USAGE["in"] += msg.usage.input_tokens
    USAGE["out"] += msg.usage.output_tokens
    return "".join(b.text for b in msg.content if getattr(b, "type", "") == "text"), msg.stop_reason


def cost_estimate():
    """Rough USD cost of this run (Sonnet-class prices; Haiku calls make it lower)."""
    return USAGE["in"] / 1e6 * 3 + USAGE["out"] / 1e6 * 15
