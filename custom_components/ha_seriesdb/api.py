"""Schlanker asynchroner Client für die kostenlose themoviedb.org (TMDB) API v3.

Es wird bewusst kein zusätzliches Python-Paket genutzt, sondern nur die in
Home Assistant ohnehin vorhandene aiohttp-Session, damit die Integration
keine externen Requirements benötigt.

API-Dokumentation: https://developer.themoviedb.org/reference/intro/getting-started
"""
from __future__ import annotations

import asyncio
import logging
import re
from datetime import date
from typing import Any

import async_timeout
from aiohttp import ClientSession, ContentTypeError

from .const import (
    FALLBACK_REGIONS,
    STREAMING_DISCOVER_PAGES,
    TMDB_BASE_URL,
    TMDB_IMAGE_BASE,
    TMDB_LANGUAGE,
    TMDB_POSTER_SIZE,
    TMDB_PROVIDER_LOGO_SIZE,
    TMDB_STILL_SIZE,
)

_LOGGER = logging.getLogger(__name__)

REQUEST_TIMEOUT = 20

# Kategorien, in die TMDB (über JustWatch) Streaming-Angebote einsortiert:
# flatrate = Abo, rent/buy = Leihen/Kaufen, ads = kostenlos mit Werbung,
# free = vollständig kostenlos.
PROVIDER_CATEGORIES = ("flatrate", "rent", "buy", "ads", "free")


# Schriften (Arabisch, indische, südostasiatische, CJK, Hangul), in denen TMDB
# Titel ohne Übersetzung liefert. Solche Serien werden in der Liste "Neu"
# ausgeblendet, sofern die Abfragesprache nicht selbst eine solche Schrift nutzt.
_HIDDEN_SCRIPTS = re.compile(
    "[\u0600-\u06ff\u0750-\u077f\u08a0-\u08ff\u0900-\u0eff\u1000-\u109f\u1100-\u11ff"
    "\u1780-\u17ff\u3040-\u30ff\u3130-\u318f\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af"
    "\ufb50-\ufdff\ufe70-\ufeff]"
)
_NATIVE_SCRIPT_LANGUAGES = {"ar", "fa", "he", "hi", "ja", "ko", "th", "zh"}


class TMDBError(Exception):
    """Allgemeiner Fehler bei der Kommunikation mit themoviedb.org."""


class TMDBAuthError(TMDBError):
    """API-Key wurde von themoviedb.org abgelehnt."""


def _image_url(path: str | None, size: str) -> str:
    if not path:
        return ""
    return f"{TMDB_IMAGE_BASE}{size}{path}"


def _map_series_item(item: dict[str, Any]) -> dict[str, Any] | None:
    """Vereinfacht einen Eintrag aus Listen-Endpunkten (Suche, Neu)."""
    series_id = item.get("id")
    if series_id is None:
        return None
    first_air_date = item.get("first_air_date") or ""
    return {
        "series_id": str(series_id),
        "name": item.get("name") or item.get("original_name") or "?",
        "overview": item.get("overview", ""),
        "image": _image_url(item.get("poster_path"), TMDB_POSTER_SIZE),
        "year": first_air_date[:4],
        "first_air_date": first_air_date,
        "rating": item.get("vote_average") or 0,
        "votes": item.get("vote_count") or 0,
        "status": "",
        "network": "",
    }


def _map_provider(item: dict[str, Any]) -> dict[str, Any]:
    return {
        "provider_id": item.get("provider_id"),
        "provider_name": item.get("provider_name", ""),
        "logo_path": _image_url(item.get("logo_path"), TMDB_PROVIDER_LOGO_SIZE),
    }


# Home-Assistant-Sprache -> TMDB-Sprachcode (TMDB erwartet z.B. "de-DE").
_TMDB_LANGUAGE_MAP = {
    "de": "de-DE",
    "en": "en-US",
    "zh-Hans": "zh-CN",
    "zh-Hant": "zh-TW",
    "nb": "no",
}


def tmdb_language(ha_language: str | None) -> str:
    """Leitet die TMDB-Sprache aus der Home-Assistant-Sprache ab (Fallback: Deutsch)."""
    if not ha_language:
        return TMDB_LANGUAGE
    return _TMDB_LANGUAGE_MAP.get(ha_language, ha_language)


