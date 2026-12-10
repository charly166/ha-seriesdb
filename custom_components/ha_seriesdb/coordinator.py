"""DataUpdateCoordinator, der die Episodenlisten der verfolgten Serien aktuell hält."""
from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from datetime import timedelta
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import TMDBClient, TMDBError
from .const import DOMAIN, REFRESH_CONCURRENCY, UPDATE_INTERVAL_HOURS
from .events import Snapshot, detect_events, take_snapshot
from .store import TMDBStore

_LOGGER = logging.getLogger(__name__)


class TMDBCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Holt regelmäßig neue Episoden und Streaming-Verfügbarkeit nach."""

    def __init__(
        self,
        hass: HomeAssistant,
        client: TMDBClient,
        store: TMDBStore,
        region: str,
        provider_ids: Callable[[], set[int]] | None = None,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(hours=UPDATE_INTERVAL_HOURS),
        )
        self.client = client
        self.store = store
        self.region = region
        # Die eigenen Streaming-Anbieter (aus den Optionen) für das Ereignis "verfügbar"
        self._provider_ids = provider_ids or (lambda: set())
        self._refresh_lock = asyncio.Lock()

    def _snapshot(self, series_id: str) -> Snapshot | None:
        return take_snapshot(self.store.get_series(series_id), self._provider_ids())

    def _fire_events(self, series_id: str, before: Snapshot | None) -> None:
        """Meldet Änderungen seit `before` als Ereignisse (siehe events.py)."""
        series = self.store.get_series(series_id)
        if series is None:
            return
        today = dt_util.now().date().isoformat()
        events = detect_events(before, series, self._provider_ids(), today)
        if not events:
            return
        entity_id = er.async_get(self.hass).async_get_entity_id(
            "sensor", DOMAIN, f"{DOMAIN}_{series_id}"
        )
        for event_type, data in events:
            self.hass.bus.async_fire(
                event_type,
                {
                    "series_id": series_id,
                    "name": series.get("name"),
                    "entity_id": entity_id,
                    "archived": series.get("archived", False),
                    "persons": series.get("persons", []),
                    **data,
                },
            )

    async def _async_update_data(self) -> dict[str, Any]:
        # Ein Abgleich zur Zeit: Der erste läuft nach dem Start im Hintergrund,
        # ein manuell angestoßener soll nicht parallel dieselbe Arbeit machen.
        async with self._refresh_lock:
            return await self._async_refresh_all()

    async def _async_refresh_all(self) -> dict[str, Any]:
        semaphore = asyncio.Semaphore(REFRESH_CONCURRENCY)
        summary: dict[str, Any] = {}

        async def _meta(series_id: str) -> None:
            async with semaphore:
                try:
                    info = await self.client.async_get_series(series_id)
                    await self.store.async_add_series(series_id, info, save=False)
                except TMDBError as err:
                    _LOGGER.warning(
                        "Konnte Seriendaten für %s nicht in der neuen Sprache laden: %s",
                        series_id,
                        err,
                    )

        async def _series(series_id: str, with_providers: bool) -> None:
            async with semaphore:
                before = self._snapshot(series_id)
                try:
                    info, episodes = await self.client.async_get_series_with_episodes(series_id)
                except TMDBError as err:
                    _LOGGER.warning(
                        "Konnte Episoden für Serie %s nicht aktualisieren: %s", series_id, err
                    )
                else:
                    await self.store.async_update_episodes(series_id, episodes, save=False)
                    await self.store.async_update_series_details(series_id, info, save=False)
                    if self.store.get_series(series_id) is not None:
                        summary[series_id] = self.store.get_progress(series_id)
                if with_providers:
                    try:
                        providers = await self.client.async_get_watch_providers(
                            series_id, self.region
                        )
                        providers["region"] = self.region
                        await self.store.async_update_watch_providers(
                            series_id, providers, save=False
                        )
                    except TMDBError as err:
                        _LOGGER.warning(
                            "Konnte Streaming-Verfügbarkeit für Serie %s nicht aktualisieren: %s",
                            series_id,
                            err,
                        )
                self._fire_events(series_id, before)

        try:
            # Wechselt die Home-Assistant-Sprache, werden Titel/Beschreibungen/Poster
            # einmalig in der neuen Sprache nachgeladen (auch für archivierte Serien).
            # Episodennamen kommen ohnehin mit dem normalen Episoden-Refresh unten.
            await asyncio.gather(
                *(_meta(i) for i in self.store.get_ids_needing_meta_refresh(self.client.language))
            )

            # Streaming-Verfügbarkeit nur für nicht-archivierte Serien nachladen -
            # abgeschlossene (archivierte) Serien gelten als "fertig" und werden
            # bewusst nicht mehr aktualisiert.
            tracked = set(self.store.get_tracked_ids())
            await asyncio.gather(
                *(_series(i, i in tracked) for i in list(self.store.get_all_series()))
            )
        finally:
            # Alles auf einmal schreiben statt nach jeder einzelnen Serie.
            await self.store.async_save()
        return summary

    async def async_refresh_series(self, series_id: str) -> None:
        """Aktualisiert gezielt nur eine einzelne Serie (z.B. direkt nach dem Hinzufügen)."""
        before = self._snapshot(series_id)
        try:
            info, episodes = await self.client.async_get_series_with_episodes(series_id)
        except TMDBError as err:
            raise UpdateFailed(str(err)) from err
        await self.store.async_update_episodes(series_id, episodes)
        await self.store.async_update_series_details(series_id, info)
        self._fire_events(series_id, before)
        await self.store.async_save()

    async def async_refresh_watch_providers(self, series_id: str) -> None:
        """Aktualisiert gezielt die Streaming-Verfügbarkeit einer einzelnen Serie."""
        before = self._snapshot(series_id)
        try:
            providers = await self.client.async_get_watch_providers(series_id, self.region)
        except TMDBError as err:
            raise UpdateFailed(str(err)) from err
        providers["region"] = self.region
        await self.store.async_update_watch_providers(series_id, providers)
        self._fire_events(series_id, before)
        await self.store.async_save()
