"""Mini App backend must trust only Telegram-signed users (or the explicit dev flag)."""

import hashlib
import hmac
import json
import time
from urllib.parse import urlencode

from miniapp.backend import verify_init_data

TOKEN = "123456:TEST-TOKEN"


def _signed(user_id: int, token: str = TOKEN) -> str:
    fields = {"auth_date": str(int(time.time())), "user": json.dumps({"id": user_id})}
    check = "\n".join(f"{k}={v}" for k, v in sorted(fields.items()))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    fields["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return urlencode(fields)


def test_valid_signature_returns_user() -> None:
    user = verify_init_data(_signed(7), TOKEN)
    assert user is not None and user["id"] == 7


def test_wrong_token_is_rejected() -> None:
    assert verify_init_data(_signed(7, token="1:OTHER"), TOKEN) is None


def test_missing_token_never_trusts_init_data() -> None:
    assert verify_init_data(_signed(7), "") is None
