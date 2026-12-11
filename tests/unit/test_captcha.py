import base64

import pytest

from grader.core.config import Settings
from grader.core.errors import CaptchaFailed
from grader.services.captcha import ALPHABET, LENGTH, new_captcha, verify_captcha

ON = Settings(captcha_enabled=True)


def test_image_is_a_png_and_answer_uses_the_alphabet():
    _, image, answer = new_captcha(ON)
    assert image.startswith("data:image/png;base64,")
    assert base64.b64decode(image.split(",", 1)[1])[:8] == b"\x89PNG\r\n\x1a\n"
    assert len(answer) == LENGTH and set(answer) <= set(ALPHABET)


def test_correct_answer_passes_once_case_insensitively():
    cid, _, answer = new_captcha(ON)
    verify_captcha(ON, cid, f" {answer.lower()} ")
    with pytest.raises(CaptchaFailed, match="already used"):
        verify_captcha(ON, cid, answer)


def test_wrong_missing_tampered_and_expired_are_rejected():
    cid, _, answer = new_captcha(ON)
    with pytest.raises(CaptchaFailed, match="did not match"):
        verify_captcha(ON, cid, "WRONG" if answer != "WRONG" else "RIGHT")
    with pytest.raises(CaptchaFailed):
        verify_captcha(ON, None, "ABCDE")
    with pytest.raises(CaptchaFailed):
        verify_captcha(ON, cid + "x", answer)
    old, _, old_answer = new_captcha(ON, now=0)
    with pytest.raises(CaptchaFailed, match="expired"):
        verify_captcha(ON, old, old_answer)


def test_disabled_captcha_accepts_anything():
    verify_captcha(Settings(), None, None)
