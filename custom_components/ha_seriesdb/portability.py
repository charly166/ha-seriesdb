"""Export und Import der eigenen Daten (gesehene Episoden, Archiv, Personen-Tags).

Die Exportdatei enthält bewusst nur, was der Nutzer selbst erzeugt hat: welche
Serien verfolgt werden, was gesehen wurde, was archiviert ist und für wen eine
Serie vorgemerkt ist. Titel, Poster, Episodenlisten und Streaming-Daten werden
beim Import frisch von TMDB geholt (in der Sprache der Zielinstanz). Dadurch
bleibt die Datei klein, enthält keinen API-Key und veraltet nicht.

Der Import führt nur zusammen und löscht nie etwas.
"""
from __future__ import annotations

import asyncio
import json
import logging
import secrets
import time
from datetime import datetime, timezone
from http import HTTPStatus
from typing import Any

from aiohttp import web

from homeassistant.components.http import HomeAssistantView
from homeassistant.core import HomeAssistant
from homeassistant.helpers.dispatcher import async_dispatcher_send

from .api import TMDBError
from .util import title_sort_key
from .const import (
    CONF_PERSON_IDS,
    DOMAIN,
    REFRESH_CONCURRENCY,
    SIGNAL_SERIES_ADDED,
)

_LOGGER = logging.getLogger(__name__)

EXPORT_FORMAT = "ha_seriesdb_export"
EXPORT_VERSION = 1

# Der Download-Link wird im Einstellungsdialog erzeugt: ein Zufallswert, der nur
# kurz gilt. So liegt keine Datei öffentlich im www-Ordner.
TOKEN_LIFETIME_SECONDS = 300
_TOKENS_KEY = f"{DOMAIN}_export_tokens"


# -- Export ---------------------------------------------------------------


def build_export(store) -> dict[str, Any]:
    """Baut die Exportdatei aus dem aktuellen Speicher."""
    series_list = []
    for series_id, series in store.get_all_series().items():
        series_list.append(
            {
                "series_id": str(series_id),
                "name": series.get("name", ""),  # nur zur Lesbarkeit, wird beim Import ignoriert
                "added_at": series.get("added_at"),
                "archived": bool(series.get("archived", False)),
                "watched": dict(series.get("watched", {})),
                "persons": list(series.get("persons", [])),
            }
        )
    series_list.sort(key=lambda s: title_sort_key(s["name"]))
    return {
        "format": EXPORT_FORMAT,
        "version": EXPORT_VERSION,
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "series": series_list,
    }


def create_export_token(hass: HomeAssistant) -> str:
    """Erzeugt einen kurz gültigen Download-Token."""
    tokens: dict[str, float] = hass.data.setdefault(_TOKENS_KEY, {})
    now = time.monotonic()
    for token, expires in list(tokens.items()):
        if expires < now:
            tokens.pop(token, None)
    token = secrets.token_urlsafe(32)
    tokens[token] = now + TOKEN_LIFETIME_SECONDS
    return token


def _check_export_token(hass: HomeAssistant, token: str) -> bool:
    """Prüft, ob der Token existiert und noch nicht abgelaufen ist.

    Er wird bewusst nicht verbraucht: Ein abgebrochener oder doppelter Klick
    soll den Link nicht unbrauchbar machen. Er läuft nach fünf Minuten ab.
    """
    tokens: dict[str, float] = hass.data.get(_TOKENS_KEY, {})
    expires = tokens.get(token)
    return expires is not None and expires >= time.monotonic()


_DOWNLOAD_LABEL = {
    "de": "Exportdatei herunterladen",
    "en": "Download export file",
    "fr": "Télécharger le fichier d'export",
}


def build_download_link(hass: HomeAssistant, url: str) -> str:
    """HTML-Link, der sich in einem neuen Tab öffnet.

    Ein normaler Markdown-Link zu einer Adresse auf demselben Server wird von
    der Home-Assistant-Oberfläche als interne Seite behandelt und lädt nichts
    herunter. Das HTML steht bewusst nicht im Übersetzungstext (dort sind
    HTML-Tags unzulässig), sondern wird als Platzhalter eingesetzt.
    """
    label = _DOWNLOAD_LABEL.get((hass.config.language or "en").split("-")[0], _DOWNLOAD_LABEL["en"])
    return f'<a href="{url}" target="_blank" rel="noopener">{label}</a>'


