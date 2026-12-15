"""Minimal usage examples for the happywheels package.

These examples hit the live Totaljerkface API. The service may rate-limit or
present Cloudflare challenges under automated traffic — prefer the unit tests
for offline verification.
"""

from __future__ import annotations

from happywheels import HappyWheels, HappyWheelsError


def main() -> None:
    with HappyWheels(timeout=20, max_retries=3) as hw:
        try:
            page = hw.levels.search("test", uploaded="anytime", sort_by="newest")
            print(f"search hits: {len(page)} (page={page.page}, size={page.page_size})")
            for level in list(page)[:5]:
                print(f"  [{level.id}] {level.name!r} by {level.author} plays={level.play_count}")

            popular = hw.levels.popular()
            print(f"popular: {len(popular)} levels")
            if popular:
                top = popular[0]
                print(f"  top plays: {top.name!r} ({top.play_count})")

            profile = hw.users.get(2)
            print(f"profile: {profile.username} joined {profile.date_joined}")
        except HappyWheelsError as exc:
            print(f"API error: {exc}")


if __name__ == "__main__":
    main()
