"""Erkennt Änderungen beim Abgleich mit TMDB und macht daraus Ereignisse.

Home-Assistant-Automationen können damit auf *alle* verfolgten Serien reagieren,
ohne eine Serien-ID eintragen zu müssen:

- ``ha_seriesdb_new_episode``: eine Folge ist erschienen (Sendedatum erreicht)
- ``ha_seriesdb_new_season``: TMDB führt eine neue Staffel (Ankündigung)
- ``ha_seriesdb_canceled``: die Serie wurde abgesagt
- ``ha_seriesdb_available``: die Serie ist jetzt bei einem eigenen Dienst im Abo

Falsche Meldungen werden bewusst vermieden: Beim ersten Mal (neu hinzugefügte
Serie, Update von einer älteren Version, Import) wird der Stand nur gemerkt,
nichts gemeldet. Welche Folgen und Staffeln schon gemeldet wurden, steht im
Speicher (`aired_seen`, `seasons_seen`), damit ein kurzer Aussetzer von TMDB
dieselbe Folge nicht ein zweites Mal meldet.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .const import DOMAIN

EVENT_NEW_EPISODE = f"{DOMAIN}_new_episode"
EVENT_NEW_SEASON = f"{DOMAIN}_new_season"
EVENT_CANCELED = f"{DOMAIN}_canceled"
EVENT_AVAILABLE = f"{DOMAIN}_available"

# So viele Folgennamen stehen höchstens in einem Ereignis (die Anzahl steht in `count`).
MAX_LISTED_EPISODES = 10


@dataclass
class Snapshot:
    """Stand einer Serie vor dem Abgleich."""

    status: str
    # None = Streaming-Daten waren noch nie geladen (dann wird nichts gemeldet)
    available_on: frozenset[str] | None


def available_on(series: dict[str, Any], provider_ids: set[int]) -> list[str]:
    """Namen der eigenen Anbieter, die die Serie aktuell im Abo (flatrate) haben."""
    if not provider_ids:
        return []
    providers = series.get("watch_providers") or {}
    return [
        p["provider_name"]
        for p in providers.get("flatrate", [])
        if p.get("provider_id") in provider_ids
    ]


def take_snapshot(series: dict[str, Any] | None, provider_ids: set[int]) -> Snapshot | None:
    if series is None:
        return None
    has_providers = bool(series.get("watch_providers"))
    return Snapshot(
        status=series.get("status") or "",
        available_on=frozenset(available_on(series, provider_ids)) if has_providers else None,
    )


def episode_label(episode: dict[str, Any]) -> str:
    return (
        f"S{episode.get('season_number', 0):02d}E{episode.get('episode_number', 0):02d}"
        f" – {episode.get('name', '')}"
    )


def _aired(series: dict[str, Any], today: str) -> dict[str, dict[str, Any]]:
    """Episoden, deren Sendedatum erreicht ist (Specials, Staffel 0, ausgenommen)."""
    return {
        ep_id: ep
        for ep_id, ep in series.get("episodes", {}).items()
        if ep.get("season_number", 0) > 0 and ep.get("aired") and ep["aired"] <= today
    }


def _season_numbers(series: dict[str, Any]) -> set[int]:
    return {
        ep["season_number"]
        for ep in series.get("episodes", {}).values()
        if ep.get("season_number", 0) > 0
    }


def detect_events(
    before: Snapshot | None,
    series: dict[str, Any],
    provider_ids: set[int],
    today: str,
) -> list[tuple[str, dict[str, Any]]]:
    """Vergleicht den Stand vor und nach dem Abgleich und liefert (Ereignis, Daten).

    Ändert `series` in einem Punkt: `aired_seen` und `seasons_seen` werden
    fortgeschrieben (der Aufrufer speichert danach).
    """
    events: list[tuple[str, dict[str, Any]]] = []

    # -- Neue Folgen (Sendedatum erreicht) ---------------------------------
    aired = _aired(series, today)
    seen = series.get("aired_seen")
    if seen is None:
        series["aired_seen"] = sorted(aired)  # erster Stand: merken, nicht melden
    else:
        seen_set = set(seen)
        new_ids = [ep_id for ep_id in aired if ep_id not in seen_set]
        if new_ids:
            new_eps = sorted(
                (aired[i] for i in new_ids),
                key=lambda e: (e.get("season_number", 0), e.get("episode_number", 0)),
            )
            latest = new_eps[-1]
            events.append(
                (
                    EVENT_NEW_EPISODE,
                    {
                        "count": len(new_eps),
                        "episodes": [episode_label(e) for e in new_eps[:MAX_LISTED_EPISODES]],
                        "latest": episode_label(latest),
                        "season_number": latest.get("season_number"),
                        "episode_number": latest.get("episode_number"),
                        "aired": latest.get("aired"),
                    },
                )
            )
        series["aired_seen"] = sorted({*seen, *aired})

    # -- Neue Staffeln (Ankündigung bei TMDB) ----------------------------------
    seasons = _season_numbers(series)
    seasons_seen = series.get("seasons_seen")
    if seasons_seen is None:
        series["seasons_seen"] = sorted(seasons)
    else:
        new_seasons = sorted(seasons - set(seasons_seen))
        if new_seasons:
            first_dates = sorted(
                ep["aired"]
                for ep in series.get("episodes", {}).values()
                if ep.get("season_number") in new_seasons and ep.get("aired")
            )
            events.append(
                (
                    EVENT_NEW_SEASON,
                    {
                        "season_number": new_seasons[-1],
                        "seasons": new_seasons,
                        "first_air_date": first_dates[0] if first_dates else None,
                    },
                )
            )
        series["seasons_seen"] = sorted({*seasons_seen, *seasons})

    # -- Abgesagt ---------------------------------------------------------------
    status = series.get("status") or ""
    if before is not None and before.status and before.status != "Canceled" and status == "Canceled":
        events.append((EVENT_CANCELED, {"status": status, "previous_status": before.status}))

    # -- Jetzt bei einem eigenen Dienst verfügbar --------------------------------
    if before is not None and before.available_on is not None:
        now = available_on(series, provider_ids)
        new = [name for name in now if name not in before.available_on]
        if new:
            events.append((EVENT_AVAILABLE, {"providers": new, "available_on": now}))

    return events
