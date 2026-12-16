"""Country registry: the config-driven list of countries the app supports."""

from functools import lru_cache
from pathlib import Path
from typing import Annotated

import yaml
from pydantic import BaseModel, Field, StringConstraints, model_validator

from app.core.config import get_settings

CountryCode = Annotated[
    str, StringConstraints(min_length=2, max_length=2, to_upper=True, pattern=r"^[A-Za-z]{2}$")
]


class CountryEntry(BaseModel):
    code: CountryCode
    enabled: bool = True


class CountryRegistry(BaseModel):
    default: CountryCode
    locale_defaults: dict[str, CountryCode] = Field(default_factory=dict)
    countries: list[CountryEntry]

    @model_validator(mode="after")
    def _check(self) -> "CountryRegistry":
        codes = [c.code for c in self.countries]
        if len(codes) != len(set(codes)):
            raise ValueError("countries.yaml lists a country code more than once")
        enabled = set(self.enabled_codes)
        if self.default not in enabled:
            raise ValueError(f"default country {self.default} is not an enabled country")
        for locale, code in self.locale_defaults.items():
            if code not in enabled:
                raise ValueError(f"locale_defaults[{locale}]={code} is not an enabled country")
        return self

    @property
    def enabled_codes(self) -> list[str]:
        """Enabled country codes, in file order."""
        return [c.code for c in self.countries if c.enabled]

    def is_enabled(self, code: str) -> bool:
        return code.upper() in self.enabled_codes

    def resolve_default(self, detected: str | None, locale: str) -> str:
        """Starting country: detected if enabled, else the locale's default, else global."""
        if detected and self.is_enabled(detected):
            return detected.upper()
        return self.locale_defaults.get(locale, self.default)


def load_registry(path: Path) -> CountryRegistry:
    with path.open(encoding="utf-8") as f:
        return CountryRegistry.model_validate(yaml.safe_load(f))


@lru_cache
def get_country_registry() -> CountryRegistry:
    return load_registry(get_settings().countries_file)