class ExportView(HomeAssistantView):
    """Liefert die Exportdatei aus - nur mit einem gültigen, kurzlebigen Token."""

    url = f"/api/{DOMAIN}/export/{{token}}"
    name = f"api:{DOMAIN}:export"
    # Die Berechtigung (Administrator) wurde beim Erzeugen des Tokens im
    # Einstellungsdialog geprüft; der Token selbst ist die Zugangsberechtigung.
    requires_auth = False

    def __init__(self, hass: HomeAssistant) -> None:
        self._hass = hass

    async def get(self, request: web.Request, token: str) -> web.Response:
        if not _check_export_token(self._hass, token):
            return self.json_message("Link abgelaufen oder ungültig.", HTTPStatus.NOT_FOUND)
        entry_data = next(iter(self._hass.data.get(DOMAIN, {}).values()), None)
        if not isinstance(entry_data, dict) or "store" not in entry_data:
            return self.json_message("Integration nicht eingerichtet.", HTTPStatus.NOT_FOUND)
        payload = build_export(entry_data["store"])
        filename = f"ha-seriesdb-export-{datetime.now().date().isoformat()}.json"
        return web.Response(
            body=json.dumps(payload, ensure_ascii=False, indent=1).encode("utf-8"),
            content_type="application/json",
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"',
                "Cache-Control": "no-store",
            },
        )


# -- Import ---------------------------------------------------------------


def parse_export(raw: str) -> tuple[list[dict[str, Any]], int]:
    """Prüft eine Exportdatei. Liefert (Einträge, Zahl ungültiger Einträge).

    Wirft `ValueError`, wenn die Datei nicht aus diesem Export stammt.
    """
    try:
        data = json.loads(raw)
    except (ValueError, TypeError) as err:
        raise ValueError("kein gültiges JSON") from err
    if not isinstance(data, dict) or data.get("format") != EXPORT_FORMAT:
        raise ValueError("kein HA-SeriesDB-Export")
    version = data.get("version")
    if not isinstance(version, int) or version > EXPORT_VERSION:
        raise ValueError("nicht unterstützte Version")
    series = data.get("series")
    if not isinstance(series, list):
        raise ValueError("keine Serienliste")

    items: list[dict[str, Any]] = []
    invalid = 0
    seen: set[str] = set()
    for item in series:
        series_id = str(item.get("series_id", "")).strip() if isinstance(item, dict) else ""
        if not series_id.isdigit() or series_id in seen:
            invalid += 1
            continue
        seen.add(series_id)
        watched = item.get("watched")
        persons = item.get("persons")
        added_at = item.get("added_at")
        items.append(
            {
                "series_id": series_id,
                "added_at": added_at if isinstance(added_at, str) else None,
                "archived": bool(item.get("archived", False)),
                "watched": {
                    str(ep): ts if isinstance(ts, str) else None
                    for ep, ts in (watched.items() if isinstance(watched, dict) else [])
                },
                "persons": [p for p in persons if isinstance(p, str)]
                if isinstance(persons, list)
                else [],
            }
        )
    return items, invalid


def read_upload(hass: HomeAssistant, file_id: str) -> tuple[list[dict[str, Any]], int]:
    """Liest die hochgeladene Datei (blockierend, im Executor aufrufen)."""
    from homeassistant.components.file_upload import process_uploaded_file

    with process_uploaded_file(hass, file_id) as path:
        raw = path.read_text(encoding="utf-8")
    return parse_export(raw)


