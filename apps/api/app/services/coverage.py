"""What we can and can't see per country, for the "how complete is this?" note.

Checked: our full catalog syncs. Partial: sources marked partial or estimated (absence
there means little). Unchecked: services listed in countries.yaml that we can't read.
Static data (source code + config), so it never depends on the database.
"""

from app.catalog.sources import SOURCES
from app.core.countries import CountryRegistry
from app.schemas.api import Coverage, CoverageService


def coverage_for(registry: CountryRegistry, country: str, ui_locale: str) -> Coverage:
    hebrew = ui_locale == "he"
    coverage = Coverage()
    for source in SOURCES.values():
        info = source.info
        if info.country != country:
            continue
        service = CoverageService(
            name=info.name_he if hebrew else info.name_en, url=info.website_url
        )
        if info.partial or info.estimated:
            coverage.partial.append(service)
        else:
            coverage.checked.append(service)
    coverage.unchecked = [
        CoverageService(name=s.name_he if hebrew else s.name_en, url=s.url)
        for s in registry.unchecked_services(country)
    ]
    return coverage
