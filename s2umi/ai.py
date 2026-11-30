"""Thin async wrapper around Groq chat completions."""
import logging
import re

import groq

log = logging.getLogger(__name__)

# small models sometimes loop ("đi đi đi đi ..." x500): keep one copy and cut the answer there
_LOOP_RE = re.compile(r"(\S+(?:\s+\S+){0,3}?)(?:\s+\1){6,}.*", re.DOTALL)


def cut_loop(text: str) -> str:
    return _LOOP_RE.sub(r"\1…", text).strip()


class AIError(Exception):
    """kind: 'rate_limit' | 'auth' | 'api'"""

    def __init__(self, kind: str, detail: str = ""):
        super().__init__(f"{kind}: {detail}")
        self.kind = kind


class AIClient:
    def __init__(self, api_key: str, model: str, max_tokens: int, fallback_model: str = ""):
        # ponytail: SDK's built-in retries (2, with backoff) handle transient 429/5xx
        self._client = groq.AsyncGroq(api_key=api_key, timeout=60, max_retries=2)
        self.model = model
        self.last_model = model  # which model answered the last ask(); bot marks fallback answers
        # Groq quotas are per model: when the main model's daily tokens run out, a smaller one still answers
        self.fallback_model = fallback_model if fallback_model != model else ""
        self.max_tokens = max_tokens

    async def ask(self, system: str, user: str, turns: list[tuple[str, str]] = ()) -> str:
        """turns: earlier (question, answer) pairs of this reply chain, oldest first."""
        messages = [{"role": "system", "content": system}]
        for question, answer in turns:
            messages += [{"role": "user", "content": question}, {"role": "assistant", "content": answer}]
        messages.append({"role": "user", "content": user})
        try:
            text = await self._ask(self.model, messages)
            self.last_model = self.model
            return text
        except AIError as e:
            if e.kind != "rate_limit" or not self.fallback_model:
                raise
            log.warning("%s rate limited, falling back to %s", self.model, self.fallback_model)
            text = await self._ask(self.fallback_model, messages)
            self.last_model = self.fallback_model
            return text

    async def _ask(self, model: str, messages: list[dict]) -> str:
        # gpt-oss reasons before answering and the reasoning counts against max_tokens: on "medium"
        # it can use up the whole budget and return empty content. Other models reject this param.
        extra = {"reasoning_effort": "low"} if "gpt-oss" in model else {}
        try:
            resp = await self._client.chat.completions.create(
                model=model,
                messages=messages,
                max_tokens=self.max_tokens,
                temperature=0.6,
                **extra,
            )
        except groq.RateLimitError as e:
            raise AIError("rate_limit", str(e)) from e
        except (groq.AuthenticationError, groq.PermissionDeniedError) as e:
            raise AIError("auth", str(e)) from e
        except groq.APIError as e:  # includes timeouts / connection errors / bad model
            raise AIError("api", str(e)) from e
        text = cut_loop((resp.choices[0].message.content or "").strip())
        if not text:
            raise AIError("api", "empty response")
        return text
