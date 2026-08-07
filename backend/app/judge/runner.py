from app.judge.client import RateLimitedGroqClient
from app.judge.prompts import DIMENSION_CONFIG, build_user_prompt


async def score_dimension(
    client: RateLimitedGroqClient,
    dimension: str,
    prompt: str,
    context: list[str] | None,
    response: str,
) -> dict:
    """Runs one isolated judge call for a single dimension. Returns the parsed
    tool-call arguments: {reasoning, <evidence_field>, score, confidence}."""
    if dimension not in DIMENSION_CONFIG:
        raise ValueError(f"No judge configured for dimension '{dimension}'")

    cfg = DIMENSION_CONFIG[dimension]
    user_prompt = build_user_prompt(prompt, context, response)

    return await client.call_judge(
        system_prompt=cfg["system_prompt"],
        user_prompt=user_prompt,
        tool_schema=cfg["tool"],
        tool_name=cfg["tool_name"],
    )