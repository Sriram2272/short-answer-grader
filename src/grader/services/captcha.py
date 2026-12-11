"""A self-hosted image captcha for login and registration (no third-party account needed).

``new_captcha`` draws five random characters with rotation, offsets and noise into a PNG and
returns it with a signed, five-minute ``captcha_id``. The id holds only a salted hash of the
answer, so the server keeps no state except the ids already used (single use, in memory: the API
runs one worker). Enabled with ``CAPTCHA_ENABLED=true``.
"""

from __future__ import annotations

import base64
import hashlib
import io
import secrets
import time
from threading import Lock

import jwt
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from ..core.config import Settings
from ..core.errors import CaptchaFailed

ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O, 1/I
LENGTH = 5
TTL_SECONDS = 300
WIDTH, HEIGHT = 200, 70

_used: dict[str, float] = {}
_used_lock = Lock()


def _hash(settings: Settings, nonce: str, answer: str) -> str:
    key = settings.jwt_secret.get_secret_value()
    return hashlib.sha256(f"{key}|{nonce}|{answer.strip().upper()}".encode()).hexdigest()


def _draw(text: str) -> bytes:
    rng = secrets.SystemRandom()
    img = Image.new("RGB", (WIDTH, HEIGHT), (241, 245, 249))
    draw = ImageDraw.Draw(img)
    for _ in range(6):  # background noise lines
        draw.line(
            [(rng.randint(0, WIDTH), rng.randint(0, HEIGHT)) for _ in range(2)],
            fill=(rng.randint(120, 200), rng.randint(120, 200), rng.randint(160, 220)),
            width=2,
        )
    x = 12
    for ch in text:
        font = ImageFont.load_default(size=rng.randint(34, 42))
        glyph = Image.new("RGBA", (56, 64), (0, 0, 0, 0))
        color = (rng.randint(20, 90), rng.randint(20, 70), rng.randint(90, 170), 255)
        ImageDraw.Draw(glyph).text(
            (10, 6), ch, font=font, fill=color, stroke_width=1, stroke_fill=color
        )
        glyph = glyph.rotate(rng.uniform(-28, 28), resample=Image.Resampling.BICUBIC)
        img.paste(glyph, (x, rng.randint(-2, 10)), glyph)
        x += rng.randint(30, 36)
    for _ in range(3):  # lines across the text
        draw.line(
            [(0, rng.randint(15, HEIGHT - 15)), (WIDTH, rng.randint(15, HEIGHT - 15))],
            fill=(rng.randint(60, 140), rng.randint(60, 140), rng.randint(120, 200)),
            width=2,
        )
    for _ in range(250):  # speckles
        draw.point((rng.randint(0, WIDTH - 1), rng.randint(0, HEIGHT - 1)), fill=(100, 116, 139))
    img = img.filter(ImageFilter.SMOOTH)
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def new_captcha(settings: Settings, now: float | None = None) -> tuple[str, str, str]:
    """Return (captcha_id, PNG as a data URL, answer). The answer is for tests only."""
    answer = "".join(secrets.choice(ALPHABET) for _ in range(LENGTH))
    nonce = secrets.token_urlsafe(12)
    now = time.time() if now is None else now
    claims = {
        "typ": "captcha",
        "n": nonce,
        "h": _hash(settings, nonce, answer),
        "exp": int(now) + TTL_SECONDS,
    }
    token = jwt.encode(claims, settings.jwt_secret.get_secret_value(), algorithm="HS256")
    image = "data:image/png;base64," + base64.b64encode(_draw(answer)).decode()
    return token, image, answer


def verify_captcha(settings: Settings, captcha_id: str | None, answer: str | None) -> None:
    if not settings.captcha_enabled:
        return
    if not captcha_id or not answer:
        raise CaptchaFailed("please type the characters shown in the image")
    try:
        claims = jwt.decode(
            captcha_id, settings.jwt_secret.get_secret_value(), algorithms=["HS256"]
        )
    except jwt.ExpiredSignatureError:
        raise CaptchaFailed("the image expired, please use the new one") from None
    except jwt.PyJWTError:
        raise CaptchaFailed("security check failed, please try again") from None
    nonce = str(claims.get("n", ""))
    if claims.get("typ") != "captcha" or not nonce:
        raise CaptchaFailed("security check failed, please try again")
    now = time.time()
    with _used_lock:
        for k in [k for k, exp in _used.items() if exp < now]:
            del _used[k]
        if nonce in _used:
            raise CaptchaFailed("this image was already used, please use the new one")
        _used[nonce] = float(claims.get("exp", now + TTL_SECONDS))
    if not secrets.compare_digest(_hash(settings, nonce, answer), str(claims.get("h", ""))):
        raise CaptchaFailed("the characters did not match, please try again")
