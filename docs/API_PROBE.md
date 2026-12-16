# Live API probe notes

Probes against `totaljerkface.com` were made with real HTTP requests from this environment
(2026-12-15). After an initial successful window, Cloudflare began returning
HTTP 403 “Just a moment…” challenges for `*.hw` endpoints from this IP, which
blocked further confirmation of some actions.

## Transport

| Check | Result |
| --- | --- |
| `https://totaljerkface.com/` | 200 HTML |
| `http://totaljerkface.com/` | 301 → `https://totaljerkface.com/` |
| `http://…/get_level.hw` | 301 → `https://…/get_level.hw` |
| `POST https://totaljerkface.com/get_level.hw` | Works (when not challenged) |

**Conclusion:** Use HTTPS.

## Endpoint that exists

`POST https://totaljerkface.com/get_level.hw` with
`Content-Type: application/x-www-form-urlencoded`.

Successful bodies are XML shaped like:

```xml
<lvs pg="1" pp="500">
  <lv dp="…" id="…" ln="…" pc="…" ps="…" rg="…" ui="…" un="…" vs="…">
    <uc>…</uc>
  </lv>
</lvs>
```

Observed field meanings (from live samples + consistent community mapping):

| XML | Meaning |
| --- | --- |
| `@id` | Level id |
| `@ln` | Level name |
| `@un` | Author username |
| `@ui` | Author user id |
| `@dp` | Publish date (`YYYY-MM-DD`) |
| `@ps` | Play count |
| `@vs` | Vote count |
| `@rg` | Weighted rating. The game displays a converted 0-5 average from this value and `@vs`. |
| `@pc` | Character index |
| `uc` | Description (may be empty/null) |
| `@pg` / `@pp` | Page number / page size (observed `pp=500`) |

## Actions verified with non-empty XML (at least once)

| action | Parameters observed to return data | Notes |
| --- | --- | --- |
| `search_by_name` | `sterm`, `page`, `sortby`, `uploaded` | Confirmed for `sortby` in `{newest, oldest, rating}` and `uploaded` in `{anytime, month}` with term `test` / `level` |
| `get_all` | `page`, `sortby=plays`, `uploaded=anytime` | Returned 500 levels (popular/most-played style listing) |

## Actions tested; no successful body captured in this run

These were POSTed and recorded. Responses were either empty HTTP 200 (during
throttling) or later Cloudflare 403. **Not claimed as working in this package’s
docs unless noted.**

| action / path | Observation |
| --- | --- |
| `search_by_user` | Empty 200 then CF 403 (original repo used this; same param shape as `search_by_name`) |
| `get_level` + `level_id` | Empty 200 then CF 403 |
| `get_featured` | Empty 200 then CF 403 |
| `get_pub_by_user` + `user_id` | Empty 200 then CF 403 |
| `get_all` with `sortby=newest/oldest/rating` | Empty 200 in the successful window (only `plays` returned data then) |
| `search_by_name` `sortby=plays` | Empty 200 in successful window |
| `uploaded=today/week` | Often empty 200 (may be no matches and/or throttle) |
| `page=2` | Empty 200 during throttle / later CF |
| `POST https://totaljerkface.com/replay.hw` (`get_combined`, `get_all_by_level`, `get_cmb_records`) | Empty / CF. On 2026-12-16 the official game page also received HTTP 403 Cloudflare for `replay.hw`, while `get_event.hw` returned JSON. |
| Invented actions `trending`, `popular`, `get_trending`, … | Empty body (no evidence they exist) |
| `GET get_level.hw?...` | Empty body (POST required) |
| Paths like `/get_user.hw`, `/level.hw`, `/api/get_level.hw` | 404 |

## News, comments, and profile replays (verified 2026-12-16)

| Request | Result |
| --- | --- |
| `GET /news.tjf` | 200 HTML, 7 posts. Newest post `nid=92`, 221 comments. Pagination buttons use 0-based `pg` (`pg=0` is page 1). |
| `GET /news.tjf?pg=1` | 200 HTML, page 2. First title `Minor Happy Wheels Update`. |
| `GET /news_comments.tjf?nid=92` | 200 HTML, header `Comments — Page 1`, 65 comment rows. |
| `GET /news_comments.tjf?nid=92&pg=1` | 200 HTML, header `Comments — Page 2`. `page=2` without `pg` stayed on page 1. |
| `comments.download(92)` | 221 comments across 4 pages, matching the news comment count. |
| `news.download()` | 84 posts across 12 pages. |
| `GET /profile_replays.tjf?uid=2` | 200 HTML, `Replays Created by Jim Bonacci`, 456 `replay_id` links, no pagination controls. |
| `GET /profile_replays.tjf?uid=1` | 200 HTML, `Ben Haynes has no saved replays`, zero rows. |
| `GET /profile_levels.tjf?uid=2` | 200 HTML, `Levels created by Jim Bonacci`, 26 rows with displayed rating and `YYYY-MM-DD` dates. |
| `GET /profile_favs.tjf?uid=2` | 200 HTML, `Jim Bonacci's favorite levels`, 22 rows with displayed rating. |
| `GET /profile_levels.tjf?uid=1` | 200 HTML, `Ben Haynes has no published levels`. |
| `GET /profile_favs.tjf?uid=1` | 200 HTML, `Ben Haynes has no favorite levels`. |
| `GET /profile_replays.tjf?uid=3` | 200 HTML, inactive account, no list. |

Comment rows use `div.forum_area.force_wrap`, `By <a href="profile.tjf?uid=…">name</a> on Month DD, YYYY`, then the comment text.

## Replay protocol used by the game client

These request shapes come from the Flash client and community wrappers. Live
XML/binary bodies were not captured in this environment.

| Action | Parameters | Response |
| --- | --- | --- |
| `get_all_by_level` | `level_id`, `page`, `sortby` | XML `<rp>` records. Game sort values: `newest`, `oldest`, `rating`, `completion_time`. |
| `get_combined` | `replay_id` | XML with replay `rp` and level `lv`. Replay fields include `@id`, `@li`, `@ui`, `@un`, `@rg`, `@vs`, `@vw`, `@dc`, `uc`, `@pc`, `@ct`, `@ar`, `@vr`. |
| `get_cmb_records` | `replay_id`, `level_id` | Binary: big-endian int32 length, recording bytes, encrypted level record. Error bodies start with `failure:`. |

## Profile HTML (verified)

`GET https://totaljerkface.com/profile.tjf?uid=2` → 200 HTML with header
`Jim Bonacci's Profile` and a profile table (`Date Joined`, `Website`,
`Location`, `Gender`).

## Soft throttling

Identical successful payloads sometimes returned **HTTP 200 with an empty body**
after burst traffic, before Cloudflare hard-blocked the IP. Empty bodies therefore
cannot alone prove an action is unsupported.
