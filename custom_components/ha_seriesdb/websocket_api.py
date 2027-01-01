"""WebSocket-Befehle, über die die Lovelace-Karte mit der Integration spricht.

Suche geht direkt gegen themoviedb.org, alles andere (Watchlist, Sehstatus)
läuft über den lokalen Store – damit ist die Karte auch ohne Internet
nutzbar, solange man keine neue Serie hinzufügen möchte.
"""
from __future__ import annotations

import logging
import time

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .api import TMDBError
from .util import title_sort_key
from .const import (
    CONF_PERSON_IDS,
    CONF_PROVIDER_IDS,
    CONF_REGION,
    DEFAULT_REGION,
    DOMAIN,
    STREAMING_CACHE_SECONDS,
)

_LOGGER = logging.getLogger(__name__)


def _get_entry_data(hass: HomeAssistant) -> dict | None:
    domain_data = hass.data.get(DOMAIN, {})
    if not domain_data:
        return None
    # Es wird von genau einer konfigurierten Instanz ausgegangen (Standardfall).
    return next(iter(domain_data.values()))


def _configured_provider_ids(entry_data: dict) -> set[int]:
    entry = entry_data.get("entry")
    if entry is None:
        return set()
    return set(entry.options.get(CONF_PROVIDER_IDS, []))


def _configured_persons(hass: HomeAssistant, entry_data: dict) -> list[dict]:
    """Die im Options-Flow gewählten Personen mit Name und Foto (nur wenn vorhanden)."""
    entry = entry_data.get("entry")
    if entry is None:
        return []
    persons = []
    for entity_id in entry.options.get(CONF_PERSON_IDS, []):
        state = hass.states.get(entity_id)
        if state is None:
            continue
        persons.append(
            {
                "entity_id": entity_id,
                "name": state.attributes.get("friendly_name") or entity_id,
                "picture": state.attributes.get("entity_picture"),
            }
        )
    return persons


