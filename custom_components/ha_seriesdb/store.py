"""Persistente Ablage der verfolgten Serien und gesehenen Episoden.

Nutzt das eingebaute Storage-Helper von Home Assistant, die Daten landen
also ganz normal unter `.storage/ha_seriesdb_data`.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import STORAGE_KEY, STORAGE_VERSION


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _seasons_info(seasons: list[dict[str, Any]] | None, fallback: dict[str, Any] | None) -> dict[str, Any]:
    """Beschreibung, Jahr und Bewertung je Staffel (Schlüssel: Staffelnummer als Text)."""
    if seasons is None:
        return fallback or {}
    return {
        str(s["season_number"]): {
            "overview": s.get("overview", ""),
            "year": s.get("year", ""),
            "rating": s.get("rating", 0),
        }
        for s in seasons
        if s.get("season_number") is not None
    }


class TMDBStore:
    """Verwaltet `{"series": {series_id: {...}}}` und speichert es persistent."""

    def __init__(self, hass: HomeAssistant) -> None:
        self._store: Store = Store(hass, STORAGE_VERSION, STORAGE_KEY)
        self._data: dict[str, Any] = {"series": {}}

    async def async_load(self) -> None:
        stored = await self._store.async_load()
        if stored:
            self._data = stored
        self._data.setdefault("series", {})

    async def _async_save(self) -> None:
        await self._store.async_save(self._data)

    # -- Lesezugriffe -------------------------------------------------

    def get_all_series(self) -> dict[str, Any]:
        return self._data["series"]

    def get_series(self, series_id: str) -> dict[str, Any] | None:
        return self._data["series"].get(str(series_id))

    def is_tracked(self, series_id: str) -> bool:
        return str(series_id) in self._data["series"]

    def get_ids_needing_meta_refresh(self, language: str) -> list[str]:
        """IDs aller Serien, deren Titel/Beschreibung in einer anderen Sprache gespeichert sind.

        Fehlt die Angabe (Daten aus älteren Versionen), wurde auf Deutsch
        gespeichert - das war bis dahin die fest eingestellte Sprache.
        """
        return [
            series_id
            for series_id, series in self._data["series"].items()
            if (series.get("meta_language") or "de-DE") != language
        ]

    # -- Serien verwalten ----------------------------------------------

    async def async_add_series(
        self, series_id: str, info: dict[str, Any], save: bool = True
    ) -> None:
        series_id = str(series_id)
        existing = self._data["series"].get(series_id, {})
        self._data["series"][series_id] = {
            "series_id": series_id,
            "name": info.get("name", existing.get("name", "")),
            "overview": info.get("overview", existing.get("overview", "")),
            "image": info.get("image", existing.get("image", "")),
            "status": info.get("status", existing.get("status", "")),
            "network": info.get("network", existing.get("network", "")),
            "year": info.get("year", existing.get("year", "")),
            "imdb_id": info.get("imdb_id", existing.get("imdb_id", "")),
            "genres": info.get("genres", existing.get("genres", [])),
            "rating": info.get("rating", existing.get("rating", 0)),
            "votes": info.get("votes", existing.get("votes", 0)),
            "seasons_info": _seasons_info(info.get("_seasons"), existing.get("seasons_info")),
            "meta_language": info.get("language", existing.get("meta_language")),
            "added_at": existing.get("added_at", _now()),
            "episodes": existing.get("episodes", {}),
            "watched": existing.get("watched", {}),
            "archived": existing.get("archived", False),
            "persons": existing.get("persons", []),
            "watch_providers": existing.get("watch_providers"),
            # Fortschreibung für die Ereignisse (siehe events.py); fehlt der Wert,
            # wird beim nächsten Abgleich nur der Stand gemerkt, nichts gemeldet.
            "aired_seen": existing.get("aired_seen"),
            "seasons_seen": existing.get("seasons_seen"),
        }
        if save:
            await self._async_save()

    async def async_remove_series(self, series_id: str) -> None:
        self._data["series"].pop(str(series_id), None)
        await self._async_save()

    def get_tracked_ids(self) -> list[str]:
        """Liefert alle nicht-archivierten Serien-IDs.

        Archivierte Serien gelten als abgeschlossen und werden vom
        Watch-Provider-Refresh im Coordinator bewusst ausgenommen.
        """
        return [
            series_id
            for series_id, series in self._data["series"].items()
            if not series.get("archived", False)
        ]

    async def async_update_series_details(
        self, series_id: str, info: dict[str, Any], save: bool = True
    ) -> None:
        """Aktualisiert Jahr, Genres, Bewertung und Staffelinfos einer vorhandenen Serie."""
        series = self._data["series"].get(str(series_id))
        if series is None:
            return
        series["year"] = info.get("year", series.get("year", ""))
        series["imdb_id"] = info.get("imdb_id", series.get("imdb_id", ""))
        series["genres"] = info.get("genres", series.get("genres", []))
        series["rating"] = info.get("rating", series.get("rating", 0))
        series["votes"] = info.get("votes", series.get("votes", 0))
        series["seasons_info"] = _seasons_info(info.get("_seasons"), series.get("seasons_info"))
        if save:
            await self._async_save()

    def merge_user_data(
        self,
        series_id: str,
        *,
        is_new: bool,
        added_at: str | None,
        archived: bool,
        watched: dict[str, str | None],
        persons: list[str],
    ) -> int:
        """Führt importierte Nutzerdaten in eine vorhandene Serie ein (ohne zu speichern).

        Zusammenführen, nie überschreiben: Bei einer bereits vorhandenen Serie
        bleiben Archiv-Status und Hinzufügedatum unverändert, gesehene Episoden
        und Personen werden ergänzt. Gesehen-Markierungen für Episoden, die
        TMDB hier nicht kennt, werden verworfen. Liefert die Zahl neu als
        gesehen markierter Episoden.
        """
        series = self._data["series"].get(str(series_id))
        if series is None:
            return 0
        if is_new:
            if added_at:
                series["added_at"] = added_at
            series["archived"] = bool(archived)
        marked = 0
        for episode_id, timestamp in watched.items():
            if episode_id in series["episodes"] and episode_id not in series["watched"]:
                series["watched"][episode_id] = timestamp or _now()
                marked += 1
        if persons:
            series["persons"] = list(dict.fromkeys([*series.get("persons", []), *persons]))
        return marked

    async def async_save(self) -> None:
        """Schreibt den Speicher sofort (z.B. nach einem Abgleich mit save=False)."""
        await self._async_save()

    async def async_update_episodes(
        self, series_id: str, episodes: list[dict[str, Any]], save: bool = True
    ) -> None:
        """Aktualisiert die bekannten Episoden einer Serie, ohne den Sehstatus zu verlieren."""
        series_id = str(series_id)
        series = self._data["series"].get(series_id)
        if series is None:
            return
        episodes_by_id = {ep["episode_id"]: ep for ep in episodes}
        series["episodes"] = episodes_by_id
        # gesehen-Markierungen für inzwischen gelöschte Episoden entfernen
        series["watched"] = {
            ep_id: ts for ep_id, ts in series["watched"].items() if ep_id in episodes_by_id
        }
        if save:
            await self._async_save()

    # -- Sehstatus -------------------------------------------------------

    async def async_set_episode_watched(
        self, series_id: str, episode_id: str, watched: bool
    ) -> None:
        series = self._data["series"].get(str(series_id))
        if series is None:
            return
        episode_id = str(episode_id)
        if watched:
            series["watched"][episode_id] = _now()
        else:
            series["watched"].pop(episode_id, None)
        await self._async_save()

    async def async_set_season_watched(
        self, series_id: str, season_number: int, watched: bool
    ) -> None:
        series = self._data["series"].get(str(series_id))
        if series is None:
            return
        for ep_id, ep in series["episodes"].items():
            if ep.get("season_number") == season_number:
                if watched:
                    series["watched"][ep_id] = _now()
                else:
                    series["watched"].pop(ep_id, None)
        await self._async_save()

    async def async_mark_watched_up_to(self, series_id: str, episode_id: str) -> None:
        """Markiert die angegebene Episode sowie alle vorherigen als gesehen.

        "Vorherig" bezieht sich auf (Staffelnummer, Episodennummer), damit
        z.B. das Anhaken von S03E04 automatisch auch S01, S02 und S03E01-03
        mit markiert.
        """
        series = self._data["series"].get(str(series_id))
        if series is None:
            return
        target = series["episodes"].get(str(episode_id))
        if target is None:
            return
        target_key = (target.get("season_number", 0), target.get("episode_number", 0))
        for ep_id, ep in series["episodes"].items():
            key = (ep.get("season_number", 0), ep.get("episode_number", 0))
            if key <= target_key:
                series["watched"][ep_id] = _now()
        await self._async_save()

    def get_progress(self, series_id: str) -> dict[str, int]:
        series = self._data["series"].get(str(series_id))
        if series is None:
            return {"total": 0, "watched": 0}
        total = len(series["episodes"])
        watched = len(series["watched"])
        return {"total": total, "watched": watched}

    # -- Archiv ------------------------------------------------------------

    async def async_set_archived(self, series_id: str, archived: bool) -> None:
        series = self._data["series"].get(str(series_id))
        if series is None:
            return
        series["archived"] = bool(archived)
        await self._async_save()

    async def async_set_persons(self, series_id: str, persons: list[str]) -> None:
        """Speichert die `person.*`-Entitäten, für die die Serie vorgemerkt ist."""
        series = self._data["series"].get(str(series_id))
        if series is None:
            return
        series["persons"] = list(dict.fromkeys(persons))
        await self._async_save()

    # -- Streaming-Verfügbarkeit -------------------------------------------

    async def async_update_watch_providers(
        self, series_id: str, providers: dict[str, Any], save: bool = True
    ) -> None:
        series = self._data["series"].get(str(series_id))
        if series is None:
            return
        series["watch_providers"] = {
            "region": providers.get("region", ""),
            "flatrate": providers.get("flatrate", []),
            "rent": providers.get("rent", []),
            "buy": providers.get("buy", []),
            "ads": providers.get("ads", []),
            "free": providers.get("free", []),
            "link": providers.get("link", ""),
            "fetched_at": _now(),
        }
        if save:
            await self._async_save()
