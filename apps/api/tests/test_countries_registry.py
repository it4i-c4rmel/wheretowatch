from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.core.countries import CountryRegistry, load_registry


def test_shipped_registry_enables_il_us_gb() -> None:
    registry = load_registry(Settings(_env_file=None).countries_file)
    assert registry.enabled_codes == ["IL", "US", "GB"]
    assert registry.default == "US"


@pytest.mark.parametrize(
    ("detected", "locale", "expected"),
    [
        ("GB", "en", "GB"),  # detected and enabled
        ("gb", "he", "GB"),  # case-insensitive
        ("FR", "en", "US"),  # not enabled -> global default
        ("FR", "he", "IL"),  # not enabled -> Hebrew UI default
        (None, "en", "US"),
    ],
)
def test_resolve_default(detected: str | None, locale: str, expected: str) -> None:
    registry = load_registry(Settings(_env_file=None).countries_file)
    assert registry.resolve_default(detected, locale) == expected


def test_adding_a_country_is_config_only(tmp_path: Path) -> None:
    path = tmp_path / "countries.yaml"
    path.write_text(
        "default: US\ncountries:\n  - code: US\n  - code: de\n  - code: FR\n    enabled: false\n",
        encoding="utf-8",
    )
    registry = load_registry(path)
    assert registry.enabled_codes == ["US", "DE"]
    assert registry.is_enabled("de")
    assert not registry.is_enabled("FR")


def test_default_must_be_enabled() -> None:
    with pytest.raises(ValidationError, match="default country"):
        CountryRegistry.model_validate(
            {"default": "FR", "countries": [{"code": "US"}, {"code": "FR", "enabled": False}]}
        )


def test_duplicate_codes_rejected() -> None:
    with pytest.raises(ValidationError, match="more than once"):
        CountryRegistry.model_validate(
            {"default": "US", "countries": [{"code": "US"}, {"code": "us"}]}
        )
