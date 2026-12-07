"""Bounded, text-only inference. Provider errors never include request/response bodies."""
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


@dataclass(frozen=True)
class Request:
    model: str
    system: str
    prompt: str
    max_tokens: int = 512

    def validate(self):
        if not all(isinstance(s, str) and s.strip() for s in (self.model, self.system, self.prompt)):
            raise ValueError("Explicit model, instructions and prompt required")
        if (len(self.model) > 200 or len((self.system + self.prompt).encode()) > 32768
                or type(self.max_tokens) is not int or not 1 <= self.max_tokens <= 2048):
            raise ValueError("Request exceeds inference limits")


@dataclass(frozen=True)
class Reply:
    model: str
    text: str
    input_tokens: int
    output_tokens: int


class Provider(Protocol):
    def complete(self, request: Request, timeout: float) -> Reply: ...


class Gateway:
    def __init__(self, provider: Provider, *, timeout=30, retries=0):
        if not 0 < timeout <= 120 or type(retries) is not int or not 0 <= retries <= 2:
            raise ValueError("Invalid timeout or retry limit")
        self.provider = provider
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
    def __init__(self):
        self._key = os.environ.get("OPENAI_API_KEY", "").strip()
        if not self._key:
            raise GatewayError("OPENAI_API_KEY is required")

    def complete(self, request: Request, timeout: float) -> Reply:
        body = json.dumps({
            "model": request.model, "max_completion_tokens": request.max_tokens,
            "store": False, "messages": [
                {"role": "system", "content": request.system},
                {"role": "user", "content": request.prompt},
            ],
        })
        connection = HTTPSConnection("api.openai.com", timeout=timeout)
        try:
            connection.request("POST", "/v1/chat/completions", body, {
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
            choice = result["choices"][0]
            usage = result["usage"]
            reply = Reply(result["model"], choice["message"]["content"],
                          usage["prompt_tokens"], usage["completion_tokens"])
            if (choice["finish_reason"] != "stop" or not isinstance(reply.text, str)
                    or not reply.text.strip() or not isinstance(reply.model, str)
                    or not reply.model.strip() or any(type(n) is not int or n < 0 for n in
                    (reply.input_tokens, reply.output_tokens))):
                raise GatewayError("Incomplete provider reply or usage")
            return reply
        except (OSError, HTTPException, ValueError, KeyError, IndexError, TypeError) as exc:
            raise GatewayError(f"Provider request failed ({type(exc).__name__})") from None
        finally:
            connection.close()
