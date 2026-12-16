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
    print(level.id, level.name, level.author.username, level.rating, level.average_rating)

users = hw.users.search("PlayerName")
for user in users:
    print(user.id, user.username)

# Most-played listing (verified live as action=get_all&sortby=plays)
popular = hw.levels.popular()

# Profile HTML (verified live)
profile = hw.users.get(2)
print(profile.username, profile.date_joined, profile.location)

# Public replay list and news comments (verified live)
for replay in hw.users.replays(2):
    print(replay.id, replay.level_name, replay.rating)

created = hw.users.created_levels(2)
favorites = hw.users.favorites(2)
print(created[0].name, created[0].rating, favorites[0].name)
hw.users.download(2, "jim.json")

news = hw.news.list()
comments = hw.comments.download(news[0].id, "comments.json")
print(news[0].title, len(comments))

# Replay metadata and recording download use replay.hw.
# See API limitations: this probe environment received Cloudflare challenges
# for replay.hw, including from the official game page.
replay = hw.replays.get(69982364)
print(replay.comment, replay.completion_seconds)
hw.replays.download(replay.id, level_id=replay.level_id, path="replay.bin")
```

There is **no** `trending()` API action on the server. Use `levels.popular()`
(play-count browse) instead. See [API limitations](#api-limitations).

## Features

- Modular `HappyWheels` client with `levels`, `users`, `replays`, `news`, and `comments` namespaces
- Shared HTTP layer: HTTPS default, timeouts, exponential backoff retries,
  Cloudflare/soft-throttle handling
- Optional in-memory TTL response cache
- Dataclass models (`Level`, `LevelPage`, `User`, `UserProfile`, `Replay`, `ReplayDownload`, `NewsPost`, `NewsComment`)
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

### `hw.users.replays(user_id)` / `hw.replays.for_user(user_id)`

`GET /profile_replays.tjf?uid=…` — **live-verified** HTML. Jim Bonacci's page
listed 456 replays with level name, rating, created date (`MM/DD/YY`), and
`replay_id` watch links. The captured page had no pagination controls.

### `hw.replays.for_level(level_id, *, sort_by="completion_time", page=1)`

`POST /replay.hw` with `action=get_all_by_level`. Sort values used by the game
browser are `newest`, `oldest`, `rating`, and `completion_time`. `page` is the
1-based set index; the Flash browser loads 500 replays per set.

Not live-verified here: the request returned a Cloudflare challenge.

### `hw.replays.get(replay_id)`

`POST /replay.hw` with `action=get_combined`. Returns replay metadata plus the
level record. `Replay.comment` is the replay's `uc` text. Completion seconds
are `frames / 30` when the frame count is below 6000.

Not live-verified here: Cloudflare challenge, including when the official game
page requested the same replay.

### `hw.replays.download(replay_id, *, level_id=None, path=None)`

`POST /replay.hw` with `action=get_cmb_records`, `replay_id`, and `level_id`.
When `level_id` is omitted, the client looks it up with `get_combined`.

The game client reads a binary body: big-endian int32 recording length, the
recording bytes, then the encrypted level record. `ReplayDownload.save(path)`
writes the recording. The level record is returned undecrypted.

Not live-verified here for the same Cloudflare reason.

### `hw.news.list(*, page=1)`

`GET /news.tjf` — **live-verified**. Caller pages are 1-based. The site uses
0-based `pg`, so page 2 requests `pg=1`. Each post includes id, title, author,
date, body, and comment count.

### `hw.comments.for_news(news_id, *, page=1)` / `hw.comments.download(news_id, path=None)`

`GET /news_comments.tjf?nid=…` — **live-verified**. Comment rows include author,
profile id, date, and text. Page 2 uses `pg=1`. `download` walks every page
from the pagination buttons and can write JSON.

News comments are the site's public comment threads. A replay's own note is
`Replay.comment`. This client downloads comments and does not post them.

### `hw.users.created_levels(user_id)` / `hw.users.favorites(user_id)`

`GET /profile_levels.tjf?uid=…` and `GET /profile_favs.tjf?uid=…` —
**live-verified**. Each row has level id, name, displayed rating, and created
date. Jim Bonacci's pages listed 26 published levels and 22 favorites. A user
with none of those lists gets an empty page. Users with no saved replays are
parsed the same way.

`Level.rating` and `Replay.rating` remain the weighted `@rg` value from XML.
`Level.average_rating` and `Replay.average_rating` convert that weighted value
and the vote count into the 0-5 average the game displays.

Submitting a rating is a logged-in game action (`set_level.hw`,
`action=rate_level`). This client reads ratings and does not cast votes.

### `hw.users.download(user_id, path=None)`

Downloads the public profile, created levels, replays, and favorites. Writes
JSON when `path` is given.

### `hw.news.download(path=None)`

Downloads every news page and can write JSON.

### `hw.users.levels(user_id, ...)`

`action=get_pub_by_user` — probed but not confirmed with a non-empty body here.

### Models

```text
Level(id, name, author, description, published_at, character_id,
      play_count, votes, rating)
LevelPage(levels, page, page_size)
User(id, username)
UserProfile(id, username, active, date_joined, website, location, gender)
Replay(id, level_id, author, comment, created_at, frames, views, rating)
ReplayDownload(replay_id, level_id, recording, level_record)
UserReplay(id, level_name, rating, created_at)
ProfileLevel(id, name, rating, created_at)
ProfileLevelPage(user_id, username, levels, kind)
NewsPost(id, title, author, published_at, body, comment_count)
NewsComment(author, posted_at, body)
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
   `replay.hw` (`get_all_by_level`, `get_combined`, `get_cmb_records`),
   level-list pagination page 2, several `uploaded=today|week` cases.
   On 2026-12-16, `replay.hw` stayed on a Cloudflare challenge for plain HTTP,
   headless Chrome, and headed Chrome. The official game page loaded, and its
   own `replay.hw` request received the same challenge. News, news comments,
   and profile replay HTML were live-verified in that same window.
5. **Author “search” returns levels**, not a dedicated user index.
6. **No official schema** — field meanings are inferred from live XML samples.
7. Original translator bugs (`in` vs `ln`, `pc` as “player count”) are corrected:
   `ln` = name, `ps` = plays, `pc` = character index, `vs` = votes, `rg` = weighted rating.
   The rating shown in the game and on profile pages is the converted average.

## Development

```bash
pip install -e ".[dev]"
pytest
```

Fixtures under `tests/fixtures/` are trimmed from real responses captured during
live probing (search / get_all / profile HTML / news / news comments / profile
replays / profile levels / favorites). Replay XML and binary fixtures are protocol samples shaped like the
game client, because live `replay.hw` bodies were not available here.

## License

MIT
