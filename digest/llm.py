"""Thin wrapper so the rest of the code doesn't care whether it talks to Gemini or Claude."""
import json
import os
import re
import time


class LLM:
    def __init__(self, cfg: dict):
        self.provider = (os.environ.get("LLM_PROVIDER") or cfg.get("provider", "gemini")).lower()
        if self.provider == "gemini":
            from google import genai
            from google.genai import types

            self._types = types
            self.client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
            self.model = os.environ.get("LLM_MODEL") or cfg.get("gemini_model", "gemini-3.5-flash-lite")
        elif self.provider == "anthropic":
            import anthropic

            self.client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY
            self.model = os.environ.get("LLM_MODEL") or cfg.get("anthropic_model", "claude-haiku-5-5")
        else:
            raise ValueError(f"Unknown LLM provider: {self.provider}")
        print(f"LLM: {self.provider} / {self.model}")

    def complete(self, system: str, prompt: str, max_tokens: int = 1500) -> str:
        attempts = 7
        for attempt in range(attempts):
            try:
                if self.provider == "gemini":
                    r = self.client.models.generate_content(
                        model=self.model,
                        contents=prompt,
                        config=self._types.GenerateContentConfig(
                            system_instruction=system,
                            max_output_tokens=max_tokens,
                            temperature=0.2,
                            response_mime_type="application/json",
                        ),
                    )
                    return r.text or ""
                r = self.client.messages.create(
                    model=self.model,
                    max_tokens=max_tokens,
                    system=system,
                    messages=[{"role": "user", "content": prompt}],
                )
                return "".join(b.text for b in r.content if getattr(b, "type", "") == "text")
            except Exception as e:  # rate limits, transient 5xx
                if attempt == attempts - 1:
                    raise
                # use the wait time the API asks for (free-tier rate limits), else back off
                hint = re.search(r"retry in ([\d.]+)s", str(e))
                wait = float(hint.group(1)) + 2 if hint else min(60, 5 * (2 ** attempt))
                print(f"  LLM busy ({e.__class__.__name__}: {str(e)[:80]}…); retrying in {wait:.0f}s")
                time.sleep(wait)
        return ""

    def json(self, system: str, prompt: str, max_tokens: int = 1500):
        text = self.complete(system, prompt + "\n\nRespond with valid JSON only.", max_tokens)
        return parse_json(text)


def parse_json(text: str):
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, re.S)
        if m:
            return json.loads(m.group(0))
        raise
