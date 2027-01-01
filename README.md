# HA SeriesDB – Home Assistant Custom Integration

<p align="center">
  <img src="docs/logo.png" alt="HA SeriesDB Logo" width="360">
</p>

<p align="center">
  <a href="https://github.com/hacs/integration"><img src="https://img.shields.io/badge/HACS-Custom-41BDF5.svg" alt="hacs_badge"></a>
  <a href="https://github.com/charly166/ha-seriesdb/releases"><img src="https://img.shields.io/github/v/release/charly166/ha-seriesdb" alt="GitHub Release"></a>
  <a href="https://github.com/charly166/ha-seriesdb/blob/main/LICENSE"><img src="https://img.shields.io/github/license/charly166/ha-seriesdb" alt="License"></a>
</p>

[Deutsche Version / German version](README.de.md)

---

A Home Assistant custom integration with its own Lovelace card (GUI) for
tracking TV shows: search for a series via the free **themoviedb.org (TMDB)
API**, add it to your watchlist, and check off episodes as you watch them.
For every show on your watchlist, the card shows which streaming service
currently offers it (subscription, rent, buy, or free with ads), based on
TMDB's JustWatch-sourced watch-provider data.

This is a sibling project to [HA MoviesDB](https://github.com/charly166/ha-moviesdb),
built on the same architecture, but for movies instead of TV shows.

<p align="center">
  <img src="docs/screenshot.png" alt="HA SeriesDB card showing the watchlist with poster grid and watch progress" width="420">
</p>

## Features

- Search themoviedb.org and add shows to your watchlist
- "My Shows" overview with poster, watch progress (X / Y episodes), and show
  status (Returning / Ended / Canceled / ...)
- Per-show detail view: collapsible seasons, check off individual episodes,
  or mark a whole season watched with one click. Checking an episode also
  marks every earlier episode as watched automatically. Fully-watched
  seasons collapse automatically when you open a show.
- **Archive**: move a show to a separate "Archive" tab once you're done with
  it (e.g. fully watched and the show has ended)
- **Where to watch**: shows which streaming providers currently offer the
  show (subscription/flatrate, rent, buy, free with ads), grouped by type,
  with your own configured providers highlighted
- **Configurable region and own streaming providers**: choose your country
  (streaming availability is region-specific) and the services you actually
  subscribe to under Settings → Devices & Services → HA SeriesDB → Configure
- **Tag shows for people**: choose up to 4 Home Assistant persons in the
  options; their avatars then appear on every poster (grey = not tagged,
  colored = tagged, click to toggle) and can be used to filter the lists.
  Shown only when more than one person is selected. Exposed as the `persons`
  sensor attribute
- **Columns**: small switch (Auto, 1, 2, 3) above the lists, remembered per
  browser. 1 column is a list view with poster and description; clicking the
  poster there opens it full size. The card option `columns` sets the default
- **Poster size**: card option `poster_size` (`small`, `medium`, `large`) for
  the thumbnails in the lists. The detail view shows a larger poster; click it
  to open it full size
- Card width **and height** are resizable by dragging in modern "Sections"
  dashboards, filling exactly the assigned grid cell
- Own icon/logo under Settings → Devices & Services (Home Assistant 2026.3+)
- Card UI in **English, German and French**, following the language of the logged-in
  Home Assistant user (other languages fall back to English)
- A sensor entity per tracked show (watch progress, next unwatched episode,
  and `available_on` list of your own providers currently streaming it) for
  use in automations, e.g. "notify me when a show becomes available on
  Netflix"
- **Events for automations**: `ha_seriesdb_new_episode`,
  `ha_seriesdb_new_season`, `ha_seriesdb_canceled` and `ha_seriesdb_available`
  fire for *any* tracked show, so one automation covers all of them, without
  hard-coding a show (see [Automations for all shows](#automations-for-all-shows-events))
- Services for automations: `add_series`, `remove_series`,
  `mark_episode_watched`, `mark_episode_unwatched`, `mark_watched_up_to`,
  `mark_season_watched`, `set_archived`, `set_persons`, `refresh`,
  `refresh_watch_providers`
- All data (watchlist, watched status, archive) is stored locally in Home
  Assistant (`.storage/ha_seriesdb_data`) – no cloud account needed beyond
  the free TMDB API key

## Legal: TMDB & JustWatch Attribution, License

This integration uses the free TMDB API. Its terms of use require a visible
attribution notice with logo. The card already displays the required text
notice automatically as a small footer – **you only need to add the actual
TMDB logo file once**, since TMDB does not permit automated redistribution
of it:

1. Download one of the approved logos from
   https://www.themoviedb.org/about/logos-attribution (SVG or PNG, e.g. the
   short square variant).
2. Save it unmodified (don't change color/aspect ratio) as `tmdb-logo.svg`
   (or `tmdb-logo.png`) in your Home Assistant `www` folder, inside a
   `ha_seriesdb` subfolder (create it if needed; if the `www` folder did not
   exist before, restart Home Assistant once):
   ```
   <config>/www/ha_seriesdb/tmdb-logo.svg
   ```
   This location is outside `custom_components`, so it survives HACS
   updates. (Older installs that stored the file in
   `custom_components/ha_seriesdb/www/` keep working, but HACS removes that
   copy on every update – please move it.)
3. Reload the browser – until the file exists, the card simply hides the
   logo placeholder and keeps showing the required text.

Watch-provider (streaming availability) data is sourced from **JustWatch**
and delivered through TMDB's `/watch/providers` API, which has its own,
separate attribution requirement (a visible link back to TMDB/JustWatch,
already included in the show detail view's "Where to watch" section). This
is not legal advice – please double-check the current wording at
https://developer.themoviedb.org/docs/watch-providers-attribution-requirement
and https://www.themoviedb.org/api-terms-of-use yourself before publishing.

The code itself is licensed under the [MIT License](LICENSE) and may be
freely redistributed, modified, and published. The "HA SeriesDB" logo shown
in the card header is separate artwork provided by the project author.

This is not legal advice, just a summary of TMDB's publicly available terms
of use (https://www.themoviedb.org/api-terms-of-use) at the time of writing.
Please double-check the current version yourself before publishing.

## Installation

### Via HACS (recommended)

1. In Home Assistant, open **HACS**
2. Click the three-dot menu (top right) → **Custom repositories**
3. Add `https://github.com/charly166/ha-seriesdb` as repository type
   **Integration**
4. Search for **"HA SeriesDB"** in HACS and download it
5. Restart Home Assistant

### Manual

1. Copy the `custom_components/ha_seriesdb` folder into your Home Assistant
   configuration's `custom_components` directory, e.g. via Samba/SSH to:
   ```
   <config>/custom_components/ha_seriesdb/
   ```
2. Restart Home Assistant

## 1. Get a free TMDB API key

1. Create a free account at https://www.themoviedb.org if you don't have one
   yet.
2. Under **Profile → Settings → API** (or directly
   https://www.themoviedb.org/settings/api) request an API key. TMDB will
   ask about the intended use – "Developer" / personal use is fine.
3. Copy the displayed **"API Key (v3 auth)"** (not the "API Read Access
   Token" – that one is not used by this integration).

TMDB's free tier allows generous rate limits for personal use (roughly ~40
requests per 10 seconds), which is more than enough for this integration.

## 2. Set up the integration

**Settings → Devices & Services → Add Integration** → search for "HA
SeriesDB" → enter your API key.

## 3. Configure your region and streaming providers

**Settings → Devices & Services → HA SeriesDB → Configure** lets you choose:

- **Region**: the country used for streaming-availability lookups (defaults
  to Germany). Streaming catalogs differ by country, so pick the region you
  actually watch from.
- **My streaming providers**: which services you're actually subscribed to
  (Netflix, Disney+, Prime Video, ...), picked from TMDB's live, up-to-date
  provider list for your chosen region. These are highlighted in the show
  detail view and drive the `available_on` sensor attribute.
- **People**: up to 4 Home Assistant persons that shows can be tagged for
  (e.g. two people sharing one watchlist). With more than one person
  selected, their avatars appear on the posters and in the detail view;
  click an avatar to tag or untag a show, and use the avatar row above the
  list to show only one person's shows.

Changing the region takes full effect the next time you reopen this dialog
(the provider list shown while you're still on the form reflects the region
that was active when you opened it).

## 4. The card registers itself automatically

The card registers itself as a Lovelace dashboard resource on setup – the
same way the manual "Settings → Dashboards → Resources" UI action would, by
writing into the exact same storage collection. No manual step needed for
dashboards in the default storage mode. Just restart Home Assistant once
after installing, then reload your browser.

**Only if your dashboard uses legacy YAML mode** (not the default) does
Home Assistant not allow integrations to write to the resource list at all.
In that case, add this to your `ui-lovelace.yaml` manually:
```yaml
resources:
  - url: /ha_seriesdb/ha-seriesdb-card.js?v=18
    type: module
```
You'll need to bump the `?v=...` number yourself after each future update in
that case – storage-mode dashboards get this automatically. The exact
current version number is always in the startup log (**Settings → System →
Logs**, search for "HA SeriesDB").

## 5. Add the card to your dashboard

1. Edit dashboard → **Add Card** → scroll to the bottom → **Manual**
2. Paste:
   ```yaml
   type: custom:ha-seriesdb-card
   ```
3. Save. The card shows five tabs: "My Shows", "Open" (shows with aired but
   unwatched episodes), "Archive", "New", and "Add Show" (search). The card
   remembers the last selected tab in your browser.

If your dashboard view uses the **"Sections"** layout (the default for new
dashboards since Home Assistant 2024.5), you can resize both the width and
the height of the card by dragging its edge/corner in the dashboard editor –
the card actually fills whatever height you assign it, rather than only
growing with its content. It defaults to full width, 8 rows tall, and can be
narrowed down to 6 columns / 4 rows. Older "Masonry" views don't support
per-card sizing (a limitation of that view type, not of the card).

**If the card still renders narrow (1 column) even after widening the
section:** Home Assistant stores each card's size in the dashboard config
(`grid_options`). If the card was added before this behavior existed, an old
small value may still be saved there, overriding the card's new default.
Either remove and re-add the card, or edit the card as YAML in the dashboard
editor and delete the `grid_options:` line (or set `columns: 12`).

## 6. Usage

- **Add a show**: "Add Show" tab → type a title (search starts automatically
  from 2 characters) → click "Add" on the desired result. A brief
  confirmation toast appears, then the search field clears automatically.
- **New shows on your streaming services**: the "New" tab has one button per
  configured streaming service and lists the latest shows (by first air date)
  that run on it in your region as a subscription. TMDB does not know when a
  show was added to a service, and a new season of an older show does not
  count as new.
- **Check off episodes**: click a poster in "My Shows" → the detail view
  shows collapsible seasons, each episode has a checkbox. Checking an
  episode automatically marks every earlier episode (by season/episode
  number) as watched too – you only need to click the most recent one you
  watched. Unchecking only resets that single episode. "Mark all watched" /
  "Reset all" toggle a whole season at once and collapse/expand it
  accordingly. There's a "Back to overview" link both above and below the
  episode list.
- **IMDb**: the detail view and the search preview have a button that opens the
  show's page on IMDb.
- **Where to watch**: the detail view shows which streaming providers
  currently offer the show, grouped by subscription/rent/buy/free, with your
  own configured providers highlighted.
- **Archive a show**: in the detail view, click "Archive" – the show moves
  to the "Archive" tab. If a show is fully watched and its TMDB status is
  "Ended" or "Canceled", the detail view shows a hint suggesting this. "Move
  back from archive" reverses it at any time.
- **Remove a show**: in the detail view, next to the show info.

## Automations for all shows (events)

HA SeriesDB fires an event whenever the background refresh with TMDB finds
something new. Because the events are sent for **every** tracked show, you
write one automation and do not need a show's entity or ID in it. The refresh
runs shortly after Home Assistant has started and then every 12 hours (or when
you call the `refresh` service).

| Event | Fires when | Extra data |
| --- | --- | --- |
| `ha_seriesdb_new_episode` | an episode has aired (its air date has been reached) | `count`, `episodes` (list, at most 10), `latest`, `season_number`, `episode_number`, `aired` |
| `ha_seriesdb_new_season` | TMDB lists a new season for a show (this is the announcement, which can be months before the premiere) | `season_number`, `seasons`, `first_air_date` |
| `ha_seriesdb_canceled` | the show's status on TMDB changed to "Canceled" | `status`, `previous_status` |
| `ha_seriesdb_available` | the show became available with one of **your own** streaming providers (subscription), see Settings → Configure | `providers` (the new ones), `available_on` (all of yours) |

Every event also carries `series_id`, `name`, `entity_id` (the show's sensor),
`archived` (true for shows in the archive) and `persons` (the Home Assistant
persons the show is tagged for). A season that arrives in one go (for
example eight episodes on the same day) produces **one** `new_episode` event
with `count: 8`, not eight.

Nothing is reported the first time a show is seen (when you add it, import
it or update from an older version): that state is only remembered. If
a show is already available when you add it, you will not be notified about
that. The own providers are the ones you picked in the settings, so the
`ha_seriesdb_available` event needs at least one selected.

### Notify me about new seasons, for all shows

```yaml
automation:
  - alias: "New season announced"
    trigger:
      - platform: event
        event_type: ha_seriesdb_new_season
    action:
      - service: notify.mobile_app_your_phone
        data:
          message: >
            {{ trigger.event.data.name }}: season
            {{ trigger.event.data.season_number }} is announced{% if
            trigger.event.data.first_air_date %}, starting
            {{ trigger.event.data.first_air_date }}{% endif %}.
```

### Notify me when a show is cancelled, for all shows

```yaml
automation:
  - alias: "Show cancelled"
    trigger:
      - platform: event
        event_type: ha_seriesdb_canceled
    action:
      - service: notify.mobile_app_your_phone
        data:
          message: "{{ trigger.event.data.name }} has been cancelled."
```

### Notify me about new episodes, for all shows

```yaml
automation:
  - alias: "New episode aired"
    trigger:
      - platform: event
        event_type: ha_seriesdb_new_episode
    action:
      - service: notify.mobile_app_your_phone
        data:
          message: >
            {{ trigger.event.data.name }}:
            {% if trigger.event.data.count > 1 %}
              {{ trigger.event.data.count }} new episodes
            {% else %}
              {{ trigger.event.data.latest }}
            {% endif %}
```

### Notify me when a show arrives on one of my streaming services

```yaml
automation:
  - alias: "Show now on my streaming service"
    trigger:
      - platform: event
        event_type: ha_seriesdb_available
    action:
      - service: notify.mobile_app_your_phone
        data:
          message: >
            {{ trigger.event.data.name }} is now on
            {{ trigger.event.data.providers | join(', ') }}.
```

### Ready-made blueprints (no YAML needed)

Instead of writing the automations by hand you can import a blueprint. It
sends a notification, so you only choose **who gets it** (a notification
service or your phone) and, if you like, change the text, the title, restrict
it to one person, or include archived shows. Click the button and confirm the
import in Home Assistant. Then go to Settings → Automations & scenes →
Blueprints, open the imported blueprint, choose "Create automation", pick the
notification target and save.

| Blueprint | Import |
| --- | --- |
| New episode aired | [![Import blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https://github.com/charly166/ha-seriesdb/blob/main/blueprints/automation/ha_seriesdb/ha_seriesdb_new_episode.yaml) |
| New season announced | [![Import blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https://github.com/charly166/ha-seriesdb/blob/main/blueprints/automation/ha_seriesdb/ha_seriesdb_new_season.yaml) |
| Show cancelled | [![Import blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https://github.com/charly166/ha-seriesdb/blob/main/blueprints/automation/ha_seriesdb/ha_seriesdb_canceled.yaml) |
| Show on my streaming service | [![Import blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https://github.com/charly166/ha-seriesdb/blob/main/blueprints/automation/ha_seriesdb/ha_seriesdb_available.yaml) |

### Only for a person, or skip the archive

The events carry `persons` and `archived`, so a condition can narrow them
down. For example, to tell only people who are tagged for the show, and
to ignore shows you have already archived:

```yaml
automation:
  - alias: "New season, only for shows tagged for Anna"
    trigger:
      - platform: event
        event_type: ha_seriesdb_new_season
    condition:
      - condition: template
        value_template: >
          {{ 'person.anna' in trigger.event.data.persons
             and not trigger.event.data.archived }}
    action:
      - service: notify.mobile_app_annas_phone
        data:
          message: "{{ trigger.event.data.name }}: new season {{ trigger.event.data.season_number }}."
```

To see what is sent, open **Developer tools → Events**, enter
one of the event names under "Listen to events" and start listening. Events appear after a refresh, but only when TMDB reports a change.

## Automation example (one specific show)


```yaml
automation:
  - alias: "New episode available"
    trigger:
      - platform: state
        entity_id: sensor.game_of_thrones # entity_id depends on the show
        attribute: next_unwatched_episode
    condition:
      - condition: template
        value_template: "{{ trigger.to_state.attributes.next_unwatched_episode is not none }}"
    action:
      - service: notify.mobile_app_your_phone
        data:
          message: >
            New episode of {{ trigger.to_state.name }}:
            {{ trigger.to_state.attributes.next_unwatched_episode }}
```

```yaml
automation:
  - alias: "Show now streaming"
    trigger:
      - platform: state
        entity_id: sensor.game_of_thrones # entity_id depends on the show
        attribute: available_on
    condition:
      - condition: template
        value_template: "{{ trigger.to_state.attributes.available_on | length > 0 }}"
    action:
      - service: notify.mobile_app_your_phone
        data:
          message: >
            {{ trigger.to_state.name }} is now available on
            {{ trigger.to_state.attributes.available_on | join(', ') }}.
```

## Technical Notes

- Pure Python standard library + `aiohttp` (already bundled with Home
  Assistant) – no extra pip packages are installed.
- The Lovelace card is a plain Vanilla Web Component, no build step, and
  loads **no external web fonts** (a deliberate choice: pulling in Google
  Fonts on every card load sends the visitor's IP address to Google, which
  courts such as the Munich Regional Court (LG München I, judgment of
  2022-01-20, case 3 O 17493/20) have ruled a GDPR violation without
  consent). System fonts are used instead.
- Authentication uses the simple TMDB "API Key (v3 auth)" as a query
  parameter on every request – no separate login/token refresh needed.
- Episodes are fetched one season at a time (`/tv/{id}/season/{n}`), since
  TMDB doesn't offer a single "all episodes of this show" endpoint.
- **Languages:** The card UI is available in English, German and French and follows
  the language of the logged-in Home Assistant user (all other languages fall
  back to English). Further languages can be added without touching any code:
  put a `<lang>.json` file (e.g. `es.json`) into
  `custom_components/ha_seriesdb/www/translations/`, using the keys from the `en`
  block at the top of `ha-seriesdb-card.js` – missing keys fall back to English. Pull
  requests with new languages are welcome. The setup and options dialogs are
  translated separately, in `custom_components/ha_seriesdb/translations/<lang>.json`
  (same structure as `en.json`). Titles and descriptions are
  requested from TMDB in the Home Assistant language (see below).
- Titles, descriptions, posters and episode names are requested from TMDB in
  the language configured in Home Assistant (e.g. `de` -> `de-DE`, `en` ->
  `en-US`; falls back to German if none is set). This is an instance-wide
  setting, unlike the card UI which follows each user's own language. If you
  change the Home Assistant language, already tracked shows are re-fetched
  once in the new language after the next restart/reload. TMDB may return an
  empty field if no translation exists for a given show in your language.
- `iot_class: cloud_polling` – the integration actively polls
  themoviedb.org, by default every 12 hours for tracked shows, plus on every
  manual search/add action.
- Streaming availability is refreshed on the same 12-hour cycle as episodes,
  but only for non-archived shows (archived shows are considered "done" and
  no longer refreshed), and can also be refreshed on demand when opening a
  show's detail view.
- **How automatic card registration works (third attempt, this one
  stuck).** Attempt 1 used Home Assistant's `frontend.add_extra_js_url()`
  helper to load the card automatically into every dashboard. In practice
  this turned out to race against Home Assistant's own card-creation logic:
  if the script hadn't finished loading (and defining its custom element) by
  the time a dashboard tried to instantiate `<ha-seriesdb-card>`, Home
  Assistant would show a generic "Configuration error" instead of retrying
  successfully – with no JavaScript error logged at all, and it behaved
  inconsistently across browsers and cache states. Attempt 2 switched to
  writing directly into the same storage collection Home Assistant's own
  **Lovelace Resources** UI uses
  (`hass.data["lovelace"].resources.async_create_item(...)`), but passively
  waited for `lovelace.resources.loaded` to become `true` before writing.
  That ran into a genuinely open Home Assistant core bug
  (https://github.com/home-assistant/core/issues/165767): the resource
  collection is only loaded lazily, triggered by the *frontend* requesting
  it, so `.loaded` may never become `true` without a browser having already
  opened a dashboard – the registration simply never fired in practice.
  Attempt 3 (current) fixes this by **actively** calling
  `resources.async_load()` itself instead of waiting for the frontend to
  trigger it (a plain, safe read from disk), and also fixes a second,
  separate bug found along the way: the Lovelace mode is exposed as
  `lovelace.resource_mode`, not `lovelace.mode` as an earlier draft assumed
  – accessing the wrong attribute name silently returned `None` via
  `getattr(..., default=None)` every time, so the check for storage mode
  always failed without ever raising an error, which is why the previous
  attempt appeared to do nothing at all. The registration logic itself is
  covered by a small mocked unit test (not run in CI, but kept alongside
  `frontend.py` during development) covering: first-time creation, updating
  an outdated version, skipping when already current, skipping cleanly in
  YAML mode, and not crashing if Lovelace isn't loaded yet.
- **Card sizing in "Sections" dashboards.** The card implements
  `getGridOptions()` (default full width, 8 rows, resizable between 6–12
  columns and 4–16 rows) and additionally sets `height: 100%` on its host
  element with a flex layout throughout. This means that when a Sections
  view assigns the card a fixed-height grid cell, the card actually fills
  that exact height (the same pattern used by cards like
  `dynamic-weather-card` and `weather-radar-card`) instead of only growing
  or shrinking based on its content. Outside of a fixed-height context (e.g.
  older Masonry views), `height: 100%` naturally resolves to `auto` per the
  CSS spec, so the card falls back to a content-based height capped at a
  sensible maximum to avoid layout jumps between tabs with very different
  amounts of content.
- **Why the "Layout" size tab needs a (trivial) config editor.** Home
  Assistant's card edit dialog only shows its modern tabbed shell
  (Configuration / Visibility / Layout) for cards that implement
  `getConfigElement()`. Without it, Home Assistant falls back to a bare
  YAML-only dialog with no tabs at all – which also hides the "Layout" size
  tab, even though `getGridOptions()` above works independently of it. Since
  this card has no configurable options, `getConfigElement()` just returns a
  minimal custom element (`ha-seriesdb-card-editor`) that renders a short
  explanatory sentence and otherwise does nothing.
- Own icon in "Devices & Services": since Home Assistant 2026.3, custom
  integrations can ship their own icon locally (`brand/` folder with
  `icon.png`, `icon@2x.png`, `logo.png`, `logo@2x.png`) – no pull request to
  the separate `home-assistant/brands` repository required. This is already
  included and needs no further configuration. On older Home Assistant
  versions, a generic placeholder icon is shown instead.

## Folder structure

```
ha-seriesdb/
├── LICENSE                MIT license
├── README.md / README.de.md
├── hacs.json               HACS metadata
├── .github/workflows/      HACS + hassfest validation
├── docs/logo.png           Full logo (icon + wordmark) for README/repo
└── custom_components/ha_seriesdb/
    ├── __init__.py          Setup, services, static file serving
    ├── api.py                Slim themoviedb.org (TMDB) v3 client
    ├── brand/                 Local icons for "Devices & Services" (HA 2026.3+)
    │   ├── icon.png / icon@2x.png
    │   └── logo.png / logo@2x.png
    ├── config_flow.py        Setup dialog (API key) + options flow (region/providers)
    ├── const.py
    ├── coordinator.py        Periodic episode + watch-provider refresh
    ├── frontend.py            Automatic Lovelace resource registration
    ├── manifest.json
    ├── sensor.py              One sensor entity per tracked show
    ├── services.yaml
    ├── store.py               Persistent watchlist + watched status + archive
    ├── strings.json / translations/
    ├── websocket_api.py       WebSocket commands used by the card
    └── www/
        ├── ha-seriesdb-card.js    Lovelace card (GUI)
        ├── ha-seriesdb-icon.png   App icon for the card header
```

## Minimum Requirements

- Home Assistant **2024.12.0** or newer (the region/streaming-provider
  options flow relies on the `config_entry` property that Home Assistant
  config flows provide automatically since this version)

## License

MIT – see [LICENSE](LICENSE) for details.
