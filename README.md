# happywheels

A professional Python client for the **Happy Wheels** level API hosted at
[totaljerkface.com](https://totaljerkface.com/).

This package modernizes the original quick script into a typed, tested library
with a single shared HTTP layer, structured models, and honest documentation of
what the unofficial API actually supports.

## Installation

```bash
pip install -e ".[dev]"   # from a clone, with test tools
# or
pip install -e .
```

Requires Python 3.10+.

## Quick start

```python
from happywheels import HappyWheels

hw = HappyWheels()

levels = hw.levels.search("Impossible")
for level in levels:
    print(level.id, level.name, level.author.username, level.rating)

users = hw.users.search("PlayerName")
for user in users:
    print(user.id, user.username)

# Most-played listing (verified live as action=get_all&sortby=plays)
popular = hw.levels.popular()

# Profile HTML (verified live)
profile = hw.users.get(2)
print(profile.username, profile.date_joined, profile.location)
```

There is **no** `trending()` API action on the server. Use `levels.popular()`
(play-count browse) instead. See [API limitations](#api-limitations).

## Features

- Modular `HappyWheels` client with `levels` and `users` namespaces
- Shared HTTP layer: HTTPS default, timeouts, exponential backoff retries,
  Cloudflare/soft-throttle handling
- Optional in-memory TTL response cache
- Dataclass models (`Level`, `LevelPage`, `User`, `UserProfile`)
- Input validation and a clear exception hierarchy
- Pytest suite with mocks based on **real observed XML/HTML fixtures**

## API reference

### `HappyWheels(...)`

| Argument | Default | Purpose |
| --- | --- | --- |
| `base_url` | `https://totaljerkface.com` | API origin (HTTPS supported; HTTP redirects) |
| `timeout` | `20` | Request timeout (seconds) |
| `max_retries` | `3` | Retries for 5xx / 429 / CF / empty soft-throttle |
| `backoff_factor` | `0.6` | Exponential backoff base |
| `cache` | `True` | In-memory TTL cache (`False` to disable) |
| `cache_ttl` | `60` | Cache lifetime in seconds |
| `user_agent` | library default | Custom `User-Agent` |

### `hw.levels.search(query, *, by="name", sort_by="newest", uploaded="anytime", page=1)`

`POST /get_level.hw` with `action=search_by_name` or `search_by_user`.

| Param | Values |
| --- | --- |
| `by` | `name`, `user` |
| `sort_by` | `newest`, `oldest`, `plays`, `rating` |
| `uploaded` | `today`, `week`, `month`, `anytime` |
| `page` | 1-based page index (server page size observed as **500**) |

Returns a `LevelPage` (iterable of `Level`).

**Live-verified:** `search_by_name` with `sortby` in `{newest, oldest, rating}`
and `uploaded` in `{anytime, month}`.

### `hw.levels.popular(*, uploaded="anytime", page=1)` / `hw.levels.browse(...)`

`POST /get_level.hw` with `action=get_all`.

**Live-verified:** `sortby=plays` + `uploaded=anytime` returned 500 levels.

### `hw.levels.get(level_id)`

`POST /get_level.hw` with `action=get_level` and `level_id`.

Probed live; only empty/Cloudflare bodies were captured in this environment
during throttling. Included for the common lookup DX; parses the same `<lv>`
schema as search when the server returns XML. Raises `NotFoundError` on empty
results.

### `hw.users.search(username, ...)`

Uses `search_by_user` (preserved from the original project). Returns
`UserSearchResult` with distinct `users` and the underlying `levels` page.

### `hw.users.get(user_id)`

`GET /profile.tjf?uid=…` — **live-verified** HTML profile parse.

### `hw.users.levels(user_id, ...)`

`action=get_pub_by_user` — probed but not confirmed with a non-empty body here.

### Models

```text
Level(id, name, author, description, published_at, character_id,
      play_count, votes, rating)
LevelPage(levels, page, page_size)
User(id, username)
UserProfile(id, username, active, date_joined, website, location, gender)
```

### Exceptions

`HappyWheelsError` → `ValidationError`, `HTTPError`, `RateLimitError`,
`NotFoundError`, `ParseError`.

## API limitations

This is an **unofficial** API reverse-engineered from Totaljerkface. Findings
from live probes (see `docs/API_PROBE.md`):

1. **No `trending` action** — requests with `action=trending` / `popular` /
   `get_trending` returned empty bodies. Use `levels.popular()` (`get_all` +
   `plays`) instead.
2. **POST-only for level XML** — `GET get_level.hw?...` returned an empty body.
3. **Cloudflare / soft throttling** — burst traffic can yield HTTP 200 empty
   bodies, then 403 Cloudflare challenges. The client retries with backoff;
   automate politely.
4. **Unverified in this environment (empty/CF only):** `get_level`,
   `get_featured`, `get_pub_by_user`, `search_by_user` non-empty body,
   `replay.hw`, pagination page 2, several `uploaded=today|week` cases.
5. **Author “search” returns levels**, not a dedicated user index.
6. **No official schema** — field meanings are inferred from live XML samples.
7. Original translator bugs (`in` vs `ln`, `pc` as “player count”) are corrected:
   `ln` = name, `ps` = plays, `pc` = character index, `vs` = votes, `rg` = rating.

## Development

```bash
pip install -e ".[dev]"
pytest
```

Fixtures under `tests/fixtures/` are trimmed from real responses captured during
live probing (search / get_all / profile HTML).

## License

MIT
