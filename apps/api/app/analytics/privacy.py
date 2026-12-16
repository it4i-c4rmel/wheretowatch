"""What we keep about a visitor, and what we refuse to keep.

- No IP addresses and no cookies. A visitor is `sha256(daily salt + IP + User-Agent)`,
  cut to 16 hex characters. The salt is random, lives only in Redis and expires after
  the day, so the same person gets an unrelated hash tomorrow: unique visitors can be
  counted per day, nobody can be followed across days.
- Browsers that send Global Privacy Control or Do Not Track, and known bots, are not
  recorded at all.
- Search text is stored only in its normalized form, and not at all when it looks like
  personal data (an email address, a phone or ID number) or is unusually long.
"""

import hashlib
import logging
import re
import secrets
from collections.abc import Mapping
from datetime import date

from redis.exceptions import RedisError

from app.core.cache import KEY_PREFIX, Cache
from app.core.i18n import query_key

logger = logging.getLogger(__name__)

SALT_TTL_SECONDS = 2 * 24 * 3600  # a little over a day, so the key outlives its date
MAX_STORED_QUERY = 100

_BOTS = re.compile(
    r"bot|crawl|spider|slurp|headless|lighthouse|preview|facebookexternalhit|"
    r"curl|wget|python|httpx|go-http|java/|okhttp",
    re.IGNORECASE,
)
_TABLET = re.compile(r"ipad|tablet|kindle|silk", re.IGNORECASE)
_MOBILE = re.compile(r"mobi|iphone|ipod", re.IGNORECASE)
# Six or more digits, possibly split by spaces, dashes, dots or brackets: phone or ID numbers.
_LONG_NUMBER = re.compile(r"\d(?:[\s\-.()]*\d){5,}")


def opted_out(headers: Mapping[str, str]) -> bool:
    """Global Privacy Control (`Sec-GPC: 1`) or Do Not Track (`DNT: 1`)."""
    return headers.get("sec-gpc") == "1" or headers.get("dnt") == "1"


def is_bot(user_agent: str) -> bool:
    return not user_agent or bool(_BOTS.search(user_agent))


def device_type(user_agent: str) -> str:
    if _TABLET.search(user_agent):
        return "tablet"
    if _MOBILE.search(user_agent):
        return "mobile"
    if "android" in user_agent.lower():  # Android without "Mobile" is a tablet
        return "tablet"
    return "desktop"


def storable_query(raw: str) -> str | None:
    """The normalized query, or None when it may be personal data or isn't a title search."""
    if "@" in raw or _LONG_NUMBER.search(raw):
        return None
    key = query_key(raw)
    if not key or len(key) > MAX_STORED_QUERY:
        return None
    return key


async def daily_salt(cache: Cache, today: date) -> str | None:
    """Today's random salt, shared by every API process through Redis; None without Redis."""
    redis = cache.redis
    if redis is None:
        return None
    key = f"{KEY_PREFIX}analytics:salt:{today.isoformat()}"
    try:
        await redis.set(key, secrets.token_hex(16), nx=True, ex=SALT_TTL_SECONDS)
        salt = await redis.get(key)
    except RedisError as exc:
        logger.warning("analytics salt unavailable: %s", exc)
        return None
    if salt is None:
        return None
    return salt.decode() if isinstance(salt, bytes) else str(salt)


def visitor_hash(salt: str | None, ip: str | None, user_agent: str) -> str | None:
    if salt is None or not ip:
        return None
    digest = hashlib.sha256(f"{salt}|{ip}|{user_agent}".encode())
    return digest.hexdigest()[:16]
