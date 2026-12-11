import httpx
import pytest

from grader.core.config import Settings
from grader.core.errors import CaptchaFailed
from grader.services.turnstile import verify_turnstile


def _client(body: dict, seen: list | None = None) -> httpx.AsyncClient:
    def handler(req: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(req.content.decode())
        return httpx.Response(200, json=body)

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


async def test_disabled_without_secret_key():
    await verify_turnstile(Settings(), None, None)  # no error, no request


async def test_missing_token_is_rejected():
    with pytest.raises(CaptchaFailed):
        await verify_turnstile(Settings(turnstile_secret_key="s"), None, "1.2.3.4")


async def test_valid_token_passes_and_sends_secret_and_ip():
    seen: list[str] = []
    async with _client({"success": True}, seen) as c:
        await verify_turnstile(Settings(turnstile_secret_key="sek"), "tok", "1.2.3.4", c)
    assert "secret=sek" in seen[0] and "response=tok" in seen[0] and "remoteip=1.2.3.4" in seen[0]


async def test_rejected_token_raises():
    async with _client({"success": False, "error-codes": ["invalid-input-response"]}) as c:
        with pytest.raises(CaptchaFailed):
            await verify_turnstile(Settings(turnstile_secret_key="s"), "bad", None, c)


async def test_network_error_raises_captcha_failed():
    def boom(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down")

    async with httpx.AsyncClient(transport=httpx.MockTransport(boom)) as c:
        with pytest.raises(CaptchaFailed):
            await verify_turnstile(Settings(turnstile_secret_key="s"), "tok", None, c)
