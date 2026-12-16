"""Turn validated analytics events into rows for the batched writer.

Nothing here waits on the database: rows go to the in-memory queue of
app.analytics.writer.EventWriter. See app.analytics.privacy for what is kept.
"""

from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

from fastapi import HTTPException

from app.analytics import privacy
from app.analytics.writer import EventWriter, Row
from app.core.cache import Cache
from app.core.countries import CountryRegistry
from app.core.i18n import LOCALES, search_language
from app.db.models import CountryChange, SearchEvent, ServiceClick, TitleView
from app.schemas.api import (
    CountryChangeEventIn,
    EventsRequest,
    SearchEventIn,
    ServiceClickEventIn,
    TitleViewEventIn,
)


def _country(registry: CountryRegistry, code: str, field: str) -> str:
    code = code.upper()
    if not registry.is_enabled(code):
        supported = ", ".join(registry.enabled_codes)
        raise HTTPException(422, f"Unsupported {field} '{code}'. Supported: {supported}")
    return code


def validate(body: EventsRequest, registry: CountryRegistry) -> str:
    """Check the batch's locale and countries (422 otherwise); returns the country code."""
    if body.lang not in LOCALES:
        raise HTTPException(422, f"Unsupported lang '{body.lang}'. Supported: {', '.join(LOCALES)}")
    for event in body.events:
        if isinstance(event, CountryChangeEventIn) and event.from_country:
            _country(registry, event.from_country, "from_country")
    return _country(registry, body.country, "country")


def to_rows(
    body: EventsRequest, country: str, *, visitor: str | None, device: str, now: datetime
) -> list[Row]:
    common: dict[str, Any] = {
        "occurred_at": now,
        "visitor_hash": visitor,
        "ui_locale": body.lang,
        "country_code": country,
        "device": device,
    }
    rows: list[Row] = []
    for event in body.events:
        match event:
            case SearchEventIn():
                rows.append(
                    (
                        SearchEvent,
                        common
                        | {
                            "query_norm": privacy.storable_query(event.query),
                            "query_language": search_language(event.query, body.lang),
                            "result_count": event.result_count,
                            "chosen_media_type": event.chosen.media_type if event.chosen else None,
                            "chosen_tmdb_id": event.chosen.id if event.chosen else None,
                        },
                    )
                )
            case TitleViewEventIn():
                rows.append(
                    (
                        TitleView,
                        common
                        | {
                            "media_type": event.title.media_type,
                            "tmdb_id": event.title.id,
                            "available": event.available,
                            "offers_count": event.offers_count,
                        },
                    )
                )
            case CountryChangeEventIn():
                rows.append(
                    (
                        CountryChange,
                        common
                        | {
                            "from_code": event.from_country.upper() if event.from_country else None,
                            "was_auto_detected": event.auto_detected,
                        },
                    )
                )
            case ServiceClickEventIn():
                rows.append(
                    (
                        ServiceClick,
                        common
                        | {
                            "media_type": event.title.media_type,
                            "tmdb_id": event.title.id,
                            "offer_key": event.offer_key,
                            "offer_type": event.offer_type,
                        },
                    )
                )
    return rows


async def record_events(
    body: EventsRequest,
    registry: CountryRegistry,
    writer: EventWriter | None,
    cache: Cache,
    *,
    headers: Mapping[str, str],
    client_ip: str | None,
    now: datetime | None = None,
) -> int:
    """Validate and queue a batch; returns how many events were queued (0 when skipped)."""
    country = validate(body, registry)
    user_agent = headers.get("user-agent", "")
    if writer is None or privacy.opted_out(headers) or privacy.is_bot(user_agent):
        return 0
    now = now or datetime.now(UTC)
    salt = await privacy.daily_salt(cache, now.date())
    rows = to_rows(
        body,
        country,
        visitor=privacy.visitor_hash(salt, client_ip, user_agent),
        device=privacy.device_type(user_agent),
        now=now,
    )
    return writer.submit(rows)
