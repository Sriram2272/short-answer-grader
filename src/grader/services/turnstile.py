"""Cloudflare Turnstile: server-side check that a login or registration came from a human.

Active only when ``TURNSTILE_SECRET_KEY`` is set; local development and tests run without it.
The browser sends the widget's token in the ``X-Turnstile-Token`` header.
"""

from __future__ import annotations

import logging

import httpx

from ..core.config import Settings
from ..core.errors import CaptchaFailed

log = logging.getLogger(__name__)
VERIFY_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"


async def verify_turnstile(
    settings: Settings,
    token: str | None,
    remote_ip: str | None,
    client: httpx.AsyncClient | None = None,
) -> None:
    secret = settings.turnstile_secret_key
    if secret is None:
        return
    if not token:
        raise CaptchaFailed("please complete the security check")
    data = {"secret": secret.get_secret_value(), "response": token}
    if remote_ip:
        data["remoteip"] = remote_ip
    try:
        if client is None:
            async with httpx.AsyncClient(timeout=10) as c:
                r = await c.post(VERIFY_URL, data=data)
        else:
            r = await client.post(VERIFY_URL, data=data)
        body = r.json()
    except (httpx.HTTPError, ValueError):
        log.exception("turnstile verification unavailable")
        raise CaptchaFailed("the security check could not be verified, please try again") from None
    if not body.get("success"):
        log.info("turnstile rejected", extra={"codes": body.get("error-codes")})
        raise CaptchaFailed("security check failed, please try again")