class TMDBClient:
    """Kapselt die wenigen TMDB-Endpunkte, die diese Integration braucht.

    TMDB nutzt (in der kostenlosen "API Key (v3 auth)"-Variante) einen
    simplen API-Key, der bei jeder Anfrage als Query-Parameter mitgeschickt
    wird – es ist also kein separater Login-Schritt nötig.
    """

    def __init__(
        self, session: ClientSession, api_key: str, language: str = TMDB_LANGUAGE
    ) -> None:
        self._session = session
        self._api_key = api_key
        self._language = language

    @property
    def language(self) -> str:
        """TMDB-Sprache, in der Titel, Beschreibungen usw. abgefragt werden."""
        return self._language

    async def _request(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        query = {"api_key": self._api_key, "language": self._language}
        if params:
            query.update(params)

        try:
            async with async_timeout.timeout(REQUEST_TIMEOUT):
                resp = await self._session.get(f"{TMDB_BASE_URL}{path}", params=query)
        except Exception as err:  # noqa: BLE001
            raise TMDBError(f"Anfrage an themoviedb.org fehlgeschlagen: {err}") from err

        if resp.status == 401:
            raise TMDBAuthError("API-Key wurde von themoviedb.org abgelehnt (401).")
        if resp.status == 404:
            raise TMDBError("Nicht gefunden (404) bei themoviedb.org.")
        if resp.status == 429:
            raise TMDBError("Rate-Limit von themoviedb.org erreicht, bitte kurz warten.")
        if resp.status != 200:
            raise TMDBError(f"themoviedb.org antwortete mit HTTP {resp.status} für {path}.")

        try:
            return await resp.json()
        except ContentTypeError as err:
            raise TMDBError("Unerwartete Antwort von themoviedb.org.") from err

    async def async_test_connection(self) -> None:
        """Wird beim Einrichten des Config-Flows genutzt, um den API-Key zu prüfen."""
        await self._request("/authentication")

    async def async_search_series(self, query: str) -> list[dict[str, Any]]:
        """Sucht Serien über /search/tv und liefert eine vereinfachte Liste zurück."""
        data = await self._request(
            "/search/tv", params={"query": query, "include_adult": "false"}
        )
        mapped = (_map_series_item(item) for item in data.get("results", []))
        return [series for series in mapped if series]

    async def async_discover_streaming(
        self, region: str, provider_id: int, today: date | None = None
    ) -> list[dict[str, Any]]:
        """Neueste Serien, die in der Region bei einem Streamingdienst im Abo laufen.

        Nutzt /discover/tv (nur Flatrate-Angebote, nach Erstausstrahlung
        absteigend, ohne noch nicht gestartete Serien). TMDB kennt kein Datum, ab
        dem eine Serie im Katalog eines Dienstes ist - "neu" bedeutet hier also
        "neu gestartet und beim Dienst verfügbar" (neue Staffeln alter Serien
        zählen nicht).
        """
        today = today or date.today()
        params = {
            "watch_region": region,
            "with_watch_providers": str(provider_id),
            "with_watch_monetization_types": "flatrate",
            "sort_by": "first_air_date.desc",
            "first_air_date.lte": today.isoformat(),
            "include_adult": "false",
            "vote_count.gte": 5,
        }
        pages = await asyncio.gather(
            *(
                self._request("/discover/tv", params={**params, "page": page})
                for page in range(1, STREAMING_DISCOVER_PAGES + 1)
            )
        )
        hide_scripts = self._language.split("-")[0].lower() not in _NATIVE_SCRIPT_LANGUAGES
        results: list[dict[str, Any]] = []
        seen: set[str] = set()
        for page in pages:
            for item in page.get("results", []):
                series = _map_series_item(item)
                if not series or series["series_id"] in seen:
                    continue
                seen.add(series["series_id"])
                if hide_scripts and _HIDDEN_SCRIPTS.search(series["name"]):
                    continue
                if not series["image"] and not series["overview"]:
                    continue
                results.append(series)
        return results

    async def async_get_series(self, series_id: str) -> dict[str, Any]:
        """Holt Serien-Infos (Titel, Poster, Beschreibung, Status, Staffelliste)."""
        series = await self._request(
            f"/tv/{series_id}", params={"append_to_response": "external_ids"}
        )
        networks = series.get("networks") or []
        year = (series.get("first_air_date") or "")[:4]
        seasons = [
            {
                "season_number": s.get("season_number"),
                "episode_count": s.get("episode_count", 0),
                "overview": s.get("overview") or "",
                "year": (s.get("air_date") or "")[:4],
                "rating": s.get("vote_average") or 0,
            }
            for s in series.get("seasons", [])
            if s.get("season_number") is not None
        ]
        return {
            "series_id": str(series_id),
            "name": series.get("name", ""),
            "overview": series.get("overview", ""),
            "image": _image_url(series.get("poster_path"), TMDB_POSTER_SIZE),
            "status": series.get("status", ""),
            "network": networks[0]["name"] if networks else "",
            "year": year,
            "imdb_id": (series.get("external_ids") or {}).get("imdb_id") or "",
            "genres": [g["name"] for g in series.get("genres") or [] if g.get("name")],
            "rating": series.get("vote_average") or 0,
            "votes": series.get("vote_count") or 0,
            "_seasons": seasons,
            "language": self._language,
        }

    async def async_get_episodes(self, series_id: str) -> list[dict[str, Any]]:
        """Holt alle Episoden einer Serie (eine Anfrage pro Staffel)."""
        _, episodes = await self.async_get_series_with_episodes(series_id)
        return episodes

    async def async_get_series_with_episodes(
        self, series_id: str
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        """Holt Serien-Infos und alle Episoden mit einer einzigen /tv-Anfrage."""
        series = await self.async_get_series(series_id)
        episodes: list[dict[str, Any]] = []
        for season in series.get("_seasons", []):
            season_number = season["season_number"]
            if not season.get("episode_count"):
                continue
            try:
                season_data = await self._request(f"/tv/{series_id}/season/{season_number}")
            except TMDBError as err:
                _LOGGER.warning(
                    "Konnte Staffel %s von Serie %s nicht laden: %s", season_number, series_id, err
                )
                continue
            for ep in season_data.get("episodes", []):
                episodes.append(
                    {
                        "episode_id": str(ep.get("id")),
                        "season_number": season_number,
                        "episode_number": ep.get("episode_number", 0),
                        "name": ep.get("name") or f"Episode {ep.get('episode_number', '?')}",
                        "aired": ep.get("air_date") or "",
                        "rating": ep.get("vote_average") or 0,
                        "votes": ep.get("vote_count") or 0,
                        "runtime": ep.get("runtime") or 0,
                        "overview": ep.get("overview") or "",
                        "image": _image_url(ep.get("still_path"), TMDB_STILL_SIZE),
                    }
                )
        return series, episodes

    async def async_get_watch_providers(self, series_id: str, region: str) -> dict[str, Any]:
        """Holt die Streaming-Verfügbarkeit einer Serie für eine Region.

        TMDB liefert die Daten (von JustWatch) verschachtelt unter
        ``results.<region>``. Existiert die Region nicht in der Antwort
        (keine bekannten Angebote in diesem Land), werden leere Listen
        zurückgegeben statt eines Fehlers.
        """
        data = await self._request(f"/tv/{series_id}/watch/providers")
        region_data = (data.get("results") or {}).get(region, {})

        result: dict[str, Any] = {"link": region_data.get("link", "")}
        for category in PROVIDER_CATEGORIES:
            result[category] = [_map_provider(p) for p in region_data.get(category, [])]
        return result

    async def async_get_watch_provider_list(self, region: str) -> list[dict[str, Any]]:
        """Holt den kompletten JustWatch/TMDB-Anbieterkatalog für Serien in einer Region."""
        data = await self._request(
            "/watch/providers/tv", params={"watch_region": region}
        )
        return [_map_provider(item) for item in data.get("results", [])]

    async def async_get_watch_provider_regions(self) -> dict[str, str]:
        """Holt die Liste aller Regionen, für die TMDB Anbieterdaten kennt."""
        try:
            data = await self._request("/watch/providers/regions")
        except TMDBError as err:
            _LOGGER.warning("Konnte Regionenliste nicht laden, nutze Fallback: %s", err)
            return dict(FALLBACK_REGIONS)

        regions = {}
        for item in data.get("results", []):
            code = item.get("iso_3166_1")
            name = item.get("english_name") or item.get("native_name")
            if code and name:
                regions[code] = name
        return regions or dict(FALLBACK_REGIONS)