async def async_import_items(
    hass: HomeAssistant, entry, items: list[dict[str, Any]], invalid: int = 0
) -> dict[str, Any]:
    """Spielt die Einträge ein (Zusammenführen) und meldet das Ergebnis."""
    data = hass.data[DOMAIN][entry.entry_id]
    client, store, coordinator = data["client"], data["store"], data["coordinator"]
    allowed_persons = set(entry.options.get(CONF_PERSON_IDS, []))
    semaphore = asyncio.Semaphore(REFRESH_CONCURRENCY)
    result: dict[str, Any] = {
        "added": 0,
        "merged": 0,
        "episodes": 0,
        "persons_skipped": 0,
        "failed": [],
        "invalid": invalid,
    }
    new_ids: list[str] = []

    async def _one(item: dict[str, Any]) -> None:
        series_id = item["series_id"]
        async with semaphore:
            is_new = store.get_series(series_id) is None
            if is_new:
                try:
                    info, episodes = await client.async_get_series_with_episodes(series_id)
                except TMDBError as err:
                    _LOGGER.warning("Import: Serie %s nicht von TMDB geladen: %s", series_id, err)
                    result["failed"].append(series_id)
                    return
                await store.async_add_series(series_id, info, save=False)
                await store.async_update_episodes(series_id, episodes, save=False)
                await store.async_update_series_details(series_id, info, save=False)
        persons = [p for p in item["persons"] if p in allowed_persons]
        result["persons_skipped"] += len(item["persons"]) - len(persons)
        marked = store.merge_user_data(
            series_id,
            is_new=is_new,
            added_at=item["added_at"],
            archived=item["archived"],
            watched=item["watched"],
            persons=persons,
        )
        result["episodes"] += marked
        if is_new:
            result["added"] += 1
            new_ids.append(series_id)
        else:
            result["merged"] += 1

    await asyncio.gather(*(_one(item) for item in items))
    await store.async_save()
    for series_id in new_ids:
        async_dispatcher_send(hass, SIGNAL_SERIES_ADDED, series_id)
    # Streaming-Verfügbarkeit der neuen Serien nachladen
    await coordinator.async_refresh()
    _notify_result(hass, result)
    return result


_TEXTS = {
    "de": {
        "title": "HA SeriesDB: Import abgeschlossen",
        "added": "{n} Serien neu angelegt",
        "merged": "{n} vorhandene Serien ergänzt",
        "episodes": "{n} Episoden als gesehen übernommen",
        "persons": "{n} Personen-Tags übersprungen (Person ist hier nicht ausgewählt)",
        "failed": "{n} Serien konnten nicht von TMDB geladen werden (IDs: {ids})",
        "invalid": "{n} ungültige Einträge ignoriert",
    },
    "en": {
        "title": "HA SeriesDB: import finished",
        "added": "{n} shows added",
        "merged": "{n} existing shows updated",
        "episodes": "{n} episodes marked as watched",
        "persons": "{n} person tags skipped (person is not selected here)",
        "failed": "{n} shows could not be loaded from TMDB (IDs: {ids})",
        "invalid": "{n} invalid entries ignored",
    },
    "fr": {
        "title": "HA SeriesDB : import terminé",
        "added": "{n} séries ajoutées",
        "merged": "{n} séries existantes complétées",
        "episodes": "{n} épisodes marqués comme vus",
        "persons": "{n} étiquettes de personnes ignorées (personne non sélectionnée ici)",
        "failed": "{n} séries n'ont pas pu être chargées depuis TMDB (ID : {ids})",
        "invalid": "{n} entrées invalides ignorées",
    },
}


def _notify_result(hass: HomeAssistant, result: dict[str, Any]) -> None:
    from homeassistant.components import persistent_notification

    texts = _TEXTS.get((hass.config.language or "en").split("-")[0], _TEXTS["en"])
    lines = [
        texts["added"].format(n=result["added"]),
        texts["merged"].format(n=result["merged"]),
        texts["episodes"].format(n=result["episodes"]),
    ]
    if result["persons_skipped"]:
        lines.append(texts["persons"].format(n=result["persons_skipped"]))
    if result["failed"]:
        lines.append(
            texts["failed"].format(n=len(result["failed"]), ids=", ".join(result["failed"][:20]))
        )
    if result["invalid"]:
        lines.append(texts["invalid"].format(n=result["invalid"]))
    persistent_notification.async_create(
        hass,
        "\n".join(f"- {line}" for line in lines),
        title=texts["title"],
        notification_id=f"{DOMAIN}_import",
    )
