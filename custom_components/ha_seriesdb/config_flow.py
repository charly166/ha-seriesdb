"""Config-Flow: fragt den kostenlosen themoviedb.org API-Key ab und prüft ihn.

Enthält zusätzlich den Options-Flow für die Streaming-Region und die eigenen
vorkonfigurierten Anbieter. Diese beiden Werte sind bewusst Optionen
(`ConfigEntry.options`) statt Store-Daten, da es sich um Nutzerkonfiguration
handelt, nicht um Trackinginhalte - dafür gibt es mit dem Options-Flow eine
native Home-Assistant-UI ohne eigenen Code in der Lovelace-Karte.
"""
from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import TMDBAuthError, TMDBClient, TMDBError
from .portability import (
    build_download_link,
    create_export_token,
    read_upload,
    async_import_items,
)
from .const import (
    CONF_API_KEY,
    CONF_PERSON_IDS,
    CONF_PROVIDER_IDS,
    CONF_REGION,
    DEFAULT_REGION,
    DOMAIN,
    MAX_PERSONS,
)

_LOGGER = logging.getLogger(__name__)

STEP_USER_SCHEMA = vol.Schema({vol.Required(CONF_API_KEY): str})
TMDB_API_KEY_URL = "https://www.themoviedb.org/settings/api"


async def _validate(hass: HomeAssistant, api_key: str) -> None:
    session = async_get_clientsession(hass)
    client = TMDBClient(session, api_key)
    await client.async_test_connection()


class TMDBConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Einrichtungsassistent für HA SeriesDB."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None):
        errors: dict[str, str] = {}

        if user_input is not None:
            await self.async_set_unique_id(DOMAIN)
            self._abort_if_unique_id_configured()
            try:
                await _validate(self.hass, user_input[CONF_API_KEY])
            except TMDBAuthError:
                errors["base"] = "invalid_auth"
            except TMDBError:
                errors["base"] = "cannot_connect"
            else:
                return self.async_create_entry(
                    title="HA SeriesDB",
                    data=user_input,
                    options={CONF_REGION: DEFAULT_REGION, CONF_PROVIDER_IDS: [], CONF_PERSON_IDS: []},
                )

        return self.async_show_form(
            step_id="user",
            data_schema=STEP_USER_SCHEMA,
            errors=errors,
            description_placeholders={"url": TMDB_API_KEY_URL},
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]):
        """Wird von Home Assistant gestartet, wenn TMDB den API-Key ablehnt."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None):
        errors: dict[str, str] = {}

        if user_input is not None:
            try:
                await _validate(self.hass, user_input[CONF_API_KEY])
            except TMDBAuthError:
                errors["base"] = "invalid_auth"
            except TMDBError:
                errors["base"] = "cannot_connect"
            else:
                return self.async_update_reload_and_abort(
                    self._get_reauth_entry(), data_updates=user_input
                )

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=STEP_USER_SCHEMA,
            errors=errors,
            description_placeholders={"url": TMDB_API_KEY_URL},
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: config_entries.ConfigEntry) -> "TMDBOptionsFlow":
        return TMDBOptionsFlow()


class TMDBOptionsFlow(config_entries.OptionsFlow):
    """Erlaubt das nachträgliche Ändern von Region und eigenen Streaminganbietern.

    Bekannter, bewusst akzeptierter UX-Kompromiss: Ändert man Region *und*
    Anbieter im selben Absenden, basiert die zuvor angezeigte Anbieterliste
    noch auf der *alten* Region (die Anbieterliste wird nur beim Öffnen des
    Formulars geladen). Ein erneutes Öffnen des Dialogs zeigt dann die
    Anbieter der neuen Region. Ein zweistufiger Wizard würde das vermeiden,
    ist für diesen Anwendungsfall aber unnötig komplex.

    `self.config_entry` wird nicht mehr selbst gesetzt, sondern von Home
    Assistant automatisch bereitgestellt (seit Core 2024.12). Eine manuelle
    Zuweisung im `__init__` führt seit Core 2025.12 zu einer `AttributeError`
    (Property ohne Setter) und damit zu einem 500er beim Öffnen der
    Konfiguration.
    """

    async def async_step_init(self, user_input: dict[str, Any] | None = None):
        """Menü: Einstellungen, Export, Import."""
        return self.async_show_menu(
            step_id="init", menu_options=["settings", "export", "import_data"]
        )

    async def async_step_export(self, user_input: dict[str, Any] | None = None):
        """Zeigt einen kurzlebigen Download-Link für die Exportdatei."""
        if user_input is not None:
            # Nichts ändern, nur den Dialog schließen (kein Neuladen der Integration).
            return self.async_create_entry(title="", data=dict(self.config_entry.options))

        entry_data = self.hass.data.get(DOMAIN, {}).get(self.config_entry.entry_id)
        count = len(entry_data["store"].get_all_series()) if entry_data else 0
        token = create_export_token(self.hass)
        return self.async_show_form(
            step_id="export",
            data_schema=vol.Schema({}),
            description_placeholders={
                "link": build_download_link(self.hass, f"/api/{DOMAIN}/export/{token}"),
                "count": str(count),
            },
        )

    async def async_step_import_data(self, user_input: dict[str, Any] | None = None):
        """Nimmt eine Exportdatei entgegen und spielt sie im Hintergrund ein."""
        errors: dict[str, str] = {}

        if user_input is not None:
            try:
                items, invalid = await self.hass.async_add_executor_job(
                    read_upload, self.hass, user_input["file"]
                )
            except (ValueError, OSError, UnicodeDecodeError):
                errors["base"] = "invalid_file"
            else:
                # Der Abgleich mit TMDB dauert bei vielen Serien, daher im
                # Hintergrund; das Ergebnis kommt als Benachrichtigung.
                self.config_entry.async_create_background_task(
                    self.hass,
                    async_import_items(self.hass, self.config_entry, items, invalid),
                    f"{DOMAIN}_import",
                )
                return self.async_create_entry(title="", data=dict(self.config_entry.options))

        return self.async_show_form(
            step_id="import_data",
            data_schema=vol.Schema(
                {
                    vol.Required("file"): selector.FileSelector(
                        selector.FileSelectorConfig(accept=".json,application/json")
                    )
                }
            ),
            errors=errors,
        )

    async def async_step_settings(self, user_input: dict[str, Any] | None = None):
        errors: dict[str, str] = {}

        if user_input is not None:
            data = dict(user_input)
            data[CONF_PROVIDER_IDS] = [int(p) for p in data.get(CONF_PROVIDER_IDS, [])]
            data.setdefault(CONF_PERSON_IDS, [])
            if len(data[CONF_PERSON_IDS]) > MAX_PERSONS:
                errors["base"] = "too_many_persons"
            else:
                return self.async_create_entry(title="", data=data)

        current_region = self.config_entry.options.get(CONF_REGION, DEFAULT_REGION)
        current_provider_ids = self.config_entry.options.get(CONF_PROVIDER_IDS, [])
        current_person_ids = self.config_entry.options.get(CONF_PERSON_IDS, [])

        session = async_get_clientsession(self.hass)
        client = TMDBClient(session, self.config_entry.data[CONF_API_KEY])

        try:
            regions = await client.async_get_watch_provider_regions()
        except TMDBError as err:
            _LOGGER.warning("Konnte Regionenliste nicht laden: %s", err)
            regions = {current_region: current_region}
            errors["base"] = "cannot_connect"

        try:
            providers = await client.async_get_watch_provider_list(current_region)
        except TMDBError as err:
            _LOGGER.warning("Konnte Anbieterliste nicht laden: %s", err)
            providers = []
            errors["base"] = "cannot_connect"

        provider_names = {
            str(p["provider_id"]): p["provider_name"] for p in providers if p.get("provider_id")
        }
        # Bereits ausgewählte Anbieter immer anzeigen, auch falls sie aus der
        # gerade geladenen Liste herausgefallen sind (z.B. nach Regionswechsel).
        for provider_id in current_provider_ids:
            provider_names.setdefault(str(provider_id), str(provider_id))

        provider_options = sorted(
            (
                selector.SelectOptionDict(value=provider_id, label=name)
                for provider_id, name in provider_names.items()
            ),
            key=lambda option: option["label"].casefold(),
        )

        schema = vol.Schema(
            {
                vol.Required(CONF_REGION, default=current_region): vol.In(regions),
                vol.Optional(
                    CONF_PROVIDER_IDS,
                    default=[str(p) for p in current_provider_ids],
                ): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=provider_options,
                        multiple=True,
                        mode=selector.SelectSelectorMode.DROPDOWN,
                    )
                ),
                vol.Optional(
                    CONF_PERSON_IDS, default=current_person_ids
                ): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain="person", multiple=True)
                ),
            }
        )

        return self.async_show_form(step_id="settings", data_schema=schema, errors=errors)
