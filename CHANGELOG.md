# Changelog

## 2.5.32

- The details of a series and the preview of a search result have an IMDb button (#12). For series you already track it appears after the next data refresh.

## 2.5.31

- Going back from a series to the list keeps the scroll position, and the details start at the top (#11).

## 2.5.30

- Sorting ignores everything in front of the first letter or digit (quotes, brackets, spaces, invisible characters), so such titles no longer end up after "Z".

## 2.5.29

- Titles starting with an accented letter ("Éclair", "Östlich") are now sorted with their base letter instead of after "Z".
- The search stays after you add a result, so several hits can be added one after another.

## 2.5.28

- New "New" tab: one button per configured streaming service lists the latest
  shows (by first air date) that run on it in your region as a subscription.
  TMDB does not know when a show was added to a service, and a new season of an
  older show does not count as new.
- The TMDB user score (for example "★ 78 %") now also shows in the tiles, in the
  search results and in the new list.

## 2.5.27

- Fix: the one-item preview now really applies in the "Add card" dialog only. In 2.5.26/1.8.21 it was keyed to Home Assistant's `preview` flag, which is also set for the real cards while you edit a dashboard, so they showed a single series there.

## 2.5.26

- The preview in the "Add card" dialog now shows exactly one series (with its persons) and no filter or column switch, and always on the "My series" tab.

## 2.5.25

- The card now shows a live preview in the dashboard's "Add card" dialog instead of only the name and description.

## 2.5.24

- Episode details in the season list: each episode shows its TMDB score and
  runtime under the title. A tap on the title (marked with a small arrow) opens
  and closes the episode's description. The data is filled by the next refresh
  after the update (right after the restart or with the `refresh` service)
  (#7).

## 2.5.23

- The blueprints are simpler: you pick the notification target (a `notify` entity, for example your phone) and the blueprint sends the message with `notify.send_message`. The separate "Actions" field is gone, the text and the title have defaults. Re-import the blueprints from the README buttons; automations created from the first version need to be created again.

## 2.5.22

- The blueprint files are now named `ha_seriesdb_*.yaml`, so that the blueprints of HA SeriesDB and HA MoviesDB no longer overwrite each other when both are imported (both had an `available.yaml`). They also declare a minimum Home Assistant version (2024.10) and an author. Import them again from the README buttons.

## 2.5.21

- New: ready-made blueprints for the events (new episode, new season, cancelled, available on my streaming service) with one-click import buttons in the README: pick the actions, the text and optionally a person, no YAML needed.
- The German README now documents the events too.

## 2.5.20

- New: events for automations that work for *all* tracked shows, without
  hard-coding a show: `ha_seriesdb_new_episode`, `ha_seriesdb_new_season`,
  `ha_seriesdb_canceled` and `ha_seriesdb_available` (a show became available
  with one of your own streaming providers). They fire when the background
  refresh finds a change and carry the show's id, name, sensor, archive flag
  and tagged persons. Nothing is reported the first time a show is seen (add,
  import, update), so there are no false alerts after this update.
- The README has ready-to-use examples for each event (#9).

## 2.5.19

- Adding a show from its preview now returns to the search results automatically. The results stay in place and the show is marked as added, instead of the search being cleared.

## 2.5.18

- New: a show in the search results can be opened (click the poster or the
  title) to see a preview before adding it: description, year, TMDB user score,
  genres, network, status and where it can be watched. It can be added right
  from the preview (#8).

## 2.5.17

- Fix: the export dialog showed "Translation error: INVALID_TAG" since 2.5.16. The download link is now inserted as a placeholder, so the dialog opens again and the link opens in a new tab.

## 2.5.16

- Fix: the export download link in the settings dialog did nothing (Home Assistant treated it as a page inside the app). It now opens in a new tab and downloads the file. The link stays valid for five minutes instead of working only once.

## 2.5.15

- New: export and import of your data, in the integration settings (Settings ->
  Devices & services -> HA SeriesDB -> Configure). The export is a small JSON
  file with your tracked shows, watched episodes, archive status and people
  tags. It contains no API key. The download link works once and expires after
  five minutes.
- The import merges and never deletes: missing shows are added, existing ones
  get their watched episodes and people tags added. Show details are loaded
  from TMDB in the background, and a notification reports the result. People
  who are not selected on the target instance are skipped.
- The settings dialog now opens with a menu (Settings, Export, Import).

## 2.5.14

- The detail view now shows the show description (collapsed to four lines with
  a "More" toggle), the first-air year, the TMDB user score as a percentage
  and the genres (#7).
- Each season shows its year and user score in the header, plus its
  description when TMDB has one (#7).
- The streaming availability uses less space: category name and logos share a
  line, and the spacing is tighter (#7).
- Genres, score and season details are filled in by the next refresh after the
  update (shortly after Home Assistant has started). Adding a show now needs
  one TMDB request less.

## 2.5.13

- Singular for a single episode ("0 / 1 episode" instead of "0 / 1 episodes"),
  in German, English and French (#7).
- The "Back to overview" link in the detail view is now a proper button, easier
  to hit on a phone (#7).
- "Remove from watchlist" now asks for confirmation in a small dialog, so an
  accidental tap no longer removes a show (#7).

## 2.5.12

- Removed the dotted decoration line below the tabs. It only took up space,
  which is now available for the list.

## 2.5.11

- Panel views: the card fills the window down to the TMDB footer. The height
  is now measured up to the footer instead of up to the card edge, so the
  empty area below the footer is no longer counted as part of the footer (#3).

## 2.5.10

- Panel views: the height is measured there too (Home Assistant gives the card
  no fixed height), so a long list no longer pushes the footer out of the
  window. The measurement is repeated after the dashboard has finished
  loading and when the window changes size (#3).
- The height limit now includes the content padding. Before, the card was
  taller than the limit by that padding, which left a small page scroll in
  sections views (#3).

## 2.5.9

- The card now measures where it sits in the window and grows exactly down to
  the bottom edge, instead of using a guessed fixed cap. This removes the empty
  space below it and the extra page scroll in sections views with "adjust
  height to content", and in panel views the card fills the whole height (#3).

## 2.5.8

- The card now uses the available window height instead of stopping at a fixed
  520 px, so there is no empty space below it (#3).

## 2.5.7

- New card option `show_header` (also a switch in the card editor): hides the
  title bar with logo and name; the tabs stay (#2).
- The list filter and the search field have an "x" button to clear them (#4).
- Shows without a poster get a placeholder image in the list, in search
  results and in the detail view (#6).

## 2.5.6

- Faster start: the TMDB refresh no longer blocks Home Assistant startup. It
  runs in the background after start, with up to 5 parallel requests, and
  writes the storage once per refresh instead of once per show (#5).

## 2.5.5

- Added French translation for the card and for the setup and options dialogs,
  based on the French translation contributed to HA MoviesDB by @Glin76.

## 2.5.4

- Person filter: selecting several people now shows only shows tagged with all
  of them (AND).

## 2.5.3

- Tag shows for people: choose up to 4 Home Assistant persons in the
  integration options. Their avatars appear on each poster (grey = not tagged,
  colored = tagged, click to toggle) and in the detail view; shown only when
  more than one person is selected. An avatar row above the lists filters by
  person. New `persons` sensor attribute and `ha_seriesdb.set_persons` service.
- Column switcher above the lists (Auto, 1, 2, 3), remembered per browser.
  1 column is a list view with poster and description. The card option
  `columns` sets the default.
- Card option `poster_size` (`small`, `medium`, `large`).
- Larger poster in the detail view; click a poster (detail view or 1-column
  list) to open it full size.

## 2.5.2

- Bumped the card resource version so browsers reload the updated card instead
  of serving the cached one.

## 2.5.1

- The list filter field is now only shown when a list has more than 20 shows
  (or while a filter text is active), so short lists stay uncluttered.

## 2.5.0

- Added a search field above the show lists (My shows, Open, Archive) to
  filter by title. The filter is shared between the lists and ignores case.
  Requested in the HA MoviesDB issue tracker (charly166/ha-moviesdb#2).

## 2.4.2

- The card now loads the TMDB logo from `<config>/www/ha_seriesdb/tmdb-logo.svg`
  (or `.png`), served as `/local/ha_seriesdb/...`. This location is outside
  `custom_components`, so the file survives HACS updates (HACS replaces the
  integration folder on every update). The old location inside
  `custom_components/ha_seriesdb/www/` still works as a fallback.

## 2.4.1

- Added a reauthentication flow: if themoviedb.org rejects the stored API key,
  Home Assistant now offers a working dialog to enter a new key instead of
  requiring the integration to be removed and re-added.

## 2.4.0

- Titles, descriptions, posters and episode names are now requested from
  TMDB in the Home Assistant language (`hass.config.language`) instead of
  always German. If the language differs from what was stored, tracked shows
  are re-fetched once in the new language (on the next restart/reload).
  German instances behave exactly as before.

## 2.3.0

- The card UI is now available in **English and German** and follows the
  language of the logged-in Home Assistant user (previously everything was
  hard-coded German). All other languages fall back to English.
- Further languages can be added without code changes by placing a
  `<lang>.json` file (e.g. `fr.json`) into `www/translations/`; missing keys
  fall back to English.
- Error messages from the backend are now shown in the card's language.

## 2.2.0

- New "Open" tab between "My Shows" and "Archive": lists only shows that
  have episodes which have already aired but are not yet watched (episodes
  announced for the future don't count). The tab shows a counter like the
  other tabs.
- The card now remembers the last selected tab (stored locally in the
  browser's localStorage, nothing is sent anywhere).
- Tab bar scrolls horizontally on very narrow screens instead of overflowing.

## 2.1.0

- Added streaming availability per show, sourced from JustWatch via TMDB's
  watch-providers API: shows which of your own configured streaming
  services currently carry a series (subscription/rent/buy/free-with-ads),
  filtered and highlighted against your region and subscribed providers.
- New options flow (Settings → Devices & Services → HA SeriesDB →
  Configure) to pick your region and your own streaming providers from a
  searchable, alphabetically sorted list.
- New `available_on` sensor attribute for automations (e.g. "show X is now
  on Netflix").
- New `refresh_watch_providers` service to force-refresh availability for a
  single show or the whole watchlist on demand.

## 2.0.2

- Fixed: checking off an episode further down in a long episode list jumped
  the whole card back to the top. The card fully rebuilds its episode list
  on every re-render, which reset the scroll position of the list to 0 each
  time. The scroll position is now preserved across re-renders.
- Checking an episode now also auto-collapses earlier seasons that just
  became fully watched as a result (matching the existing behavior when
  first opening a show), while explicitly scrolling to keep the
  just-checked episode in view instead of jumping away.

## 1.0.0

Initial public release.

- TV show search, watchlist, and per-episode watched tracking via the free
  TMDB API
- Custom Lovelace card with "My Shows" / "Archive" / "Add Show" tabs
- Automatic "mark all previous episodes watched" when checking an episode
- Season-level watched toggling with auto-collapse
- Archive tab for completed shows
- Sensor entity per tracked show + automation services
- Local icon under Devices & Services (Home Assistant 2026.3+)
- TMDB attribution notice built into the card

## 2.0.1

- CI: aligned `.github/workflows/validate.yml` with the official HACS
  Action template (https://www.hacs.xyz/docs/publish/action/) — added
  `permissions: {}`, removed the unnecessary checkout step before
  `hacs/action`, switched to a daily schedule, and run on all branches.
  No functional changes to the integration or card.

## 2.0.0

- Card now registers itself automatically as a Lovelace dashboard resource,
  writing into the same storage collection the manual "Resources" UI uses.
  Two earlier attempts (via `add_extra_js_url()`, then a first version of
  the direct storage-write approach) were reverted after hitting a race
  condition and a wrong attribute name (`lovelace.mode` instead of the
  correct `lovelace.resource_mode`) combined with a currently open Home
  Assistant core bug (home-assistant/core#165767) around lazy-loaded
  resources. Fixed by actively calling `resources.async_load()` instead of
  waiting for the frontend to trigger it. Falls back to a manual step only
  for dashboards still in legacy YAML mode.
- Card now properly fills the assigned grid cell height in "Sections"
  dashboards (getGridOptions() + height: 100% flex layout), matching
  standard behavior of other Home Assistant cards.
- Added a minimal `getConfigElement()` / card editor, which is required for
  Home Assistant's card edit dialog to show its "Layout" size tab at all
  (without it, the dialog falls back to a bare YAML view with no tabs).
- Added HACS support (`hacs.json`, validation workflow, English README).
- Added a screenshot of the card to the README.
- manifest.json: fixed translation strings (no raw URLs, per hassfest),
  fixed missing "http" dependency, added "frontend" dependency.
- GitHub Actions workflow bumped to actions/checkout@v6.
