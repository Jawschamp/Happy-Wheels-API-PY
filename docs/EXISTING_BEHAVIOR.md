# Existing behavior (pre-modernization)

Source analyzed: `Testing.py`, `README.md` (commit `f1ef06e` on `main`).

## README.md

Minimal project blurb describing a quick Happy Wheels Python wrapper.

## Testing.py

### `Translator`

String-key maps intended to decode XML field names after `xmltodict` parsing.

- `LevelTranslator`: `date=dp`, `level_name=in`, `author=un`, `disc=uc`, `player_count=pc`, `level_rating=rg`
- `AuthorTranslator`: attribute-style keys with `@` prefix (`@dp`, `@id`, `@in`, `@rg`, `@un`)

**Note:** Live responses use `@ln` for level name (not `in` / `@in`), `@ps` for play count, and `@pc` for character id — the original translator mappings were incomplete/incorrect relative to observed XML.

### `Level`

- Base URL: `http://totaljerkface.com/get_level.hw` (HTTP)
- `search_level_by_level_name(name_of_lvl)`:
  - `POST` form fields: `action=search_by_name`, `page=1`, `sortby=newest`, `uploaded=week`, `sterm=<name>`
  - Parses XML → dict via `xmltodict`
  - Writes `Test.json` to the working directory
  - Returns the parsed dict
- `level_list(show_full_list, lvl_name)`:
  - If `show_full_list` is true, calls search and `print`s top-level dict keys
  - Methods are unbound (no `self` / `@staticmethod`)

### `Author`

- Reuses `Level.search` URL
- `search_author(author_name)`:
  - `POST` form fields: `action=search_by_user`, `page=1`, `sortby=newest`, `uploaded=week`, `sterm=<name>`
  - Writes `Author.json`
  - Returns parsed dict
- `for_author_list(show_full_list, author_name)`:
  - Iterates `AuthorParser["lvs"]["lv"]` and prints author username + date using `Translator.AuthorTranslator`

### Behaviors removed in the modernization

- Hardcoded `Test.json` / `Author.json` writes
- Console `print` listing helpers
- Plain HTTP default (HTTPS is used when supported)
