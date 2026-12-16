# Test fixtures

Two kinds, both in the shape of TMDB API v3 responses:

- **Top level (`*.json`)**: hand-written *scenario* fixtures, trimmed to the fields the
  API reads. They set up specific cases on purpose (a non-enabled country with offers,
  the same provider under `free` and `ads`, a missing Hebrew synopsis). Edit them freely.
- **`recorded/`**: real responses captured from TMDB by `scripts/record_fixtures.py`
  (watch providers trimmed to IL, US, GB, DE). `test_recorded_contract.py` runs them
  through the API to catch drift from TMDB's real shapes. Don't edit by hand; re-record
  and review the diff.

Naming: `<endpoint>_<id>_<language>.json`.

Catalog sources' saved pages live here too, trimmed to the shapes their parsers must
handle (e.g. `cinematheque_vod.html`, from the Cinematheque's public `/vod/` page; `cellcom_tv_page.json` and `cellcom_tv_rail_items.json`, trimmed from Cellcom tv+'s public showcase APIs).
