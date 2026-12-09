"""Bounded inference. Provider errors never include request/response bodies."""
import base64
from dataclasses import dataclass
from http.client import HTTPSConnection, HTTPException
import json
import os
import time
from typing import Protocol


class GatewayError(RuntimeError):
    pass


class RateLimited(GatewayError):
    pass


class IncompleteReply(GatewayError):
    """An unusable response can still have a provider-reported charge."""
    def __init__(self, finish_reason, cost_usd):
        self.reason = finish_reason if isinstance(finish_reason, str) and finish_reason in (
            "length", "content_filter", "tool_calls", "error", "stop",
        ) else "unknown"
        self.cost_usd = cost_usd
        super().__init__(f"Incomplete provider reply ({self.reason})")


@dataclass(frozen=True)
class Request:
    model: str
    system: str
    prompt: str
    max_tokens: int = 512
    images: tuple[bytes, ...] = ()

    def validate(self):
        if not all(isinstance(s, str) and s.strip() for s in (self.model, self.system, self.prompt)):
            raise ValueError("Explicit model, instructions and prompt required")
        if (len(self.model) > 200 or len((self.system + self.prompt).encode()) > 32768
                or type(self.max_tokens) is not int or not 1 <= self.max_tokens <= 2048):
            raise ValueError("Request exceeds inference limits")
        if len(self.images) > 8 or any(
            not isinstance(img, bytes) or not img.startswith(b"\xff\xd8") or len(img) > 100000
            for img in self.images
        ):
            raise ValueError("Up to eight bounded JPEG frames are supported")


@dataclass(frozen=True)
class Reply:
    model: str
    text: str
    input_tokens: int
    output_tokens: int
    cost_usd: float | None = None


class Provider(Protocol):
    def complete(self, request: Request, timeout: float) -> Reply: ...


class Gateway:
    def __init__(self, provider: Provider, *, timeout=30, retries=0, provider_name="openai"):
        if not 0 < timeout <= 120 or type(retries) is not int or not 0 <= retries <= 2:
            raise ValueError("Invalid timeout or retry limit")
        self.provider = provider
        self.provider_name = provider_name
        self.timeout = timeout
        self.retries = retries

    def complete(self, request: Request) -> Reply:
        request.validate()
        for attempt in range(self.retries + 1):
            try:
                return self.provider.complete(request, self.timeout)
            except RateLimited:
                if attempt == self.retries:
                    raise
                time.sleep(0.25 * 2 ** attempt)


class OpenAIChat:
    """Fixed HTTPS origin, no redirect following or credential forwarding."""
    host = "api.openai.com"
    endpoint = "/v1/chat/completions"
    key_name = "OPENAI_API_KEY"
    token_parameter = "max_completion_tokens"
    options = {"store": False}

    def __init__(self):
        self._key = os.environ.get(self.key_name, "").strip()
        if not self._key:
            raise GatewayError(f"{self.key_name} is required")

    def complete(self, request: Request, timeout: float) -> Reply:
        content = request.prompt
        if request.images:
            content = [{"type": "text", "text": request.prompt}]
            for img in request.images:
                content.append({"type": "image_url", "image_url": {
                    "url": "data:image/jpeg;base64," + base64.b64encode(img).decode("ascii"),
                    "detail": "low",
                }})
        body = json.dumps({
            "model": request.model, self.token_parameter: request.max_tokens,
            **self.options, "messages": [
                {"role": "system", "content": request.system},
                {"role": "user", "content": content},
            ],
        })
        connection = HTTPSConnection(self.host, timeout=timeout)
        try:
            connection.request("POST", self.endpoint, body, {
                "Content-Type": "application/json", "Authorization": "Bearer " + self._key,
            })
            response = connection.getresponse()
            if response.status == 429:
                raise RateLimited("Provider rate limit")
            if response.status != 200:
                raise GatewayError(f"Provider HTTP {response.status}")
            data = response.read(131073)
            if len(data) > 131072:
                raise GatewayError("Oversize provider response")
            result = json.loads(data)
            if not isinstance(result, dict):
                raise ValueError("Expected provider object")
            usage = result.get("usage")
            usage = usage if isinstance(usage, dict) else {}
            choices = result.get("choices")
            if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
                raise IncompleteReply(None, usage.get("cost"))
            choice = choices[0]
            reason = choice.get("finish_reason")
            if reason != "stop":
                raise IncompleteReply(reason, usage.get("cost"))
            message = choice.get("message")
            content = message.get("content") if isinstance(message, dict) else None
            reply = Reply(result.get("model"), content,
                          usage.get("prompt_tokens"), usage.get("completion_tokens"), usage.get("cost"))
            if (not isinstance(reply.text, str)
                    or not reply.text.strip() or not isinstance(reply.model, str)
                    or not reply.model.strip() or any(type(n) is not int or n < 0 for n in
                    (reply.input_tokens, reply.output_tokens))):
                raise IncompleteReply(reason, reply.cost_usd)
            return reply
        except (OSError, HTTPException, ValueError, KeyError, IndexError, TypeError) as exc:
            raise GatewayError(f"Provider request failed ({type(exc).__name__})") from None
        finally:
            connection.close()


class OpenRouterChat(OpenAIChat):
    host = "openrouter.ai"
    endpoint = "/api/v1/chat/completions"
    key_name = "OPENROUTER_API_KEY"
    token_parameter = "max_tokens"
    options = {"provider": {"allow_fallbacks": False, "require_parameters": True}}


def configured_gateway(name, *, response_format=None):
    providers = {"openai": OpenAIChat, "openrouter": OpenRouterChat}
    if name not in providers:
        raise ValueError("Unknown inference provider")
    provider = providers[name]()
    if response_format is not None:
        provider.options = {**provider.options, "response_format": response_format}
    return Gateway(provider, provider_name=name)
