"""
Thin wrapper around Groq's OpenAI-compatible endpoint, with client-side pacing
to stay under the free tier's limits (~30 RPM, ~1K RPD) rather than relying on
reactive retry-after handling alone.
"""
import asyncio
import json
import time

from openai import AsyncOpenAI, RateLimitError

from app.config import settings


def _coerce_numeric(value, field_name: str) -> float:
    """The judge model occasionally emits score/confidence as JSON strings
    (e.g. "0.0") instead of numbers, even with a schema requesting "number" --
    Groq's tool-call validation itself rejects a strict "number"-only schema
    in that case, so the schema now accepts both types and we normalize here."""
    try:
        return float(value)
    except (TypeError, ValueError) as e:
        raise ValueError(f"Judge returned a non-numeric value for '{field_name}': {value!r}") from e


def _coerce_list_fields(parsed: dict) -> dict:
    """Same underlying quirk as _coerce_numeric, different field: the judge
    sometimes stringifies list fields too (e.g. "invented_claims": "[]"
    instead of []). Any string value that looks like a JSON array gets parsed
    back into a real list; anything else is left untouched."""
    for key, value in parsed.items():
        if isinstance(value, str) and value.strip().startswith("[") and value.strip().endswith("]"):
            try:
                decoded = json.loads(value)
                if isinstance(decoded, list):
                    parsed[key] = decoded
            except json.JSONDecodeError:
                pass  # not actually a stringified list -- leave it as-is
    return parsed


class RateLimitedGroqClient:
    def __init__(self, min_interval_seconds: float = 2.2, daily_cap: int = 950):
        # min_interval_seconds=2.2 -> ~27 requests/min, a safety margin under
        # Groq's ~30 RPM free-tier cap. daily_cap=950 leaves margin under 1K RPD.
        self._client = AsyncOpenAI(api_key=settings.groq_api_key, base_url=settings.groq_base_url)
        self._min_interval = min_interval_seconds
        self._daily_cap = daily_cap
        self._last_call_at: float | None = None
        self._calls_made = 0
        self._lock = asyncio.Lock()

    @property
    def calls_made(self) -> int:
        return self._calls_made

    async def _pace(self) -> None:
        async with self._lock:
            if self._calls_made >= self._daily_cap:
                raise RuntimeError(
                    f"Hit the configured daily call cap ({self._daily_cap}) — stopping here to stay "
                    "under Groq's free-tier ~1K RPD limit. Re-run later, or pass a higher daily_cap "
                    "if you're on a paid tier."
                )
            if self._last_call_at is not None:
                elapsed = time.monotonic() - self._last_call_at
                wait = self._min_interval - elapsed
                if wait > 0:
                    await asyncio.sleep(wait)
            self._last_call_at = time.monotonic()
            self._calls_made += 1

    async def call_judge(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        tool_schema: dict,
        tool_name: str,
        max_retries: int = 3,
    ) -> dict:
        await self._pace()

        last_error: Exception | None = None
        for attempt in range(max_retries):
            try:
                response = await self._client.chat.completions.create(
                    model=settings.groq_model,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    tools=[tool_schema],
                    tool_choice={"type": "function", "function": {"name": tool_name}},
                    temperature=0.0,
                )
                tool_call = response.choices[0].message.tool_calls[0]
                parsed = json.loads(tool_call.function.arguments)

                # Normalize regardless of whether the model sent number/array or string.
                parsed = _coerce_list_fields(parsed)
                parsed["score"] = _coerce_numeric(parsed.get("score"), "score")
                parsed["confidence"] = _coerce_numeric(parsed.get("confidence"), "confidence")

                return parsed
            except RateLimitError as e:
                last_error = e
                backoff = 10 * (attempt + 1)  # Groq 429s often mean "wait longer" than generic errors
                await asyncio.sleep(backoff)
            except Exception as e:
                last_error = e
                backoff = 2**attempt * 3  # 3s, 6s, 12s
                await asyncio.sleep(backoff)

        raise RuntimeError(f"Judge call failed after {max_retries} retries: {last_error}")