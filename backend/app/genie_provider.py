"""Groq native streaming tool calls, assembled before any action is taken."""

from dataclasses import dataclass, field
from math import isfinite

from anyio import fail_after, sleep
from groq import APIError, APIStatusError, APITimeoutError, AsyncGroq, RateLimitError
from groq.types.completion_usage import CompletionUsage

from app import config


class ChatError(Exception):
    def __init__(self, code: str, message: str, *, telemetry: dict | None = None):
        self.code = code
        self.telemetry = telemetry
        super().__init__(message)


@dataclass
class ToolCall:
    id: str = ""
    name: str = ""
    arguments: str = ""

    def message(self) -> dict:
        return {"id": self.id, "type": "function",
                "function": {"name": self.name, "arguments": self.arguments}}


@dataclass
class ModelRound:
    text: list[str] = field(default_factory=list)
    calls: list[ToolCall] = field(default_factory=list)
    usage: CompletionUsage | None = None
    retries: int = 0

    def telemetry(self) -> dict:
        usage = self.usage
        details = usage.prompt_tokens_details if usage else None
        return {
            "model": config.GROQ_MODEL, "retries": self.retries,
            "input_tokens": usage.prompt_tokens if usage else None,
            "output_tokens": usage.completion_tokens if usage else None,
            "cached_input_tokens": details.cached_tokens if details else None,
        }


async def complete(client: AsyncGroq, messages: list[dict], tools: list[dict]) -> ModelRound:
    # Only retry a provider rejection. Retrying a chat turn could repeat a cart mutation.
    for attempt in range(config.GROQ_RATE_LIMIT_RETRIES + 1):
        reply = ModelRound(retries=attempt)
        try:
            return await _complete(client, messages, tools, reply)
        except RateLimitError as exc:
            try:
                delay = float(exc.response.headers.get("retry-after", 2 ** (attempt + 1)))
            except ValueError:
                delay = 2 ** (attempt + 1)
            if attempt == config.GROQ_RATE_LIMIT_RETRIES or not isfinite(delay) or delay > 60:
                raise ChatError("provider_rate_limited", "Groq is rate limited. Try again later.",
                                telemetry=reply.telemetry() | {"provider_status": 429}) from None
            await sleep(max(1.0, delay))


async def _complete(client: AsyncGroq, messages: list[dict], tools: list[dict], reply: ModelRound) -> ModelRound:
    calls, finish = {}, None
    try:
        with fail_after(18):
            stream = await client.chat.completions.create(
                model=config.GROQ_MODEL, messages=messages, tools=tools, tool_choice="auto",
                parallel_tool_calls=False, temperature=0, max_completion_tokens=800, stream=True,
            )
            async with stream:
                async for chunk in stream:
                    usage = chunk.usage or (chunk.x_groq.usage if chunk.x_groq else None)
                    if usage is not None:
                        reply.usage = usage
                    if not chunk.choices:
                        continue
                    choice = chunk.choices[0]
                    finish = choice.finish_reason or finish
                    if choice.delta.content:
                        reply.text.append(choice.delta.content)
                    for piece in choice.delta.tool_calls or []:
                        call = calls.setdefault(piece.index, ToolCall())
                        call.id += piece.id or ""
                        if piece.function:
                            call.name += piece.function.name or ""
                            call.arguments += piece.function.arguments or ""
    except RateLimitError:
        raise
    except (TimeoutError, APITimeoutError):
        raise ChatError("provider_timeout", "Genie took too long to respond. Try again.",
                        telemetry=reply.telemetry()) from None
    except APIStatusError as exc:
        raise ChatError("provider_error", "Genie could not reach the model. Try again.",
                        telemetry=reply.telemetry() | {"provider_status": exc.status_code}) from None
    except (APIError, ValueError):
        raise ChatError("provider_error", "Genie could not reach the model. Try again.",
                        telemetry=reply.telemetry()) from None

    reply.calls = [calls[index] for index in sorted(calls)]
    ids = {call.id for call in reply.calls}
    if (any(not call.id or not call.name for call in reply.calls) or len(ids) != len(reply.calls)
            or finish != ("tool_calls" if reply.calls else "stop")):
        raise ChatError("provider_error", "Genie received an incomplete model response. Try again.",
                        telemetry=reply.telemetry())
    return reply
