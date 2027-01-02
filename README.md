# pylondonair

Async Python client for the [London Air](https://www.londonair.org.uk/) hourly
air-quality monitoring index, published by
[Imperial College London](https://www.imperial.ac.uk/).

`pylondonair` fetches the hourly and daily monitoring index feeds for the
Greater London monitoring network, plus the reference information feeds
(species, monitoring sites, and per-band health advice), and parses them into
clean, typed, immutable data models. It is the data layer behind the
[Home Assistant London Air integration](https://www.home-assistant.io/integrations/london_air/),
but it is a standalone library with no Home Assistant dependency and can be
used from any async Python project.

- **Async-first** — built on [`aiohttp`](https://docs.aiohttp.org/); the only
  runtime dependency (plus `tzdata` on Windows).
- **Typed** — `mypy --strict` clean, ships a `py.typed` marker, full type
  hints.
- **Immutable models** — frozen dataclasses; safe to share across tasks.
- **No auth, no config** — the public feed requires no credentials.

## Installation

```console
pip install pylondonair
```

Requires Python 3.12 or newer.

## Quickstart

```python
import asyncio

from pylondonair import LondonAirClient


async def main() -> None:
    async with LondonAirClient() as client:
        data = await client.async_update()

    print(data.group_name)  # "London"
    print(data.time_to_live)  # minutes until the feed is expected to refresh
    for authority in data.authorities.values():
        print(authority.name, authority.status)
        for site in authority.sites:
            print("  ", site.site_name, site.status, site.updated)
            for pollutant in site.pollutants:
                print("    ", pollutant.summary)  # e.g. "PM10 is Low"


asyncio.run(main())
```

### Reusing an existing session

If you already manage an `aiohttp.ClientSession` (for example, Home Assistant
passes its shared session), inject it. The client will **not** close a session
it did not create:

```python
import aiohttp
from pylondonair import LondonAirClient

async with aiohttp.ClientSession() as session:
    client = LondonAirClient(session=session)
    data = await client.async_update()
    # `session` is still open and owned by you.
```

### Connection check

`async_test_connection()` performs a lightweight GET + status check without
parsing the payload. It is intended for config-flow style validation:

```python
await client.async_test_connection()  # raises LondonAirConnectionError on failure
```

### Daily feed

`async_get_daily()` fetches the daily monitoring index. With no argument it
uses the Latest endpoint; pass a `datetime` to fetch the index for a specific
date (the API's dated endpoint):

```python
from datetime import datetime

from pylondonair import LondonAirClient

async with LondonAirClient(timeout=60.0) as client:
    latest = await client.async_get_daily()
    historical = await client.async_get_daily(date=datetime(2012, 1, 1))

print(latest.monitoring_index_date)  # aware datetime (Europe/London)
```

> **Note:** the daily feed is computed server-side and can take tens of
> seconds to respond. The default 10-second timeout is usually too short for
> the live daily endpoint; construct the client with a longer `timeout`
> (e.g. `LondonAirClient(timeout=60.0)`).

### Information feeds

In addition to the monitoring index feeds, the API publishes reference
information feeds: the set of commonly monitored species, the set of
monitoring sites, and the per-band health advice. These are reference data:
they carry no `@TimeToLive` and change rarely, so consider caching the
results for as long as is appropriate for your application.

#### Species list

`async_get_species_list()` returns the commonly monitored species:

```python
from pylondonair import LondonAirClient

async with LondonAirClient() as client:
    species = await client.async_get_species_list()

for s in species:
    print(s.code, s.name)  # e.g. "NO2 Nitrogen Dioxide"
```

Each `SpeciesInfo` carries `code`, `name`, `description`, `health_effect`,
and `link` (a URL to the species guide page).

#### Monitoring sites

`async_get_monitoring_sites()` returns the monitoring sites for the
configured group:

```python
async with LondonAirClient() as client:
    sites = await client.async_get_monitoring_sites()

for site in sites:
    print(site.site_code, site.site_name, site.site_type)
```

Each `MonitoringSite` carries the site's code, full name, local authority,
type, open/close dates (aware `Europe/London` datetimes; `date_closed` is
`None` for an open site), coordinates, display offsets, data owner/manager,
and a link to the site's public page. Coordinates are `str | None`: the API
sends an empty value for a small number of sites, which is normalised to
`None`.

#### Health advice

`async_get_health_advice(index)` returns the health advice for the band
containing the given air-quality index (1-10):

```python
async with LondonAirClient() as client:
    advice = await client.async_get_health_advice(5)

print(advice.band)  # e.g. "Moderate"
for item in advice.advice:
    print(item.population, ":", item.advice)
```

Each `HealthAdvice` carries the `band`, the inclusive `lower_index` /
`upper_index` range, and a tuple of `HealthAdviceItem` (`population`,
`advice`).

> **Note:** the API's "all bands" health-advice endpoint
> (`/Information/IndexHealthAdvice/Json`) is currently broken server-side
> (it returns HTTP 400). Use the per-index endpoint instead. An index outside
> the 1-10 range also yields HTTP 400, which surfaces as
> `LondonAirConnectionError`.

> **Note:** the band strings in the health-advice feed use a different
> capitalisation from the bulletin feeds: the health-advice feed sends
> `"Very High"` (capital H) where the bulletin feeds send `"Very high"`.
> `pylondonair` preserves each feed's exact strings; compare
> case-insensitively if you need to match across feeds.

## Scoped queries

In addition to the group-wide feeds above, the API supports querying a single
monitoring site or a single local authority, and looking up a single species
by its code. These scoped variants return the same data models as their
group-wide counterparts, but narrowed to the requested scope.

> **Note:** scoped results carry an empty `group_name` (`""`): the API does
> not echo a `@GroupName` for scoped endpoints.

### Hourly, single site

`async_update_site(site_code)` fetches the hourly monitoring index for a
single site:

```python
async with LondonAirClient() as client:
    data = await client.async_update_site("ME2")

print(data.authorities["Merton"].sites[0].site_code)  # "ME2"
```

An unknown site code returns HTTP 200 with a `null` body, which surfaces as
`LondonAirUpdateError`.

### Daily, single site

`async_get_daily_site(site_code, date=None)` fetches the daily monitoring
index for a single site. With no argument it uses the Latest endpoint; pass a
`datetime` to fetch a specific date:

```python
from datetime import datetime

async with LondonAirClient(timeout=60.0) as client:
    latest = await client.async_get_daily_site("ME2")
    historical = await client.async_get_daily_site("ME2", date=datetime(2012, 1, 1))
```

### Daily, single local authority

`async_get_daily_authority(local_authority_code, date=None)` fetches the daily
monitoring index for a single local authority. The `local_authority_code` is
the API's numeric `LocalAuthorityId` (e.g. `"24"` for Merton):

```python
async with LondonAirClient(timeout=60.0) as client:
    data = await client.async_get_daily_authority("24")

for site in data.authorities["Merton"].sites:
    print(site.site_code, site.status)
```

An unknown authority code, or a date with no data, returns HTTP 400, which
surfaces as `LondonAirConnectionError`.

> **Note:** as with the group-wide daily feed, the daily scoped endpoints are
> computed server-side and can take tens of seconds to respond. Construct the
> client with a longer `timeout` (e.g. `LondonAirClient(timeout=60.0)`).

### Species by code

`async_get_species(code)` looks up a single species by its code:

```python
async with LondonAirClient() as client:
    species = await client.async_get_species("NO2")

print(species.name, species.description)
```

An unknown species code returns HTTP 200 with a `null` `AirQualitySpecies`,
which surfaces as `LondonAirUpdateError`.

## Data model

`async_update()` returns a `LondonAirData`; `async_get_daily()` returns a
`DailyData`:

| Model | Description |
| --- | --- |
| `LondonAirData` | Top level: `group_name`, `time_to_live` (minutes), `authorities` (dict keyed by authority name). |
| `DailyData` | Top level for the daily feed: `group_name`, `time_to_live` (minutes), `monitoring_index_date` (aware `datetime`), `authorities` (dict keyed by authority name). |
| `Authority` | A local authority: `name`, `code`, centre coordinates, `sites`, `status`. |
| `Site` | A monitoring site: `site_code`, `site_name`, `site_type`, coordinates, `updated` (aware `datetime`), `pollutants` (including `"No data"` entries), `status`, `number_of_pollutants`. |
| `Pollutant` | A single species reading: `code`, `description`, `quality` (band), `index` (`""` for no-data entries), `summary` (e.g. `"PM10 is Low"`), `index_source`. |
| `SpeciesInfo` | A commonly monitored species (reference data): `code`, `name`, `description`, `health_effect`, `link`. |
| `MonitoringSite` | A monitoring site (reference data): `site_code`, `site_name`, `local_authority_code`, `local_authority_name`, `site_type`, `date_opened` / `date_closed` (aware `datetime`; `None` when open), `latitude` / `longitude` / `latitude_wgs84` / `longitude_wgs84` (`str | None`), `display_offset_x`, `display_offset_y`, `data_owner`, `data_manager`, `site_link`. |
| `HealthAdvice` | Health advice for a band: `band`, `lower_index`, `upper_index`, `advice` (tuple of `HealthAdviceItem`). |
| `HealthAdviceItem` | Advice for a population: `population`, `advice`. |

All models are frozen dataclasses (immutable). `Pollutant`, `Site`,
`Authority`, `SpeciesInfo`, `MonitoringSite`, `HealthAdvice`, and
`HealthAdviceItem` are also hashable; `LondonAirData` and `DailyData` are
not, because their `authorities` mapping is not hashable.

### Status aggregation

- `Site.status` is the most common pollutant quality band at that site over
  species with data. If no species at the site has data it is the sentinel
  string `no_species_data` (exported as `NO_SPECIES_DATA`).
- `Authority.status` is the most common site status, excluding the sentinel.
  It is `None` when the authority has no sites or all sites are
  `no_species_data`.

Ties are broken by first appearance in the payload.

### No-data species

Species whose `@AirQualityBand` is `"No data"` are included in
`Site.pollutants` with `quality == "No data"` (exported as `NO_DATA_BAND`)
and a normalised empty `index` (`""`). They are excluded from the
`Site.status` vote.

### Deduplication

The parser guarantees at most one entry per key:

- `Site.pollutants`: at most one entry per species code. A later entry with
  data replaces an earlier no-data entry; otherwise the first entry in feed
  order wins.
- `Authority.sites`: at most one site per `@SiteCode`; the first entry in
  feed order wins.
- `LondonAirData.authorities` / `DailyData.authorities`: at most one entry
  per authority name; the first entry in feed order wins.
- `parse_species_list`: at most one entry per species code; the first entry
  in feed order wins.

Dropped duplicates are logged at `DEBUG` level.

### `@TimeToLive`

The feed carries a `@TimeToLive` attribute (minutes) indicating how long the
data is expected to remain current. `pylondonair` parses it into
`LondonAirData.time_to_live` (hourly) and `DailyData.time_to_live` (daily).
If the attribute is missing or non-numeric it defaults to `60` and a warning
is logged.

### WGS84 fields (footgun)

The API exposes `@...WGS84` coordinate fields. Despite the name, these are
**projected metres** (a projected coordinate system), **not** decimal degrees.
`pylondonair` includes them verbatim under the API-faithful names
(`latitude_wgs84`, `longitude_wgs84`, `centre_latitude_wgs84`,
`centre_longitude_wgs84`) as `str | None`. Do **not** treat them as lat/long
degrees; use the plain `latitude`/`longitude` fields (decimal degrees) for
geographic purposes.

## Error handling

`pylondonair` raises a small, dedicated hierarchy rooted at `LondonAirError`:

| Exception | Raised when |
| --- | --- |
| `LondonAirConnectionError` | Network failure, timeout, or a non-2xx HTTP response. |
| `LondonAirUpdateError` | The payload is malformed or structurally invalid (bad JSON, missing sections, unparseable dates). |

```python
from pylondonair import (
    LondonAirClient,
    LondonAirConnectionError,
    LondonAirUpdateError,
)

try:
    data = await client.async_update()
except LondonAirConnectionError:
    ...  # transient; retry later
except LondonAirUpdateError:
    ...  # unexpected payload shape; inspect and report
```

### Logging

On the error path the client **raises** and does **not** log; you are
responsible for logging. This keeps the library free of presentation
concerns and avoids double-logging when a consumer (such as the Home
Assistant integration) logs the exception itself.

The one exception is a non-fatal data-quality notice: if a payload is
missing a numeric `@TimeToLive`, the parser logs a single `WARNING` and
defaults to `60` (see the `@TimeToLive` section above). This is emitted on a
successful parse, not on the error path.

## Attribution

Air quality data is provided by
[London Air](https://www.londonair.org.uk/) and
[Imperial College London](https://www.imperial.ac.uk/). The API is documented
at <https://www.imperial.ac.uk/londonair/api/>.

## License

[MIT](LICENSE).