def _available_on(series: dict, provider_ids: set[int]) -> list[str]:
    if not provider_ids:
        return []
    providers = series.get("watch_providers") or {}
    return [
        p["provider_name"]
        for p in providers.get("flatrate", [])
        if p.get("provider_id") in provider_ids
    ]


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/search", vol.Required("query"): str})
@websocket_api.async_response
async def ws_search(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    entry_data = _get_entry_data(hass)
    if entry_data is None:
        connection.send_error(msg["id"], "not_configured", "Integration ist nicht eingerichtet.")
        return
    try:
        results = await entry_data["client"].async_search_series(msg["query"])
    except TMDBError as err:
        connection.send_error(msg["id"], "tmdb_error", str(err))
        return
    tracked_ids = set(entry_data["store"].get_all_series().keys())
    for item in results:
        item["tracked"] = item["series_id"] in tracked_ids
    connection.send_result(msg["id"], {"results": results})


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/preview_series", vol.Required("series_id"): str}
)
@websocket_api.async_response
async def ws_preview_series(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict
) -> None:
    """Liefert Details einer (noch nicht verfolgten) Serie für die Vorschau in der Suche.

    Nichts wird gespeichert: Die Daten kommen direkt von TMDB, damit man eine
    Serie anhand von Beschreibung, Bewertung, Genres und Streaming-Angebot
    erkennen kann, bevor man sie hinzufügt.
    """
    entry_data = _get_entry_data(hass)
    if entry_data is None:
        connection.send_error(msg["id"], "not_configured", "Integration ist nicht eingerichtet.")
        return
    client = entry_data["client"]
    series_id = msg["series_id"]
    try:
        info = await client.async_get_series(series_id)
    except TMDBError as err:
        connection.send_error(msg["id"], "tmdb_error", str(err))
        return
    region = entry_data["coordinator"].region
    try:
        providers = await client.async_get_watch_providers(series_id, region)
        providers["region"] = region
    except TMDBError as err:
        # Das Streaming-Angebot ist eine Zusatzinfo: ohne sie wird die Vorschau trotzdem gezeigt.
        _LOGGER.debug("Vorschau: Streaming-Angebot für %s nicht geladen: %s", series_id, err)
        providers = {"region": region}
    connection.send_result(
        msg["id"],
        {
            "series_id": info["series_id"],
            "name": info["name"],
            "overview": info["overview"],
            "image": info["image"],
            "status": info["status"],
            "network": info["network"],
            "year": info["year"],
            "imdb_id": info["imdb_id"],
            "genres": info["genres"],
            "rating": info["rating"],
            "votes": info["votes"],
            "watch_providers": providers,
        },
    )


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/discover_streaming", vol.Required("provider_id"): int}
)
@websocket_api.async_response
async def ws_discover_streaming(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict
) -> None:
    """Neueste Serien bei einem der konfigurierten Streamingdienste (Region aus den Optionen)."""
    entry_data = _get_entry_data(hass)
    if entry_data is None:
        connection.send_error(msg["id"], "not_configured", "Integration ist nicht eingerichtet.")
        return
    provider_id = msg["provider_id"]
    # Nur die in den Optionen gewählten Dienste sind erlaubt (kein freier TMDB-Zugriff).
    if provider_id not in _configured_provider_ids(entry_data):
        connection.send_error(msg["id"], "invalid_provider", "Streamingdienst ist nicht konfiguriert.")
        return
    client = entry_data["client"]
    region = entry_data["coordinator"].region
    cache = entry_data.setdefault("streaming_cache", {})
    cache_key = (region, client.language, provider_id)
    cached = cache.get(cache_key)
    if cached is not None and time.monotonic() - cached[0] < STREAMING_CACHE_SECONDS:
        results = cached[1]
    else:
        try:
            results = await client.async_discover_streaming(region, provider_id)
        except TMDBError as err:
            connection.send_error(msg["id"], "tmdb_error", str(err))
            return
        cache[cache_key] = (time.monotonic(), results)

    tracked_ids = set(entry_data["store"].get_all_series().keys())
    connection.send_result(
        msg["id"],
        {
            "region": region,
            "results": [{**item, "tracked": item["series_id"] in tracked_ids} for item in results],
        },
    )


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/list_tracked"})
@websocket_api.async_response
async def ws_list_tracked(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    entry_data = _get_entry_data(hass)
    if entry_data is None:
        connection.send_result(msg["id"], {"series": []})
        return
    store = entry_data["store"]
    provider_ids = _configured_provider_ids(entry_data)
    today = dt_util.now().date().isoformat()
    series_list = []
    for series_id, series in store.get_all_series().items():
        progress = store.get_progress(series_id)
        watched_ids = series.get("watched", {})
        # Offen = bereits ausgestrahlt, aber noch nicht gesehen. Angekündigte
        # Folgen in der Zukunft (oder ohne Datum) zählen bewusst nicht mit.
        open_episodes = sum(
            1
            for ep in series.get("episodes", {}).values()
            if ep.get("aired") and ep["aired"] <= today and ep["episode_id"] not in watched_ids
        )
        series_list.append(
            {
                "series_id": series_id,
                "name": series.get("name"),
                "overview": series.get("overview"),
                "image": series.get("image"),
                "status": series.get("status"),
                "network": series.get("network"),
                "persons": series.get("persons", []),
                "total_episodes": progress["total"],
                "watched_episodes": progress["watched"],
                "open_episodes": open_episodes,
                "archived": series.get("archived", False),
                "available_on": _available_on(series, provider_ids),
                "rating": series.get("rating", 0),
                "votes": series.get("votes", 0),
            }
        )
    series_list.sort(key=lambda s: title_sort_key(s["name"]))
    connection.send_result(msg["id"], {"series": series_list})


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/get_series", vol.Required("series_id"): str}
)
@websocket_api.async_response
async def ws_get_series(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    entry_data = _get_entry_data(hass)
    if entry_data is None:
        connection.send_error(msg["id"], "not_configured", "Integration ist nicht eingerichtet.")
        return
    store = entry_data["store"]
    series = store.get_series(msg["series_id"])
    if series is None:
        connection.send_error(msg["id"], "not_found", "Serie wird nicht verfolgt.")
        return
    episodes = sorted(
        series.get("episodes", {}).values(),
        key=lambda ep: (ep.get("season_number", 0), ep.get("episode_number", 0)),
    )
    watched = series.get("watched", {})
    for ep in episodes:
        ep["watched"] = ep["episode_id"] in watched
    provider_ids = _configured_provider_ids(entry_data)
    connection.send_result(
        msg["id"],
        {
            "series_id": series["series_id"],
            "name": series.get("name"),
            "overview": series.get("overview"),
            "image": series.get("image"),
            "status": series.get("status"),
            "network": series.get("network"),
            "year": series.get("year", ""),
            "imdb_id": series.get("imdb_id", ""),
            "genres": series.get("genres", []),
            "rating": series.get("rating", 0),
            "votes": series.get("votes", 0),
            "seasons_info": series.get("seasons_info", {}),
            "episodes": episodes,
            "archived": series.get("archived", False),
            "persons": series.get("persons", []),
            "watch_providers": series.get("watch_providers"),
            "available_on": _available_on(series, provider_ids),
        },
    )


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/toggle_episode",
        vol.Required("series_id"): str,
        vol.Required("episode_id"): str,
        vol.Required("watched"): bool,
    }
)
@websocket_api.async_response
async def ws_toggle_episode(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    entry_data = _get_entry_data(hass)
    if entry_data is None:
        connection.send_error(msg["id"], "not_configured", "Integration ist nicht eingerichtet.")
        return
    await entry_data["store"].async_set_episode_watched(
        msg["series_id"], msg["episode_id"], msg["watched"]
    )
    connection.send_result(msg["id"], {"ok": True})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/mark_watched_up_to",
        vol.Required("series_id"): str,
        vol.Required("episode_id"): str,
    }
)
@websocket_api.async_response
async def ws_mark_watched_up_to(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    entry_data = _get_entry_data(hass)
    if entry_data is None:
        connection.send_error(msg["id"], "not_configured", "Integration ist nicht eingerichtet.")
        return
    await entry_data["store"].async_mark_watched_up_to(msg["series_id"], msg["episode_id"])
    connection.send_result(msg["id"], {"ok": True})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/toggle_season",
        vol.Required("series_id"): str,
        vol.Required("season_number"): int,
        vol.Required("watched"): bool,
    }
)
@websocket_api.async_response
async def ws_toggle_season(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    entry_data = _get_entry_data(hass)
    if entry_data is None:
        connection.send_error(msg["id"], "not_configured", "Integration ist nicht eingerichtet.")
        return
    await entry_data["store"].async_set_season_watched(
        msg["series_id"], msg["season_number"], msg["watched"]
    )
    connection.send_result(msg["id"], {"ok": True})


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/get_watch_providers", vol.Required("series_id"): str}
)
@websocket_api.async_response
async def ws_get_watch_providers(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict
) -> None:
    """Frischt die Watch-Provider-Daten für eine Serie gezielt auf.

    Wird von der Karte beim Öffnen der Detailansicht gerufen, damit die
    Anzeige nicht bis zu UPDATE_INTERVAL_HOURS lang veraltet ist.
    """
    entry_data = _get_entry_data(hass)
    if entry_data is None:
        connection.send_error(msg["id"], "not_configured", "Integration ist nicht eingerichtet.")
        return
    series_id = msg["series_id"]
    if not entry_data["store"].is_tracked(series_id):
        connection.send_error(msg["id"], "not_found", "Serie wird nicht verfolgt.")
        return
    try:
        await entry_data["coordinator"].async_refresh_watch_providers(series_id)
    except Exception as err:  # noqa: BLE001 - UpdateFailed o.ä., als tmdb_error melden
        connection.send_error(msg["id"], "tmdb_error", str(err))
        return
    series = entry_data["store"].get_series(series_id)
    connection.send_result(msg["id"], series.get("watch_providers") or {})


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/get_settings"})
@websocket_api.async_response
async def ws_get_settings(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Liefert Region + eigene Streaming-Anbieter, damit die Karte weiß, was
    'meine Anbieter' sind (die Karte hat keinen sanktionierten Zugriff auf
    ConfigEntry.options). Rein lesend - Änderungen laufen ausschließlich über
    die native Options-Flow-UI.
    """
    entry_data = _get_entry_data(hass)
    if entry_data is None:
        connection.send_result(msg["id"], {"region": DEFAULT_REGION, "providers": [], "persons": []})
        return
    entry = entry_data["entry"]
    region = entry.options.get(CONF_REGION, DEFAULT_REGION)
    provider_ids = set(entry.options.get(CONF_PROVIDER_IDS, []))

    providers: list[dict] = []
    if provider_ids:
        try:
            all_providers = await entry_data["client"].async_get_watch_provider_list(region)
        except TMDBError as err:
            _LOGGER.warning("Konnte Anbieterliste für Einstellungen nicht laden: %s", err)
            all_providers = []
        by_id = {p["provider_id"]: p for p in all_providers}
        for provider_id in provider_ids:
            providers.append(
                by_id.get(
                    provider_id,
                    {"provider_id": provider_id, "provider_name": str(provider_id), "logo_path": ""},
                )
            )

    connection.send_result(
        msg["id"],
        {"region": region, "providers": providers, "persons": _configured_persons(hass, entry_data)},
    )


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/add_series", vol.Required("series_id"): str}
)
@websocket_api.async_response
async def ws_add_series(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    from homeassistant.helpers.dispatcher import async_dispatcher_send
    from .const import SIGNAL_SERIES_ADDED

    entry_data = _get_entry_data(hass)
    if entry_data is None:
        connection.send_error(msg["id"], "not_configured", "Integration ist nicht eingerichtet.")
        return
    series_id = msg["series_id"]
    try:
        info, episodes = await entry_data["client"].async_get_series_with_episodes(series_id)
    except TMDBError as err:
        connection.send_error(msg["id"], "tmdb_error", str(err))
        return
    await entry_data["store"].async_add_series(series_id, info)
    await entry_data["store"].async_update_episodes(series_id, episodes)
    try:
        await entry_data["coordinator"].async_refresh_watch_providers(series_id)
    except Exception as err:  # noqa: BLE001
        _LOGGER.warning("Konnte Streaming-Verfügbarkeit für %s nicht laden: %s", series_id, err)
    async_dispatcher_send(hass, SIGNAL_SERIES_ADDED, series_id)
    connection.send_result(msg["id"], {"ok": True})


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/remove_series", vol.Required("series_id"): str}
)
@websocket_api.async_response
async def ws_remove_series(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    from homeassistant.helpers.dispatcher import async_dispatcher_send
    from .const import SIGNAL_SERIES_REMOVED

    entry_data = _get_entry_data(hass)
    if entry_data is None:
        connection.send_error(msg["id"], "not_configured", "Integration ist nicht eingerichtet.")
        return
    series_id = msg["series_id"]
    await entry_data["store"].async_remove_series(series_id)
    async_dispatcher_send(hass, SIGNAL_SERIES_REMOVED, series_id)
    connection.send_result(msg["id"], {"ok": True})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/set_archived",
        vol.Required("series_id"): str,
        vol.Required("archived"): bool,
    }
)
@websocket_api.async_response
async def ws_set_archived(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    entry_data = _get_entry_data(hass)
    if entry_data is None:
        connection.send_error(msg["id"], "not_configured", "Integration ist nicht eingerichtet.")
        return
    await entry_data["store"].async_set_archived(msg["series_id"], msg["archived"])
    connection.send_result(msg["id"], {"ok": True})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/set_persons",
        vol.Required("series_id"): str,
        vol.Required("persons"): [str],
    }
)
@websocket_api.async_response
async def ws_set_persons(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    entry_data = _get_entry_data(hass)
    if entry_data is None:
        connection.send_error(msg["id"], "not_configured", "Integration ist nicht eingerichtet.")
        return
    store = entry_data["store"]
    if not store.is_tracked(msg["series_id"]):
        connection.send_error(msg["id"], "not_found", "Serie wird nicht verfolgt.")
        return
    allowed = {p["entity_id"] for p in _configured_persons(hass, entry_data)}
    persons = [p for p in msg["persons"] if p in allowed]
    await store.async_set_persons(msg["series_id"], persons)
    entry_data["coordinator"].async_update_listeners()
    connection.send_result(msg["id"], {"persons": store.get_series(msg["series_id"])["persons"]})


def async_register_commands(hass: HomeAssistant) -> None:
    """Registriert alle WebSocket-Befehle (nur einmal global nötig)."""
    websocket_api.async_register_command(hass, ws_search)
    websocket_api.async_register_command(hass, ws_discover_streaming)
    websocket_api.async_register_command(hass, ws_preview_series)
    websocket_api.async_register_command(hass, ws_list_tracked)
    websocket_api.async_register_command(hass, ws_get_series)
    websocket_api.async_register_command(hass, ws_toggle_episode)
    websocket_api.async_register_command(hass, ws_mark_watched_up_to)
    websocket_api.async_register_command(hass, ws_toggle_season)
    websocket_api.async_register_command(hass, ws_get_watch_providers)
    websocket_api.async_register_command(hass, ws_get_settings)
    websocket_api.async_register_command(hass, ws_add_series)
    websocket_api.async_register_command(hass, ws_remove_series)
    websocket_api.async_register_command(hass, ws_set_archived)
    websocket_api.async_register_command(hass, ws_set_persons)
