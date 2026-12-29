# SkyFall — Feature Documentation

**SkyFall 1.0.2** — a desktop OSINT toolkit for digital investigations.
Built with **Python 3** + **PySide6 (Qt 6)**; the interface is loaded from `resources/form.ui`.
Author: Nighty3098.

---

## Table of Contents

1. [Architecture](#architecture)
2. [Installation and Launch](#installation-and-launch)
3. [Settings and API Keys](#settings-and-api-keys)
4. [Cases (Case Manager)](#cases-case-manager)
5. [Program Tabs](#program-tabs)
   - [Telegram Downloader](#telegram-downloader)
   - [Telegram Analyzer](#telegram-analyzer)
   - [Username](#username)
   - [Mail](#mail)
   - [Social](#social)
   - [Reddit](#reddit)
   - [Leaks](#leaks)
   - [Geo](#geo)
   - [Archive](#archive)
   - [Dorking](#dorking)
   - [Web](#web)
   - [File Analyze](#file-analyze)
   - [GitHub](#github)
   - [Shodan](#shodan)
   - [Phone](#phone)
   - [MAC Addr](#mac-addr)
   - [Blockchain](#blockchain)
   - [Steganography](#steganography)
   - [Search4Faces](#search4faces)
   - [IP Logger](#ip-logger)
   - [Graph](#graph)
   - [Settings](#settings)
   - [Proxy](#proxy)
6. [Graph](#graph-1)
   - [Entity Resolution](#entity-resolution)
   - [Custom Graph Transforms](#custom-graph-transforms)
7. [MCP Servers](#mcp-servers)
8. [Code Structure](#code-structure)
9. [Data and Storage](#data-and-storage)

---

## Architecture

```
main.py → src/connectors.py (Qt signals) → src/controllers/ → src/modules/ (data collection)
                                                └── src/libs/ (graph)
                                                └── src/mcp_controller.py, graph_bridge.py
```

- **Controllers** (`src/controllers/`) — UI logic: read/write widgets, call modules.
- **Modules** (`src/modules/`) — UI-independent data collection via external APIs.
- **Connectors** (`src/connectors.py`) — bind Qt widget signals to controller methods.
- **qasync loop** — all long-running operations are started via `asyncio.ensure_future` / `run_in_executor` / `asyncio.to_thread`.
- **Output formatting** — shared helpers in `src/ui/output_formatter.py`: `divider`, `title`, `section`, `kv`, `bullet`, `line`, `info`, `error`, `end_of`.
- **Hotkeys** (`src/shortcuts.py`): `Ctrl+Tab` / `Ctrl+Shift+Tab` — switch tabs, `Ctrl+Shift+b` — show/hide navigation.

---

## Installation and Launch

```bash
# Clone with submodules (required for txfetch)
git clone https://github.com/Nighty3098/SkyFall --recurse-submodules

# Virtual environment
python3 -m venv venv
source venv/bin/activate
pip3 install -r requirements.txt

# Dorking: start a local SearXNG (optional, for SearXNG mode)
docker compose up --build

# Launch
python3 main.py
# Debug mode
python3 main.py -d
```

**Development:** `./check.sh` (lint), `./format.sh` (autoformat).

**Telegram:** open **Settings → Telegram**, enter the API ID, API hash and phone number, then use **Create / sign in session**. The runtime Telegram settings tab preserves the existing API credential widgets and session controls without changing `resources/form.ui`. The phone code and optional two-step password are entered in a separate window. The shared Telethon session is stored at `~/.skyfall/tg_session.session` and reused by Telegram OSINT, the downloader, analyzer and graph transforms.

---

## Settings and API Keys

All settings are stored in `~/.skyfall/settings.json`. They are saved with the **Save** button on the **Settings** tab; after saving, the keys are automatically picked up by the running modules.

| Key                     | Widget                    | Purpose                                                                                                |
| ----------------------- | ------------------------- | ------------------------------------------------------------------------------------------------------ |
| `path_to_storage`       | `pathToStorageEdit`       | Data storage directory                                                                                 |
| `tg_api_key`            | `tgApiKeyEdit`            | Telegram API ID                                                                                        |
| `telegram_api_hash`     | `telegramApiHashEdit`     | Telegram API Hash                                                                                      |
| `telegram_phone`        | `telegramPhoneEdit`       | Telegram account phone number                                                                          |
| `intelligent_x_api_key` | `intelligentXApiKeyEdit`  | IntelX (email, phone, leaks)                                                                           |
| `hibp_api_key`          | `hibpApiKeyEdit`          | Have I Been Pwned                                                                                      |
| `virustotal_api_key`    | `virustotalApiKeyEdit`    | VirusTotal (domains, files)                                                                            |
| `google_safe_api_key`   | `googleSafeApiKeyEdit`    | Google Safe Browsing                                                                                   |
| `ipinfo_api_key`        | `ipinfoApiKeyEdit`        | ipinfo.io IP geolocation                                                                               |
| `github_token`          | `githubTokenEdit`         | GitHub PAT (multiple separated by `;` for rotation)                                                    |
| `shodan_api_key`        | `shodanApiKeyEdit`        | Shodan API key (hosts, search, DNS, exploits, scans, alerts)                                           |
| `numverify_api_key`     | `numverifyApiKeyEdit`     | NumVerify (phones)                                                                                     |
| `abstractapi_api_key`   | `abstractapiApiKeyEdit`   | AbstractAPI (phones)                                                                                   |
| `trongrid_api_key`      | `trongridApiKeyEdit`      | TronGrid (blockchain)                                                                                  |
| `abuseipdb_api_key`     | `abuseipdbApiKeyEdit`     | AbuseIPDB (IP reputation, threat intel)                                                                |
| `greynoise_api_key`     | `greynoiseApiKeyEdit`     | GreyNoise (optional, raises community API limits)                                                      |
| `ipgeolocation_api_key` | `ipgeolocationApiKeyEdit` | IPGeolocation.io (optional; IP security/threat score)                                                  |
| `ip2locationio_api_key` | `ip2locationioApiKeyEdit` | IP2Location.io (optional; geolocation + proxy/fraud signals; keyless 1,000/day, free key 50,000/month) |
| `whoisfreaks_api_key`   | `whoisfreaksApiKeyEdit`   | WhoisFreaks (optional; WHOIS history + reverse WHOIS)                                                  |
| `etherscan_api_key`     | `etherscanApiKeyEdit`     | Etherscan (Ethereum + Base)                                                                            |
| `bscscan_api_key`       | `bscscanApiKeyEdit`       | BscScan (BSC)                                                                                          |
| `tonapi_api_key`        | `tonapiApiKeyEdit`        | TonAPI (TON)                                                                                           |
| `helius_api_key`        | `heliusApiKeyEdit`        | Helius (Solana)                                                                                        |
| `leakcheck_api_key`     | `leakcheckApiKeyEdit`     | LeakCheck API v2 (optional; without a key — public endpoint)                                           |
| `dehashed_email`        | `dehashedEmailEdit`       | Dehashed — account email (basic auth)                                                                  |
| `dehashed_api_key`      | `dehashedApiKeyEdit`      | Dehashed API key                                                                                       |
| `firms_map_key`         | `firmsMapKeyEdit`         | NASA FIRMS MAP_KEY (active fires)                                                                      |
| `reddit_client_id`      | `redditClientIdEdit`      | Reddit OAuth Client ID (optional; live profile)                                                        |
| `reddit_client_secret`  | `redditClientSecretEdit`  | Reddit OAuth Client Secret (optional; live profile)                                                    |
| `light_theme`           | `lightThemeCheck`         | Light theme (palette in `src/ui/theme.py`)                                                             |
| `font_size_pt`          | `fontSizeSpinBox`         | Interface font size (8–24 pt)                                                                          |
| `frameless_window`      | `framelessCheck`          | Frameless window                                                                                       |
| `mcp_auth_required`     | `mcpAuthCheck`            | Require bearer-token auth for MCP HTTP clients (enabled by default; token stored at `~/.skyfall/mcp_token`) |

> **Security.** These settings are encrypted with Fernet (`enc:v1:`) before being written to `settings.json`: `tg_api_key`, `telegram_api_hash`, `telegram_phone`, `intelligent_x_api_key`, `hibp_api_key`, `virustotal_api_key`, `google_safe_api_key`, `ipinfo_api_key`, `github_token`, `shodan_api_key`, `numverify_api_key`, `abstractapi_api_key`, `trongrid_api_key`, `etherscan_api_key`, `bscscan_api_key`, `tonapi_api_key`, `helius_api_key`, `abuseipdb_api_key`, `greynoise_api_key`, `ipgeolocation_api_key`, `ip2locationio_api_key`, `whoisfreaks_api_key`, `leakcheck_api_key`, `dehashed_email`, `dehashed_api_key`, `firms_map_key`, `reddit_client_id`, and `reddit_client_secret`. Other settings (paths, theme, font size and UI toggles) are stored in plaintext. The encryption key is stored in `~/.skyfall/secret.key` (`0600`); `settings.json` and the `~/.skyfall` directory are restricted to `0600`/`0700`. Legacy plaintext values for encrypted settings are read as-is and re-encrypted on the next **Save** (`src/security.py`).

Additionally, the Settings tab has an **MCP Server** block (`mcpStatusLabel`, `mcpToggleButton`) to start/stop the built-in MCP server.

---

## Cases (Case Manager)

`src/case_manager.py` — the concept of an investigation "case". Menu **SkyFall → New case / Open case**; the same menu lists **Recent cases** from the global registry.

- **Location.** New cases are created under `~/.skyfall/cases/` (the New/Open dialogs start there); existing folders can still be opened explicitly. The legacy `~/.skyfall/data/` root remains readable and its cases can be adopted.
- When a case is created/opened, a folder structure is generated: `domains`, `telegram`, `username`, `email`, `social`, `reddit`, `leaks`, `geo`, `archive`, `github`, `phone`, `mac`, `blockchain`, `files`, `steganography`, `reports`, `dorking`, `downloads` + `graph`.
- **Manifest.** Every case contains `case.json` (id, name, timestamps, app version). Opening a folder without a manifest asks for confirmation and then adopts/initializes it. Legacy `~/.skyfall/data` cases are imported into the new store.
- **Global registry.** `~/.skyfall/cases.json` tracks known cases and the currently open one, shared by the GUI and MCP. Updates are written atomically.
- **Source of truth.** Structured state lives in `<case>/case.db` (SQLite with WAL, FTS5 search and schema migrations): `runs`, `results`, `evidence`, `notes`, `events`, plus indexed panel snapshots. Markdown files are still written for human-readable export and backward compatibility.
- **Autosave**: the contents of all debug panels are automatically saved after an 800 ms debounce, both to `case.db` and to timestamped Markdown files (`YYYY-MM-DD_HH-MM-SS.mmm_<label>.md`) in the corresponding categories. Recurring (extended) content overwrites the current file; changed content creates a new one. Writes are atomic, and panel text is restored from the database on reopen.
- **Structured results.** Controllers publish `ModuleResult` objects through `src/result_bus.py`; `CaseManager` persists them. Reports read the store first (panel scraping is only a fallback for empty/legacy cases), so report data no longer depends on widget state.
- **Graph.** The graph is autosaved per case after a 1.5 s debounce to `<case>/graph/graph.json`, with rotated snapshots (`graph-YYYYmmdd-HHMMSS.json`, last 10 kept). It is loaded on case open and flushed on case switch/shutdown. Graph import/export dialogs start in the current case's `graph` directory.
- The case name is shown in the SkyFall menu. Directories: `<case>/graph`, `<case>/reports`, `<case>/telegram`, `<case>/downloads`; without a case the legacy `~/.skyfall/data` locations are used.

---

## Program Tabs

All 25 tabs are opened via the side menu (navigation), grouped into sections: **Home**, **Social**, **Identity**, **Web & Infrastructure**, **Blockchain**, **File analyze**, **Workspace**, **System**. The menu is toggled via **View → Toggle Navigation** (or `Ctrl+Shift+B`). The UI theme (dark/light) is generated from a single template `resources/style.template.qss` + the palette in `src/ui/theme.py` — both themes use the same set of rules and do not "drift apart".

File drop zones in **File Analyze**, **Steganography**, and **Search4Faces** show only a centered 120 px file-drop icon; drag a file onto the icon to load it. The icon color follows the active theme's text color.

Additionally (`src/ui/layout_polish.py`):

- **Scrolling in settings.** The long column of fields on the **Settings** tab is wrapped in a `QScrollArea`, so the minimum window size is no longer dictated by its height.
- **Responsive width.** The toolbar of the **Graph** tab can shrink (button text is truncated only in a very narrow window), which reduced the minimum window width from ~1463 to ~934 px.
- **Accessibility.** The contrast of muted text was raised to ≥4.5:1, visible focus states were added for fields/lists/checkboxes, checkboxes are visually distinct from radio buttons (square vs circle), and the progress-bar fill uses a tone on which the completion percentage stays readable.

### Telegram Downloader

Collecting data from a Telegram channel/group via MTProto (the Telethon library) into the SQLite `SkyFall_TG.db`.

The **Sign in to Telegram** button opens the interactive phone-code login dialog. Its shared `~/.skyfall/tg_session.session` session is used by this downloader and the other Telegram features; case-specific post/media databases remain in the selected case folder.

**Fields and elements:**

- `telegramUsernameEdit` — channel username (e.g. `@channel` or `channel`).
- `telegramUseProxyCheck` — use Telegram through the configured proxy list (`~/.skyfall/proxies.txt`); `useSystemProxyCheck` can also enable the current system proxy. System proxy entries are placed first and the remaining editor/file entries are kept for rotation.
- **Safety Delays**: `telegramBaseDelay` (pause between requests), `telegramMaxReq` (request limit), `telegrammembersDelay` (pause when collecting members), `telegramPause` (pause duration).
- `telegramDownloadMediaCheck` — download media files.
- `telegramCollectMembersCheck` — collect channel members.
- `telegramCollectLinksCheck` — collect links from messages.
- `telegramMultiAccCheck` — multi-account (rotation of `.session` files).
- `telegramDownloadStart` — start collection.
- `telegramDownloadProgress` — progress (stages: channel / discussion / avatars / done).
- `telegramDownloadAvatarsBtn` — separately finish downloading member avatars.
- `telegramAccountInfo` — information about the account used.
- `telegramDownloaderDebug` — process log.

**What is collected:**

- Channel/group, members, messages (text, media, views, reposts, author), forwards, discussions (linked chat), links from text, user profiles (including business fields and birthday via `GetFullUserRequest`).
- Media into the `SkyFall_TG_media/<channel>/` folder (posts and `discussion_<id>/`), avatars into `avatars/<user_id>.jpg`.

**Capabilities:**

- Resuming from where it stopped (by the last `post_id`).
- Proxy rotation (MTProto `host:port:secret`, `t.me/proxy` links, SOCKS4/SOCKS5/HTTP) on errors/flood. When Telegram proxy mode is enabled, SkyFall never silently falls back to a direct MTProto connection; if no proxy works, the connection stops instead of exposing the user's IP.
- Automatic switching to another account when the request limit is exhausted.
- Handling `FloodWaitError` and "smart" pauses.

### Telegram Analyzer

Analyzing the downloaded `SkyFall_TG.db` database and building a relationship graph.
The graph includes users connected to selected channels, channel post authorship,
membership, replies, and forwards; overlapping relationships are retained on the
same graph edge instead of replacing one another.

**Fields and elements:**

- `telegramAnalyzerLoadDBButton` — choose a Telegram SQLite database and load its channels; placed above `telegramAnalyzerLoadChannelsButton`.
- `telegramAnalyzerLoadChannelsButton` — load the channel list (path from `pathToStorageEdit` or `~/.skyfall/data`).
- `telegramChannelsList` — channel selection (or "All Channels").
- `includeLinksCheck` — include link-based connections (nodes `domain:*`).
- `telegramAnalyzerStartDate` / `telegramAnalyzerEndDate` — post date filter.
- `telegramAnalyzerMinReplies` — minimum number of replies for a user↔user connection.
- `includeForwardingCheck` — include forward-based connections.
- **Export**: `telegramAnalyzerGraphMLCheck`, `checkBox_7` (GEXF), `telegramAnalyzerJSONCheck`, `telegramAnalyzerCSVCheck`, `checkBox_8` (CSV edges), `telegramAnalyzerPNGCheck`, `telegramAnalyzerHTMLCheck` (interactive pyvis), `telegramAnalyzerObsidianCheck` (Obsidian vault).
- `runTelegramAnalyzerBtn` — start the analysis.
- `telegramAnalyzerProgress`, `telegramAnalyzerDebug`.

**The graph includes:**

- User, channel, and domain nodes.
- Edges: membership (`member`), replies (`replier`, weighted), forwards (`forwarded`), discussion replies (`discussion_reply`), mentions (`mentions`), shared members between channels (`shared_members`, optional).
- Statistics: number of nodes/edges, degrees, bots/verified/premium.

**Export formats:** GraphML, GEXF, JSON (node-link), CSV (nodes/edges), PNG (matplotlib), HTML (pyvis with a node-info panel), Obsidian Markdown (channel/member files with wiki-links and embedded avatars).

The **To Main Graph** button (`tgToGraphButton`) rebuilds the TG graph from the database with the current filters and loads it into the main graph (`src/modules/graph_io.py`: user→Person, channel→Organization, domain→Domain; member→member_of, post authorship/replies→communicates_with, forwarded/mentions/linked_chat→linked_to, shared_members→associated_with). Its Telegram-specific deterministic layout places channel hubs with local user clusters and associated domains nearby. It also supports importing TG export files and exporting the canvas to PNG/SVG.

### Username

Searching a username across hundreds of sites with two engines.

- `usernameEdit` + `searchUsernameButton` — start.
- `usernameSearchProgress` — overall progress.
- `usernameResultsDebug` — a **single** report from both engines: **Maigret** (an engine over ~510 sites, chunked search) and **Sherlock-like** search (built-in database `data/username_data.json`, ~481 sites; if no local database is present — the remote `https://data.sherlockproject.xyz`).
- A link found by **both** engines is considered confirmed and is displayed **at the top** with a ✅ mark; one found by only one engine goes to the bottom, grouped by source engine (`src/modules/username_merge.py`). A match is determined by the normalized profile URL, and if they don't match — by the site name.

Each site is checked for username availability (statuses: CLAIMED / AVAILABLE / UNKNOWN / ILLEGAL / WAF), taking into account WAF signatures (Cloudflare, AWS WAF, PerimeterX).

### Mail

Search by email address.

- `mailEdit` — email.
- `startMailSearchButton` — **IntelX** search: create a search task → poll results → download bucket contents. Output to `mailSearchDebug`: list of databases (Found N databases), bucket ID, date, size, source, tags, contents.
- `startHibpCheckButton` — **Have I Been Pwned**: list of breaches (name, domain, date, number of compromised accounts, data classes). Output to `hibpDebug`. `Retry-After` is honored on 429.
- `analyzeEmlButton` — **EML / Headers**: select an `.eml` file (or paste raw headers into `mailEdit`) → parse into `emailHeaderDebug`: envelope (From/Reply-To/Return-Path/Message-ID), Received chain (per hop with IP), SPF/DKIM/DMARC from `Authentication-Results`, DNS check of the sender domain's SPF/DMARC records, origin IP geo (rDNS + ip-api.com: country/city/ISP/ASN, proxy/hosting flags), verdict LOW/MEDIUM/HIGH.
- `emailAccountsButton` — **Registered Accounts** ("where the email is registered"): parallel service checks → `emailAccountsDebug`. Built-in keyless checks: **Gravatar, Microsoft, Mozilla, ProtonMail, Duolingo, Twitter/X**. In addition, a full run of the **`holehe`** package is performed (~120 sites, included in `requirements.txt`); the output is grouped into "Registered / Not found / Unknown".

### Social

Searching a username on open social networks that have public APIs: **Bluesky** (AT Protocol), **Mastodon** (ActivityPub) and **Instagram** (`instaloader`).

- `socialUsernameEdit` — username/handle; `socialInstanceEdit` — Mastodon instance (default `mastodon.social`).
- `socialSearchButton` — **Search All**: profile + matches on both networks. `socialBlueskyButton` / `socialMastodonButton` / `socialInstagramButton` — search only one.
- **Bluesky**: `app.bsky.actor.getProfile` (exact profile, handle `name` or `name.bsky.social`) + `app.bsky.actor.searchActors` (similar accounts).
- **Mastodon**: `/api/v1/accounts/lookup` (exact account on the instance) + `/api/v2/search?type=accounts` (matches).
- **Instagram**: public profile via **`instaloader`** (no login; Instagram often limits anonymous requests — the error is output gently): name, followers/following, posts, privacy, verification, external link.
- Output — to `socialDebug`: handle, display name, followers/following/posts, creation date, bio.

### Reddit

OSINT profile of a Reddit account by username via the public archives **Arctic Shift** (`arctic-shift.photon-reddit.com`) and **PullPush** (`api.pullpush.io`). No keys are needed. Unlike the reference source, pagination of both archives (posts and comments) runs **in parallel** (`asyncio.gather`), the results are merged by `id`, and each item is classified as **live**, **removed** (moderator action) or **deleted** (author action).

- `redditUsernameEdit` — username (with or without `u/`); `redditSourceCombo` — both archives / Arctic Shift only / PullPush only.
- `redditSubredditEdit` — subreddit filter; `redditKeywordsEdit` — keywords (full-text search and the **Archive Search** button).
- `redditNsfwCombo` — NSFW filter (Any / Safe only / NSFW only); `redditMaxPagesSpin` — page limit per source.
- Buttons: **Full Report**, **Posts**, **Comments**, **Removed / Deleted**, **Identifiers**, **Activity & Timezone**, **Subreddits & Tech**, **Archive Search**.
- Report: post/comment counts, statuses, activity over 12 months, **PII exposure score (0–100)**, histograms by hour (UTC)/day/month, **timezone estimate** from "quiet" hours, top subreddits, identifiers (email, BTC/ETH/XMR, Telegram, phones, domains, mentions) and mentioned technologies.
- **Live profile** (optional): when `reddit_client_id` / `reddit_client_secret` are set, the module obtains an app-only OAuth token and requests `/user/{name}/about` — current karma, creation date, ban flag. Without keys, only archival statistics are used.
- Archive throttling (HTTP 429/5xx) is handled with retries and exponential backoff; when proxies are configured, the shared proxy list is used.
- Output — to `redditOsintDebug`; results are autosaved to the case's `reddit` category.
- Code: `src/modules/reddit_osint.py`, `src/controllers/reddit_osint_controller.py`, the `redditOsintTab` tab in `resources/form.ui`; tests — `tests/test_reddit_osint.py`.

### Leaks

Searching for leaks and infostealer logs by email, username, or domain.

- `leakTargetEdit` — target (email / username / domain; the type is detected automatically).
- `leakSearchAllButton` — **Search All**: aggregates all available sources.
- `leakInfostealerButton` — **Infostealer (Hudson Rock)**: free Cavalier API without a key — infected machines, compromise date, OS, top logins/passwords, IP.
- `leakLeakCheckButton` — **LeakCheck**: without a key — the public endpoint (record count, sources, fields); with `leakcheck_api_key` — API v2.
- `leakHibpButton` — **Have I Been Pwned** (requires `hibp_api_key`).
- `leakDehashedButton` — **Dehashed** (requires `dehashed_email` + `dehashed_api_key`).
- Output — to `leakDebug`; errors/missing keys are reported informationally.

### Geo

Geo analysis: sun/shadow calculations (locally, `suncalc`), NASA FIRMS fires, and GDACS disasters.

- `geoCoordEdit` — coordinates `lat, lon`; `geoDateTimeEdit` — date/time (UTC) for the sun calculation.
- `geoSunShadowButton` — **Sun / Shadow**: sun azimuth/altitude, shadow azimuth, and shadow length ratio.
- `geoShadowRatioEdit` / `geoShadowBearingEdit` — shadow ratio (length/height) and shadow azimuth; `geoShadowSearchButton` — **Shadow Geolocation**: reverse lookup of coordinates (globe grid, 2° step) whose sun position matches the observation (analogous to ShadowFinder).
- `geoFirmsButton` — **FIRMS Fires**: active fires in a ±2° area (requires `firms_map_key`).
- `geoGdacsButton` — **GDACS Disasters**: alerts for the last 30 days (no key).
- `geoFullReportButton` — **Full Report**: sun/shadow + nearby fires.
- Output — to `geoDebug`.

> **Note.** `shadowfinder`/`timezonefinder`/`cartopy` are intentionally **not** used: they pull in `cffi<2`, which conflicts with `cryptography`. The lightweight `suncalc` is used for shadow calculations.

### Archive

Working with web archives and evidence capture.

- `archiveUrlEdit` — URL (the scheme is added automatically).
- `archiveCheckButton` — **Check Archives**: nearest Wayback snapshot + presence in archive.today.
- `archiveAvailabilityButton` — **Wayback Closest**: a quick availability API request (tries the URL with and without the scheme).
- `archiveSnapshotsButton` — **Wayback Snapshots**: snapshot list via CDX (slow on some networks, errors are soft).
- `archiveSaveButton` — **Save to Wayback**: submit the URL for archiving (via `waybackpy`, may take time).
- `archiveTodayButton` — **archive.today**: check for a snapshot (`archive.ph`).
- Output — to `archiveDebug`.

### Dorking

Google dorks from the `data/dorks.json` database (14 categories, ~7,944 dorks; `dorks.xml` also exists).

- `dorksCategoryList` — category (double-click loads dorks), `dorksCategorySearchEdit` — filter.
- `dorksList` — dork list (double-click starts a search), `dorksListSearchEdit` — filter, context menu "Move to edit".
- `customDorkEdit` + `dorkItButton` — run an arbitrary dork.
- `useSearxngCheck` — use a local **SearXNG** (`http://localhost:8080`), otherwise **DuckDuckGo** (the `ddgs` library).
- `useCustomDorkCheck` — use the custom dork from the input field.
- `dorksResult` — results, `dorksResultSearchEdit` — highlight the found text in the results.

### Web

The WEB tab is split into category sub-tabs. Each sub-tab has its own domain input, relevant checkboxes, and a start button (`Enter` in the domain input starts the same scan).

**Infra** (`infraDomainEdit` + `runInfraScanButton`)

| Checkbox                    | Panel                   | What it does                                                                                                      |
| --------------------------- | ----------------------- | ----------------------------------------------------------------------------------------------------------------- |
| `domainLocationCheck`       | `serverLocationDebug`   | IP + geolocation (ipapi.co, ip-api.com, ipinfo.io, IP2Location.io) with provider consensus                        |
| `domainDNSCheck`            | `serverDnsAnalyzeDebug` | DNS: A/MX/TXT/NS/CNAME/SOA + NS IP addresses + standard hosts                                                     |
| `domainSSLCheck`            | `serverTlsDebug`        | SSL/TLS certificate (version, cipher, issuer, validity)                                                           |
| `domainNmapCheck`           | `serverNmapDebug`       | NMAP port scan 1-1024 (`--script=vuln`, requires system nmap)                                                     |
| `domainIP2LocationGeoCheck` | `ip2locationGeoDebug`   | IP2Location.io geolocation block (country, region, city, ZIP, timezone, coordinates; optional key, keyless works) |

**Web** (`webSurfaceDomainEdit` + `runWebScanButton`)

| Checkbox               | Panel                  | What it does                                                                                                                                               |
| ---------------------- | ---------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `domainHeadersCheck`   | `serverWafDebug`       | HTTP headers, web server, WAF, technology stack                                                                                                            |
| `securityTxtCheck`     | `securityTxtDebug`     | `/.well-known/security.txt`                                                                                                                                |
| `cookiesCheck`         | `cookiesDebug`         | Site cookies                                                                                                                                               |
| `socialTagsCheck`      | `socialTagsDebug`      | OpenGraph / Twitter meta tags                                                                                                                              |
| `domainRobotsCheck`    | `serverRobotsDebug`    | robots.txt                                                                                                                                                 |
| `domainJsSecretsCheck` | `serverJsSecretsDebug` | JS Secrets: collect `<script src>`, scan up to 15 JS files for API keys/secrets/endpoints (23 regexes + keywords from GitHub search), secrets are redacted |

**Discovery** (`discoveryDomainEdit` + `runDiscoveryScanButton`)

| Checkbox                | Panel                   | What it does                                                                                                          |
| ----------------------- | ----------------------- | --------------------------------------------------------------------------------------------------------------------- |
| `domainSubdomainsCheck` | `serverSubdomainsDebug` | Subdomains: DuckDuckGo + crt.sh + AlienVault OTX + HackerTarget + AnubisDB + DNS brute-force over a built-in top list |
| `certTrCheck`           | `certTrDebug`           | Certificate Transparency via crt.sh                                                                                   |
| `domainsOnIpCheck`      | `domainsOnIpDebug`      | Reverse lookup: domains on an IP (PTR, Shodan InternetDB, HackerTarget)                                               |

**Security** (`securityDomainEdit` + `runSecurityScanButton`)

| Checkbox                 | Panel                                               | What it does                                                                                                                                                                       |
| ------------------------ | --------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `domainMalwareCheck`     | `serverMalwareDebug`                                | Reputation (aggregator): VirusTotal + Google Safe Browsing + CRDF Labs + AbuseIPDB + GreyNoise + IPGeolocation.io + IP2Location.io + NetAPI + ThreatFox + URLHaus, overall verdict |
| `domainThreatIntelCheck` | `serverThreatIntelDebug`                            | One-click Threat Intel: AbuseIPDB + GreyNoise + IPGeolocation.io + IP2Location.io + NetAPI + ThreatFox + URLHaus with automatic domain-to-IP resolution                            |
| `domainIP2LocationCheck` | `ip2locationNetworkDebug`, `ip2locationThreatDebug` | IP2Location.io network/ASN and proxy/fraud blocks (the geolocation block lives on the Infra tab; optional key, keyless works)                                                      |
| `domainNetAPICheck`      | `serverNetAPIDebug`                                 | NetAPI compromised domain/IP feed: current and historical listings, first/last seen, block reason, threat type, registrar                                                          |

**WHOIS** (`whoisDomainEdit` + `reverseWhoisQueryEdit` + `runWhoisAnalyze`) — WhoisFreaks WHOIS history, historical DNS, investigation timeline, reverse WHOIS, and basic WHOIS.

| Control                 | Panel                       | What it does                                                                                                                                                                   |
| ----------------------- | --------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `whoisDomainEdit`       | —                           | Domain for WHOIS/DNS history and timeline (fallback: last resolved domain)                                                                                                     |
| `reverseWhoisQueryEdit` | —                           | `email:` / `company:` / `owner:` / `keyword:`; blank auto-pivots from WHOIS history/current WHOIS (max. 1 email + 1 company). Manual reverse queries can run without a domain. |
| `domainWhoisCheck`      | `serverWhoisDebug`          | Basic WHOIS (python-whois)                                                                                                                                                     |
| `runWhoisAnalyze`       | `serverWhoisHistoryDebug`   | WHOIS history via WhoisFreaks (optional key; 2 credits/lookup)                                                                                                                 |
| `runWhoisAnalyze`       | `serverReverseWhoisDebug`   | Reverse WHOIS via WhoisFreaks (optional key; 5 credits/page)                                                                                                                   |
| `runWhoisAnalyze`       | `serverDomainTimelineDebug` | Chronological DNS+WHOIS timeline (observed snapshots + reported registration dates; triage context, not a verdict)                                                             |

Pressing `Enter` in `whoisDomainEdit` or `reverseWhoisQueryEdit` starts WHOIS analysis.

### File Analyze

File analysis (by dragging into `metadataFileDropWidget` or with the `getMetadataButton` button).

- `fileMetadataCheck` → `metadataDebug`: metadata (size, MIME, MD5/SHA-256 hashes, timestamps, permissions, Hachoir dump) + a check for "trailing" data after the end of the file (`check_tail_data`). If GPS coordinates are present — a Leaflet map in `metadataMapView` (OpenStreetMap, marker at the coordinates).
- `fileStringsCheck` → `stringsFileDebug`: printable ASCII strings (min_len=4).
- `fileVirustotalCheck` → `virustotalFileDebug`: VirusTotal — check by SHA-256; if the file is not found — upload for scanning (up to 650 MB, large files via a large upload URL) and wait for the result.
- `cleanMetadataButton` — strip metadata from the file in place (see the `metadata_cleaner` module), then re-analyze.

**Metadata stripping supports:** ZIP (all entries recursively), JPEG/PNG/GIF/BMP/TIFF, PDF, DOCX, PPTX, ODT/ODS, EPUB, RTF, MP3, FLAC, XLSX.

### GitHub

Searching via the GitHub REST API. Field `githubTokenEdit` (PAT; multiple tokens separated by `;` — automatic rotation on rate limits).

- `githubUserEdit` + `githubUserSearchBtn` — user profile + their repositories (top-15 by update).
- `githubRepoEdit` + `githubRepoSearchBtn` — repository search (language, stars, forks, description).
- `githubCommitEdit` + `githubCommitSearchBtn` — commit search (by username/repo or any query).
- `githubEmailEdit` + `githubEmailSearchBtn` — email search in code (`<query> email OR @ OR .com`).
- `githubSecretEdit` + `githubSecretSearchBtn` — secret search: iterates ~240 secret patterns (API keys, SSH, AWS/Azure/GCP, DB strings, Stripe, GitHub/GitLab tokens, Slack, OpenAI, Twilio, Docker/K8s, JWT/OAuth, etc.). Pattern progress in `githubProgress`.
- `githubDorkEdit` + `githubDorkSearchBtn` + `githubDorkGroup` — an arbitrary GitHub dork by type: code / commits / issues / repositories / users.
- Results — in `githubDebug` with progress and remaining limits (`[Page N] Rate: r/lim`).

### Shodan

Full Shodan API client on top of the official `shodan` Python package. Field `shodanApiKeyEdit` is saved (encrypted) in Settings → Shodan API Key. All requests run off the UI thread through `asyncio.to_thread`; API errors are shown as readable messages.

- **Lookup / search** — `shodanTargetEdit` accepts an IP, hostname or raw Shodan query.
  - `shodanHostBtn` — host lookup: open ports, services/products, hostnames, ASN/ISP, geolocation, tags and CVEs.
  - `shodanSearchBtn` — full-text search with `shodanPageSpin`; facets and top matches are rendered.
  - `shodanCountBtn` — result count without downloading matches.
  - `shodanFacetsBtn` — available search facets; `shodanQueriesBtn` — community queries feed.
  - `shodanHoneyscoreBtn` — honeypot probability for the target IP.
- **DNS** — `shodanDomainEdit` + `shodanDnsBtn` — DNS records/subdomains via the Shodan DNS API.
- **Exploits** — `shodanExploitEdit` + `shodanExploitsBtn` — search the Shodan exploit database (CVE, product, author, source).
- **On-demand scans** — `shodanScanBtn` submits the target IP/network; `shodanScanIdEdit` + `shodanScanStatusBtn` checks scan progress.
- **Alerts** — `shodanAlertNameEdit`, `shodanAlertIpEdit`, `shodanAlertCreateBtn`, `shodanAlertListBtn`, `shodanAlertIdEdit`, `shodanAlertDeleteBtn`.
- **API utilities** — `shodanInfoBtn` (plan/credits), `shodanMyIpBtn`, `shodanCatalogBtn` (ports, protocols, services).
- **Graph** — `shodanToGraphBtn` sends the last host/search/DNS/exploit result to the canvas as a connected subgraph (one undo step). The graph transforms below use the same client.
- Output and progress — `shodanDebug`, `shodanProgress`.

### Phone

Phone number analysis.

- `phoneNumberEdit` — number; `phoneRegionEdit` — default region (e.g. `RU`).
- `phoneParseBtn` → `parse_validate`: parsing/validation (phonenumbers): formats, country code, region, type, carrier, geolocation, time zones.
- `phoneLookupBtn` → `reverse_lookup`: reverse lookup via **NumVerify** and **AbstractAPI** (keys required).
- `phoneLeakBtn` → `check_leaks`: leaks via **IntelX** (search → wait → results + bucket contents).
- `phone7telBtn` → `search_7tel`: reviews/rating on **7tel.ru** (no keys; scraping: score, number of negative reviews, review list, similar numbers).
- `phoneProgress`, `phoneDebug` — progress and output.

### MAC Addr

MAC address (BSSID) geolocation via five providers: **Yandex, Apple, Google, Microsoft, Mylnikov** (unofficial protocols: XML/Protobuf).

- `macAddrEdit` + `checkMacAddrButton` — start.
- `macAddrLocationDebug` — coordinates per provider.
- `macLocationMapView` — a Leaflet map with all found coordinates.
- The implementation is available as `src/modules/mac.py:MacTools`, including synchronous and asynchronous multi-provider lookup helpers.
- A separate vendor lookup queries `api.macvendors.com` and returns the OUI vendor name.
- From the Graph, the **Resolve Vendor** transform creates an `Organization` child and connects it to the MAC node with the `assigned_to` relationship.

### Blockchain

Searching for transactions by indirect data (amount, time, network, memo) via the bundled **txfetch** library (thirdparty).

- `bcNetworkCombo` — network: Tron, TON, Ethereum, BSC, Base, Solana, Bitcoin, Litecoin, Dogecoin, Bitcoin Cash.
- `bcCoinCombo` — coin.
- `bcDateEdit` — date or range (`DD.MM.YYYY` / `DD.MM.YYYY-DD.MM.YYYY`).
- `bcTimeEdit` — time (`HH:MM[:SS]`).
- `bcTimeRangeCombo` — precision: exact / ±1 min / ±5 min / ±15 min / custom.
- `bcAmountEdit` — amount or range `min-max`.
- `bcToleranceSpin` — amount tolerance (fractions).
- `bcMemoEdit` — memo (for TON).
- `bcSearchButton` + `bcProgressBar` — start; results in `bcDebug`: tx_id, confidence %, time, amount/coin, score breakdown (time delta, time score, amount score, memo score), from/to addresses, memo.

**Keys:** TronGrid, Etherscan (ETH+Base), BscScan, TonAPI, Helius (Solana). BTC/LTC/DOGE/BCH — public nodes without keys.

### Steganography

Analyzing images for hidden data (drag into `steganoFileDrop`).

- `LSBDebug` — **LSB analysis**: bit counters per R/G/B/A channel, ratios, chi-square test, alpha-channel uniqueness check, capacity estimate.
- `spectralAnalysisDebug` — **spectral analysis** (FFT): low/high frequency energy, ratios, variance of mid frequencies and diagonals, anomalies.
- `EOIDebug` — **end of file** (EOI/EOD): search for a "tail" after PNG/JPEG/GIF/BMP/TIFF/WebP markers, hex dump, and content identification (ZIP, GZIP, RAR, ELF, PE, PDF, SQLite, HTML, URL, etc.).
- `tailDataDetectionDebug` — general detection of hidden data at the end of the file.
- `elaDebug` — **ELA (Error Level Analysis)**: recompress to JPEG Q=90, difference from the original, statistics (mean/std/p95, hot-pixel share, hot 8x8 blocks), the heatmap is saved alongside as `<name>_ela.png`, verdict (uniform / localized edit / resaved).

### Search4Faces

Reverse face search via the **search4faces.com** service (VK photos; scraping private AJAX endpoints).

- `s4fFileDrop` — drag a face photo (displayed in `s4fTargetLabel`).
- `runS4FButton` — start the search.
- Results — `S4FResultWidget` cards in `s4fResultsScrollArea`: face thumbnail, first/last name, age, city, country, similarity %, VK link.
- `s4fSearchEdit` — search among the profiles in the results (Enter — jump to the next match).

### IP Logger

A built-in HTTP server that serves a selected HTML page on a chosen port and logs every visitor. The page is served by the app and a tracking beacon is injected before `</body>` — the template itself is not modified.

- `ipLoggerSiteSelector` — the site to serve. Templates are discovered in `src/templates`, `src/www_templates` and `~/.skyfall/data/www_templates` (same-name files are labelled with their folder); when no HTML file exists, a built-in fallback page is served.
- `ipLoggerPortEdit` — listening port (Enter also toggles the server).
- `ipLoggerStartButton` — start/stop the server.
- `ipLoggerDebug` — live report: each hit with time, IP, geolocation, ISP/ASN, method/path, `Host`, user-agent, referrer, `Accept-Language`, browser details (title, URL, screen, timezone, language) and the raw proxy headers (`x-forwarded-for`, `x-real-ip`, `forwarded`), plus the reachable links (public IP, LAN, loopback).
- `ipLoggerMap` — Leaflet map of all geolocated hits.

**Client address.** The real TCP peer is logged by default; `X-Forwarded-For` / `X-Real-IP` are only trusted when the peer is in the configured `trusted_proxies` list (IPs or CIDRs). Otherwise the proxy headers are kept as separate fields and never override the IP.

**Privileged ports (<1024).** The site stays on an ephemeral loopback port while an elevated helper (`ip_logger_forwarder.py`, started through the native prompt — `pkexec` / UAC / `osascript`) owns the low port and relays TCP to it, prepending a **PROXY protocol v1** header so the real client IP survives the relay.

**Networking.** Non-privileged binds listen on IPv4 + IPv6 (dual-stack); the router's public IP is resolved in the background and added to the link list. Geolocation uses the shared **IP2Location.io** client (`ip2locationio_api_key`).

### Graph

A visual relationship graph with an entity palette (`entityPalette`, drag onto the canvas) and a node editing panel.

- `entitySearchEdit` — palette filter.
- `graphWidget` — canvas (see [Graph](#graph-1)).
- `exportGraphButton` / `importGraphButton` — save/load a JSON graph; import also understands TG Analyzer exports (GraphML/GEXF/node-link JSON/CSV pair) with entity mapping and auto-layout.
- `exportGraphImageButton` — export the canvas to PNG (x2) / SVG.
- `graphClearButton` — clear the graph.
- `Graph → Layout` — choose an automatic layout (spring / kamada_kawai / shell / spectral / circular / hierarchical / Telegram Hub-and-Cluster); choosing applies it immediately to selected nodes, or to the whole graph when nothing is selected.
- `graphSearchEdit` + `graphClearFilterButton` + `graphFilterCombo` — filtering by text and entity type.
- `Graph → Find Duplicate Entities…` / `Merge Selected Entities` / `Auto-resolve after Transforms` — entity-resolution controls (see [Entity Resolution](#entity-resolution)); the same actions are available from the canvas context menu.
- Node panel: `nodeTitleEdit`, `nodeTypeCombo`, `nodeContentEdit`, `nodeEvidenceList`, `nodeEvidenceAddFileBtn`, `nodeEvidenceAddUrlBtn`, `nodeEvidenceRemoveBtn`.

### Settings

See [Settings and API Keys](#settings-and-api-keys). Also the **MCP Server** block: `mcpStatusLabel` + `mcpToggleButton` — start/stop the built-in MCP server (SSE on `127.0.0.1:9877`).

### Proxy

- `proxyListEdit` — proxy list (one per line); `saveProxiesButton` — create/save UTF-8 text at `~/.skyfall/proxies.txt`.
- Formats: `t.me/proxy?...`, `tg://proxy?...`, `type://host:port`, MTProto `host:port:secret` / `secret@host:port`, `user:password@host:port` (SOCKS4/SOCKS5/HTTP), and `host:port:user:password`.
- Telegram proxy mode supports multiple entries and rotates the configured MTProto/SOCKS/HTTP endpoints instead of using only the first list item. System-proxy mode adds the Windows/Linux/macOS system proxy before file/editor entries.

---

## Graph

### Entities (28 types, Maltego-style)

| Type         | Color     | Symbol |
| ------------ | --------- | ------ |
| Person       | `#4ecdc4` | 👤     |
| Domain       | `#45b7d1` | 🌐     |
| IP           | `#f9ca24` | 📡     |
| Email        | `#6c5ce7` | ✉️     |
| Phone        | `#fd79a8` | 📱     |
| MAC          | `#d35400` | 🔌     |
| Username     | `#00b894` | @      |
| Crypto       | `#f39c12` | ₿      |
| Organization | `#e17055` | 🏢     |
| Passport     | `#e84393` | 📄     |
| Photo        | `#a29bfe` | 🖼️     |
| Geolocation  | `#55efc4` | 📍     |
| URL          | `#0984e3` | 🔗     |
| ASN          | `#00cec9` | 🛰️     |
| Netblock     | `#e1b12c` | 🧱     |
| Port         | `#74b9ff` | 🚪     |
| Service      | `#8e44ad` | 🛠️     |
| Certificate  | `#fdcb6e` | 📜     |
| Hash         | `#b2bec3` | #️⃣     |
| SocialMedia  | `#ff7675` | 💬     |
| Device       | `#6ab04c` | 💻     |
| Event        | `#f0932b` | 📅     |
| Document     | `#d63031` | 📁     |
| Vehicle      | `#40739e` | 🚗     |
| Malware      | `#c23616` | 🦠     |
| Nameserver   | `#0097e6` | 🗄️     |
| Phrase       | `#9c88ff` | 🔤     |
| Custom       | `#636e72` | ⚙️     |

Aliases map Maltego-style names onto these types (for example `url`/`uri`→`URL`, `cidr`→`Netblock`, `ssl_cert`→`Certificate`, `sha256`→`Hash`, `social_media`→`SocialMedia`, `file`→`Document`, `dns_server`→`Nameserver`, `keyword`→`Phrase`).

### Relations (30 types)

`owns`, `registered_at`, `resolved_to`, `member_of`, `located_at`, `communicates_with`, `associated_with`, `works_at`, `created_by`, `attends`, `hosted_by`, `linked_to`, `related_to`, `archived_at`, `subdomain_of`, `contains`, `has_port`, `runs`, `serves`, `secured_by`, `issued_by`, `issued_to`, `signed_by`, `registered_by`, `aliases`, `mentions`, `participates_in`, `assigned_to`, `delegated_to`, `redirects_to`.

Edge styles: `normal` (solid), `dashed` (dotted), `bold` (thickened). Edges are cubic Bezier curves with an arrow. A relation-type chip is shown while the edge is hovered or selected, and a user label is always shown. Common relationship aliases (`employed_by`, `lives in`, `subdomain`, `has_port`, `ssl`, `aka`, `redirected_to`, …) are normalised to the canonical vocabulary.

Nodes use type-coloured circular icons with a short title; the entity type is communicated by the icon and colour instead of a repeated caption. All non-empty content lines are displayed below the title, long lines wrap without truncation, and the node grows vertically to fit them. The tooltip also retains the full content. Image evidence is cropped into a circular preview. The selected node gets a thin accent ring, and connection handles are not shown. The canvas paints a dotted grid, and an empty graph shows a short "how to start" hint.

### Canvas Capabilities

- Nodes: drag to move; hold **Shift** and drag from one node icon to another to connect. Edges attach to the circular icon boundary from any direction. Double-click to edit; nodes are not resizable.
- **Quick add** — double-click empty canvas (or `Add Node…` in the context menu) to open the full node editor at that position. Dropping an entity from the palette also selects the new node ready for editing.
- **Clipboard** — `Ctrl+C` / `Ctrl+X` / `Ctrl+V` copy, cut and paste nodes together with their internal edges; `Ctrl+D` duplicates the selection with a small offset. Every operation is a single undo step.
- **Selection toolkit** — context menu → `Select`: connected nodes, same entity type, invert selection, select all. Multi-selection supports align (6 edges/centres), distribute horizontally/vertically and connect in sequence or all pairs. `Shift+F` frames only the selected nodes.
- **Statistics panel** — the right sidebar keeps a live **Graph Statistics** breakdown: total nodes, edges and evidence, visible/selected/isolated node counts, plus per-entity-type and per-relationship-type tallies with shares. It updates automatically after every canvas change; the same counters are exposed to agents through `skyfall_graph_summary`.
- **Transient canvas HUD** — status, transform progress, undo/redo and filter feedback are painted over the viewport instead of creating a `QStatusBar`, so the canvas layout never shifts.
- **Photo nodes** — a gallery of thumbnails from files, URLs and Telethon base64/data-URI previews (with caching and a `+N` badge).
- **Telegram graph cards** — channels, groups, profiles, gifts, authors, referrals, photos, videos, video notes, raw image documents, sticker packs and observed message-ID gaps each have a dedicated color, symbol and label. Channel transforms include linked discussion groups, Telegram-recommended channels and public author signatures. Group transforms now include active participants from scanned messages, visible admins, referrals, forward sources/groups/channels/users, media, sticker/emoji sets, compressed photos and message-ID gaps. `Linked Discussion Group`, `Similar Channels` and public author signatures remain channel-only because their Telegram API data is channel-specific; `To Deleted Posts` remains channel-only because its current handler builds TGStat channel-archive URLs. Referral URLs can resolve embedded bot profile IDs, photos can be fingerprinted by Telegram JPEG compression (`To OS`), phones can resolve to profiles via contact import, profiles can find groups and public WebRTC candidate IPs, and sticker/emoji packs can resolve their owner. Message-ID gaps are observations, not proof of deletion. P2P IP capture uses the installed `py-tgcalls==3.0.0`/`ntgcalls==3.0.7` stack and hooks both `ntgcalls.on_signaling_data` and native signaling logs to collect public ICE candidates; relay candidates and private addresses are excluded, the WebRTC call is discarded after capture, and timeout/privacy/bot/not-found cases produce explicit status messages.
- **Geolocation nodes** — a built-in map (OpenStreetMap tiles, zoom 5–18, marker, Ctrl+wheel to zoom).
- **Open submenu** — right-click a geolocation to open its coordinates or place name in Google Maps, Yandex Maps, 2GIS, OpenStreetMap or Bing Maps. Local image and document evidence can be opened with the system's associated application.
- Context menu: edit node/edge, edge style, attach evidence, color, delete; **Analysis** — shortest path (by click), degree centrality (node scaling + top-5), community detection (greedy modularity).
- **Searchable transforms** — `⚡ Transforms → Search Transforms…` or `Ctrl+T` opens a filterable transform picker with descriptions. A transform can run on one node or on a common subset of the current multi-selection; result nodes are selected and grouped into one undo step.
- **⚡ Transforms** (graph enrichment, `graph_transform_controller`): child result nodes are built from a node and arranged in an arc:
  - **Username** → social search, Maigret, Sherlock + Maigret (merged — links confirmed by both engines), Bluesky/Mastodon, Reddit OSINT (archival profile: top subreddits, identifiers, external domains, mentioned users, technologies), Instagram, GitHub, Infostealer/Leaks, **Telegram User ID**;
  - **Person** → social search, GitHub, Instagram, Bluesky/Mastodon, Reddit OSINT, **Telegram Lookup**, web search;
  - **Domain** → IP, DNS, SSL/TLS, web stack, WHOIS, WHOIS history, reverse WHOIS, HTTP headers, WAF, host discovery, subdomains, Certificate Transparency, social tags, reputation, security.txt, cookies, robots.txt, ports, JS Secrets, Threat Intel, Infostealer/Leaks, Wayback snapshots/availability/save, **Shodan DNS**, **Shodan Hosts**;
  - **IP** → geolocation, ports, domains on IP, Threat Intel, **Shodan Host**, **Shodan Honeyscore**, IP Security, **IP2Location.io lookup**;
  - **Organization** → GitHub profile/repositories, Bluesky/Mastodon, **Telegram Lookup**, web search, **Shodan Hosts**;
  - **Email** → IntelX, Registered Accounts, Infostealer/Leaks, HIBP, GitHub code search;
  - **Phone** → parsing, reverse lookup, leaks, 7tel caller ID, **To Telegram Profile** (MTProto contact import);
  - **Telegram Profile** → public account fields, **Owned Gifts** (visible gifts with comments and their sender accounts attached as `gifted_by` children, forming Profile → Gift → Giver), **To Groups** (TgScan/bot lookup), **To IP** (public WebRTC candidates through `py-tgcalls`/`ntgcalls`) and web search;
  - **MAC** → geolocation via Yandex/Apple/Google/Microsoft/Mylnikov; vendor resolution via MAC Vendors (`Organization` / `assigned_to`);
  - **Geolocation** → Sun/Shadow, Nearby Disasters (GDACS), NASA FIRMS wildfires, location report;
  - **Photo / Document** → EXIF/metadata, GPS (Photo), steganography, Search4Faces (Photo), VirusTotal, web search;
  - **URL** → host resolution, HTTP headers, WAF detection, reputation, Wayback snapshots, web search;
  - **ASN / Netblock** → Shodan host pivots, CIDR-to-IP expansion (Netblock), web search;
  - **Port / Service** → Shodan host pivots by port/product, web search;
  - **Certificate** → Certificate Transparency domains, web search;
  - **Hash** → VirusTotal hash lookup, web search;
  - **SocialMedia** → Bluesky/Mastodon, Instagram, GitHub, **Telegram Lookup**, web search;
  - **Device** → Shodan host, port scan, domains on IP, web search;
  - **Event / Vehicle** → web search;
  - **Malware** → Shodan exploits, web search;
  - **Nameserver** → DNS records, IP resolution, WHOIS, web search;
  - **Phrase** → web search, Shodan search, Infostealer/Leaks;
  - **Passport / Crypto / Custom** → web search (Custom also exposes **Telegram Lookup**, **Telegram ID → Username**, **Check Telegram Bot Token**, inverse Shadow Search from sun/shadow ratio and bearing, **Shodan Search** and **Shodan Exploits**).
  - **Telegram Channel / Group / Profile / Referral / Photo / Sticker Set** → the Telegram transforms above; **Photo** also offers **To OS** for JPEG compression fingerprinting. Unauthenticated or unavailable MTProto operations return a short explanatory status instead of failing the graph.
- **Custom transforms** — plugins are loaded automatically from `~/.skyfall/transforms/*.py`; see [Custom Graph Transforms](#custom-graph-transforms) below.
- Persistence: JSON (`to_dict`/`from_dict`, `save_to_json`/`load_from_json`).

### Entity Resolution

SkyFall can collapse duplicate entities produced by transforms, imports and manual edits. The engine lives in `src/modules/entity_resolution.py` (Qt-free) and is shared by the canvas, the graph bridge and MCP.

- **Normalisation** — Unicode NFKC, case/whitespace folding, Cyrillic→Latin transliteration, phone canonicalisation, URL masking, and labelled key/value extraction (`Email:`, `Phone:`, `Телефон:`, `Почта:`, etc.). Identifier types are compared independently so an email is never matched against a phone number.
- **Matching** — exact identifiers (email, phone, username, domain, IP, URL, hash) plus name/content similarity with blocking and complete-link clustering. Different entity types never match; `Person`/`Organization`/`Custom` titles with the same token set (including word-order variants such as `Ivan Petrov` / `Petrov Ivan`) are treated as the same identity.
- **Conservative automation** — high-confidence groups are merged automatically; medium-confidence candidates are collected in **Find Duplicate Entities…** for analyst review (`src/ui/entity_resolution_dialog.py`). The thresholds live in the resolution config (`auto_threshold`, `review_threshold`, weights).
- **Merge semantics** — titles and previous aliases become `aliases`, removed records become `merged_from`, evidence/content are unioned, and a `resolution` metadata block records score/reasons/time. Edges are rewired onto the surviving node, duplicate edges are collapsed, and self-loops created by a merge are dropped. The surviving node is chosen by edge degree, evidence and content. A whole merge batch is a single undo step.
- **Automatic pass** — after every transform batch `graph_transform_controller` runs the high-confidence pass (unless disabled via **Graph → Auto-resolve after Transforms**); only nodes that still exist are re-selected afterwards.
- **Agent access** — `skyfall_graph_find_duplicates` and `skyfall_graph_merge_duplicates` expose the same behaviour to MCP clients through the graph bridge.

### Custom Graph Transforms

SkyFall's transform system is modular: the graph controller only handles node
creation, layout and undo grouping, while transform discovery lives in
`src/transforms/`. Built-in transforms and user plugins share the same
`TransformDef` API and appear in the same `Ctrl+T` picker.

#### Plugin directory and lifecycle

- Default directory: `~/.skyfall/transforms/`.
- Override for development or portable setups:
  ```bash
  export SKYFALL_TRANSFORMS_DIR=/path/to/transforms
  ```
- On first launch SkyFall creates the directory and a `README.md` template.
- Every top-level `*.py` file is loaded. Files whose names start with `_` are
  ignored, as are subdirectories.
- The directory is checked at most once every two seconds. Adding, editing or
  removing a plugin updates the transform picker without restarting SkyFall.
- A broken plugin is logged as a warning and skipped. Other plugins and all
  built-in transforms continue to work.
- A ready-to-copy example is shipped in `examples/transforms/example_transform.py`.

#### Plugin contract

A plugin must define one of the following:

- a module-level `TRANSFORMS` list of `TransformDef` objects;
- a `get_transforms()` function returning such a list.

Minimal example:

```python
from src.transforms import ChildNodeDef, TransformDef, TransformResult


def lookup(value, modules):
    # ``value`` is selected from the graph node (title or content).
    # ``modules`` provides SkyFall's module objects.
    del modules
    return TransformResult(
        children=[
            ChildNodeDef(
                title=f"Result for {value}",
                entity_type="Custom",
                content="Details produced by the plugin.",
                evidence=["https://example.com/source"],
            )
        ],
        content=f"Lookup finished for {value}",
    )


TRANSFORMS = [
    TransformDef(
        name="My Custom Transform",
        description="What this transform does",
        input_types=["Domain", "IP", "Custom"],
        output_type="Custom",
        relationship="related_to",
        handler=lookup,
    )
]
```

The same plugin can expose a factory instead of a constant list:

```python
def get_transforms():
    return [TransformDef(...)]
```

#### `TransformDef` fields

| Field          | Required | Default      | Meaning                                                                            |
| -------------- | -------- | ------------ | ---------------------------------------------------------------------------------- |
| `name`         | yes      | —            | Unique label shown in the transform picker.                                        |
| `description`  | no       | `""`         | Short explanation shown next to the name.                                          |
| `input_types`  | yes      | —            | Entity types for which the transform is offered.                                   |
| `output_type`  | no       | `Custom`     | Entity type used for generated child nodes when no explicit children are returned. |
| `relationship` | no       | `related_to` | Edge type applied to generated child nodes.                                        |
| `handler`      | yes      | —            | Callable `(value, modules) -> result`; may be sync or async.                       |
| `use_content`  | no       | `False`      | Pass the full node content instead of the title-derived value.                     |

Supported entity types are `Person`, `Domain`, `IP`, `Email`, `Phone`, `MAC`,
`Username`, `Crypto`, `Organization`, `Passport`, `Photo`, `Geolocation`, `URL`,
`ASN`, `Netblock`, `Port`, `Service`, `Certificate`, `Hash`, `SocialMedia`,
`Device`, `Event`, `Document`, `Vehicle`, `Malware`, `Nameserver`, `Phrase` and
`Custom`. Relationship names use the same vocabulary as the rest of the graph:
`owns`, `registered_at`, `resolved_to`, `member_of`, `located_at`,
`communicates_with`, `associated_with`, `works_at`, `created_by`, `attends`,
`hosted_by`, `linked_to`, `related_to`, `archived_at`, `subdomain_of`,
`contains`, `has_port`, `runs`, `serves`, `secured_by`, `issued_by`,
`issued_to`, `signed_by`, `registered_by`, `aliases`, `mentions`,
`participates_in`, `assigned_to`, `delegated_to` and `redirects_to`.

#### Handler contract

```python
def handler(value: str, modules: dict):
    ...
```

`value` is the normalized node input used by built-in transforms:

- `Domain`, `IP`, `Email`, `Phone`, `MAC` and `Crypto` extract the matching
  value from the node title/content;
- `Photo` resolves a local file path from the title, content or evidence;
- other entity types use the node title, falling back to content.

`modules` exposes the same objects used by built-in transforms. Common keys
include `domain_analyzer`, `username_search`, `maigret_search`,
`reddit_osint`, `phone_search`, `mac_location`, `mail_search`,
`email_accounts`, `social_search`, `leak_search`, `geo_analysis`,
`archive_search`, `github_search`, `shodan_search`, `file_analyzer`,
`steg_analyzer`, `search4faces`, `dorks_search_engine`,
`blockchain_search`, `email_header_analyzer`, `tg_analyzer` and `settings`.
Use `modules.get("name")` and handle a missing module gracefully.

Handlers should not block the UI thread. For network work, either use an
`async def` handler with `await` or delegate blocking calls to
`asyncio.to_thread` / `run_in_executor`.

The runner accepts these return values:

- `TransformResult` — full control over children, content and evidence;
- `ChildNodeDef` or a list of `ChildNodeDef` — generated children;
- a string — displayed as transform content;
- a mapping with `children`, `content` and/or `evidence` keys;
- `None` — no output.

Generated children are connected to the selected node, arranged in an arc and
selected as one undo step. Multi-node execution only offers transforms common
to every selected entity type; results from all nodes are grouped into a
single undo step.

#### Reloading, duplicates and troubleshooting

- Plugin transforms are appended after built-ins for each entity type.
- If a plugin uses the same `(entity type, name)` as a built-in transform, the
  built-in wins and a warning is logged.
- Use the SkyFall log (`~/.skyfall/logs/`) to diagnose load errors, import
  failures and invalid return values.
- A plugin may be reloaded explicitly from Python:
  ```python
  window.graphTransformController.reload_plugins()
  ```
- Test a plugin by dropping it into the plugin directory and opening
  `⚡ Transforms → Search Transforms…` (`Ctrl+T`) on a node of a supported type.

> **Security.** Transform plugins are ordinary Python code executed with
> SkyFall's permissions. Only install plugins you trust. Review third-party
> plugin code before adding it to `~/.skyfall/transforms/`.

---

## MCP Servers

### SkyFall MCP Server (`src/skyfall_mcp_server.py`) — 184 tools

FastMCP server: `--host 127.0.0.1 --port 9877`, transports `stdio`/`sse`. Started/stopped from the Settings tab (MCP button) or via `McpController`.

**Authorization (required).** The server always requires the header `Authorization: Bearer <token>` and responds `401` otherwise. The token is stored in `~/.skyfall/mcp_token` (`0600` permissions, generated/loaded automatically). When running the standalone server, the token can be supplied via the `SKYFALL_MCP_TOKEN` environment variable.

**Domains / IP (26):** IP, domains on IP, DNS, WHOIS and history, reverse WHOIS (target and raw query), DNS history, timeline, IP security, SSL, headers, web stack, NMAP, WAF, malware/reputation, threat intel, JS secrets, subdomains, robots.txt, security.txt, social tags, cookies, Certificate Transparency, host discovery and IP2Location.io.

**Shodan (24):** info, my IP, host lookup, search/count/facets/filters/tokens, community queries, DNS domain info, honeyscore, exploit search/count, on-demand scans and status, alerts (list/create/edit/delete, triggers, notifiers) and the API catalog.

**Username (3):** Sherlock-like search (`skyfall_username_search`), maigret (`skyfall_maigret_search`), cross-check of both engines with match confirmation (`skyfall_username_merged`).

**Social (6):** combined Bluesky + Mastodon search, Instagram profile, Bluesky profile/search, Mastodon lookup/search.

**Reddit (8):** `skyfall_reddit_report` (aggregated profile from the Arctic Shift + PullPush archives), `skyfall_reddit_posts`, `skyfall_reddit_comments`, `skyfall_reddit_removed` (removed by moderators/author), `skyfall_reddit_identifiers` (email, crypto, Telegram, domains, mentions, exposure score), `skyfall_reddit_activity` (histogram by hour/day/month + timezone), `skyfall_reddit_affiliations` (top subreddits, technologies), `skyfall_reddit_archive_search` (full-text archive search). Reports are cached for 15 minutes.

**Email (6):** IntelX, HIBP, combined, `.eml` file parsing, pasted header parsing, account search by email (Gravatar/Microsoft/… + holehe).

**Leaks / infostealers (5):** `skyfall_leak_check` (Hudson Rock + LeakCheck + HIBP + Dehashed), `skyfall_infostealer_search` (Hudson Rock), and individual LeakCheck, HIBP and Dehashed queries.

**Telegram (14):** OSINT username→ID, ID→username and bot-token validation; Analyzer channel listing, graph build (optional GUI import), blocking run and background jobs; Downloader and avatar jobs; job list/status/cancel. Requires `tg_api_key` + `telegram_api_hash` and an authorized Telethon session in `~/.skyfall/data`.

**Geo (5):** `skyfall_geo_sun_shadow` (sun/shadow), `skyfall_shadow_geolocate` (reverse coordinate lookup), `skyfall_firms_fires` (NASA fires, requires `firms_map_key`), `skyfall_gdacs_disasters` (GDACS) and `skyfall_geo_report` (combined sun/shadow + FIRMS report).

**Archive (6):** `skyfall_archive_url` (Wayback + archive.today), `skyfall_archive_availability`, `skyfall_archive_today`, `skyfall_archive_check`, `skyfall_archive_snapshots` (CDX), `skyfall_archive_save` (archiving).

**Phones (5):** parsing, reverse lookup, leaks, full, 7tel.

**GitHub (6):** user, repo, commits, emails, secrets, dork.

**Blockchain (1):** transaction search across 10 networks.

**MAC (2):** geolocation by providers and vendor/OUI lookup.

**Wi-Fi (5):** search the configured local WiGLE database by BSSID or SSID (password fields omitted), plus public Wi-Fi Map search by place, bounding box, SSID and worldwide sample.

**Camera Inventory (1):** load and filter the public camlist.net camera inventory, with local JSON input and 30-minute cache control.

**IP Logger (6):** list/select page templates, start/stop the HTTP server, status and captured hits.

**Proxy / Downloads (5):** list/get/save proxies, read the system proxy, and download files, GitHub repositories or YouTube media through `DownloadManager`.

**Files (5):** info, metadata, VirusTotal, tail-data, strings.

**Metadata (2):** list supported extensions and strip metadata from images, PDF, DOCX, MP3/FLAC, XLSX, ZIP, PPTX, ODT/ODS, EPUB and RTF (optional `.bak` backup).

**Steganography (6):** lsb, spectral, eoi, tail, ela, full.

**Dorking (3):** search via DuckDuckGo/SearXNG, list bundled categories and read dorks from a category.

**Graph (18, require a running GUI + graph bridge on 127.0.0.1:9878):** `skyfall_graph_build` (batch node/edge creation with refs and automatic placement), `skyfall_graph_layout` (re-arrange + frame the canvas), add/update/remove/move node, add/remove edge, get, summary, get_node, clear, file import (JSON/GraphML/GEXF/CSV), export PNG/SVG, `skyfall_graph_find_duplicates`, `skyfall_graph_merge_duplicates`, and `skyfall_graph_transforms` / `skyfall_graph_run_transform` (list and execute built-in or plugin transforms, materialising results as child nodes).

The graph tools follow a small rule set: entity types and relationships are normalised (with synonym mapping), `add_node` deduplicates by `(entity_type, title)` and merges content, nodes are positioned automatically (around `anchor_id` when given), duplicate edges are merged, and self-loops are rejected. Call `skyfall_graph_summary` before editing an existing graph.

**Cases (10):** list cases (`skyfall_cases_list`), case contents (`skyfall_case_get`), create a case with standard category folders (`skyfall_case_create`), save text into a category (`skyfall_case_save`, also recorded in `case.db`), and read a saved file (`skyfall_case_read`); in addition `skyfall_case_current` (case open in the GUI), `skyfall_case_open` (open a case in the GUI, or switch it through the case bridge), `skyfall_case_results` (structured results with paging), `skyfall_case_search` (FTS5 across results and indexed panel snapshots) and `skyfall_case_export` (zip a case).

**Settings (2):** read settings (secrets masked by default) and update/persist them, including `mcp_auth_required` (takes effect after restarting SkyFall; disabling auth lets any local process call MCP tools).

**Faces (1):** search by photo via search4faces.

Resources: `skyfall://modules` (tool overview), `skyfall://settings` (masked keys).

### Graph Bridge (`src/graph_bridge.py`)

TCP bridge `127.0.0.1:9878`, protocol: 4-byte length prefix (big-endian) + JSON. Actions: `add_node`, `add_edge`, `get_graph`, `get_node`, `update_node`, `move_node`, `remove_node`, `remove_edge`, `clear_graph`, `graph_summary`, `find_duplicates`, `merge_duplicates`, `build_graph`, `import_dict`, `apply_layout`, `fit_view`, `export_image`, `list_transforms`, `run_transform`, `case_current`, `case_open`. All operations are marshaled to the GUI thread via a Qt signal (thread-safe); transform handlers run in the bridge worker thread and only the resulting child nodes are created on the GUI thread. Every request must contain a `token` (the shared token from `~/.skyfall/mcp_token`); requests without a valid token are rejected (`{"error": "unauthorized"}`).

---

## Code Structure

```
main.py                     — entry point, UI loading, module/controller initialization
setup_telegram.py           — Telegram session authorization
logger_setup.py             — logger setup (loguru)
src/
  connectors.py             — binding Qt signals to controllers
  case_manager.py           — case lifecycle, debounced autosave, graph persistence, report data
  case_registry.py          — case manifest/registry, current case, path resolution, zip export
  case_store.py             — per-case SQLite storage (runs, results, evidence, notes, FTS5)
  result_bus.py             — ModuleResult dataclass + shared result bus
  modules/registry.py       — single module/panel/category registry
  security.py               — settings encryption and the shared MCP/bridge token
  mcp_controller.py         — MCP server lifecycle + graph bridge
  graph_bridge.py           — TCP bridge for the GUI graph for MCP
  context_menus.py          — context menus (dorks)
  shortcuts.py              — global hotkeys
  utils.py                  — list filtering, text highlighting
  searxng_search.py         — local SearXNG client
  modules/                  — data collection (UI-independent)
    ip_logger.py            — IP LOGGER HTTP site + hit logger (templates, beacon, PROXY, public IP)
    ip_logger_privilege.py  — native elevation for privileged ports (pkexec / UAC / osascript)
    ip_logger_forwarder.py  — elevated TCP relay that adds the PROXY protocol header
    entity_resolution.py    — identifier normalisation, duplicate matching and graph merging
    js_secrets.py           — JS scan for keys/secrets/endpoints (Web)
    threat_intel.py         — AbuseIPDB/GreyNoise/ThreatFox/URLHaus aggregator
    whois_freaks.py         — WhoisFreaks WHOIS history + reverse WHOIS client
    email_accounts.py       — where the email is registered (Gravatar/Microsoft/… + holehe)
    social_search.py        — username search on Bluesky, Mastodon, Instagram
    shodan_search.py        — async Shodan API client (hosts, search, DNS, exploits, scans, alerts)
    reddit_osint.py         — Reddit archival OSINT (Arctic Shift + PullPush, OAuth live profile)
    leak_search.py          — leaks and infostealers (Hudson Rock, LeakCheck, HIBP, Dehashed)
    mac.py                  — MAC/BSSID geolocation across 5 providers and MAC vendor/OUI lookup
    geo_analysis.py         — sun/shadow (suncalc), fires (NASA FIRMS), disasters (GDACS)
    archive_search.py       — web archives (Wayback Machine, archive.today)
    tg/                     — Telegram package: db, models, proxy, throttler,
                              client_manager, session_manager, users, cache, extractors, state
  controllers/              — per-tab UI logic (graph_entity_controller: duplicate detection & merging)
  transforms/               — transform API, built-in registry and plugin loader
  libs/                     — graph_lib (graph), graph_panel (palette)
  ui/                       — setup_ui, drop_widget, output_formatter, s4f_result_widget,
                              entity_resolution_dialog (review)
resources/                  — form.ui, QSS themes, fonts, icons
data/                       — dorks.json, dorks.xml, username_data.json
thirdparty/txfetch/         — vendored transaction search library
```

---

## Data and Storage

- **`~/.skyfall/`**: `settings.json` (settings/keys; sensitive values are encrypted), `secret.key` (encryption key, `0600`), `mcp_token` (bearer token for MCP/bridge, `0600`), `cases.json` (global case registry and current case), `cases/` (new investigation cases), `proxies.txt`, `logs/`, `data/` (legacy cases and fallback storage, `SkyFall_TG.db`, `SkyFall_TG_media/`, graphs), `transforms/` (custom transform plugins and their README template), `data/www_templates/` (HTML sites served by the IP LOGGER).
- **Per-case `<case>/`**: `case.json` (manifest), `case.db` (SQLite source of truth with WAL + FTS5), timestamped Markdown in category folders, `graph/graph.json` plus snapshots, `reports/`, `telegram/`, `downloads/` and `files/`. The legacy `~/.skyfall/data` layout is still readable and is imported into `case.db` when a case is adopted.
- **`data/dorks.json`** — 14 categories, ~7,944 dorks. **`data/dorks.xml`** — the original GHDB database.
- **`data/username_data.json`** — 481 site specifications for username search (URL templates, error codes, regex).
- **`resources/form.ui`** — UI (5499 lines), loaded at runtime.
- **Telegram DB** — SQLite `SkyFall_TG.db`: tables `channels`, `users`, `posts`, `discussions`, `members`, `links`.

---

## External Services (Summary)

| Service                                                             | Where used                                                                                           | Key required                                        |
| ------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------- | --------------------------------------------------- |
| Telegram MTProto                                                    | downloader/analyzer                                                                                  | API ID/Hash + session                               |
| IntelX public API                                                   | email, phone leaks, username                                                                         | `intelligent_x_api_key`                             |
| Have I Been Pwned                                                   | email                                                                                                | `hibp_api_key`                                      |
| VirusTotal API v3                                                   | domains, files                                                                                       | `virustotal_api_key`                                |
| Google Safe Browsing                                                | domain reputation                                                                                    | `google_safe_api_key`                               |
| ipinfo.io / ipapi.co / ip-api.com                                   | IP geolocation (multi-provider consensus)                                                            | ipinfo — optional                                   |
| IP2Location.io                                                      | IP geolocation, ASN, proxy/fraud signals (threat intel, Infra/Security tabs, email origin IP, graph) | optional (keyless 1,000/day; free key 50,000/month) |
| api.ipify.org / ifconfig.me / icanhazip.com                         | IP LOGGER: detect the router's public IP for the external link                                       | no                                                  |
| GitHub REST API                                                     | search                                                                                               | `github_token`                                      |
| Shodan API                                                          | hosts, search, DNS, exploits, scans, alerts                                                          | `shodan_api_key`                                    |
| NumVerify / AbstractAPI                                             | phones                                                                                               | `numverify` / `abstractapi`                         |
| 7tel.ru                                                             | phones (reviews)                                                                                     | no                                                  |
| search4faces.com                                                    | faces                                                                                                | no                                                  |
| Yandex / Apple / Google / Microsoft / Mylnikov                      | MAC geolocation                                                                                      | no                                                  |
| api.macvendors.com                                                  | MAC vendor/OUI lookup                                                                                | no                                                  |
| crt.sh                                                              | Certificate Transparency                                                                             | no                                                  |
| Shodan InternetDB / HackerTarget                                    | domains on IP                                                                                        | no                                                  |
| AbuseIPDB                                                           | IP reputation (threat intel, malware aggregator)                                                     | `abuseipdb_api_key`                                 |
| GreyNoise community                                                 | scanner background noise/RIOT (threat intel)                                                         | no (key is optional)                                |
| WhoisFreaks                                                         | WHOIS history + reverse WHOIS (registrant pivots)                                                    | `whoisfreaks_api_key`                               |
| ThreatFox (abuse.ch)                                                | IOC check of IP/domain                                                                               | no                                                  |
| URLHaus (abuse.ch)                                                  | malicious URLs of a host                                                                             | no                                                  |
| AlienVault OTX                                                      | passive DNS → subdomains                                                                             | no                                                  |
| AnubisDB (jldc.me)                                                  | subdomains                                                                                           | no                                                  |
| CRDF Labs                                                           | domain reputation (fallback)                                                                         | no                                                  |
| DuckDuckGo (ddgs)                                                   | dorks, subdomains                                                                                    | no                                                  |
| SearXNG (local)                                                     | dorks                                                                                                | no                                                  |
| txfetch (TronGrid/Etherscan/BscScan/TonAPI/Helius)                  | blockchain                                                                                           | yes                                                 |
| Maigret                                                             | username                                                                                             | no                                                  |
| Gravatar / Microsoft / Mozilla / ProtonMail / Duolingo / Twitter(X) | registered accounts (email)                                                                          | no                                                  |
| holehe                                                              | registered accounts, ~120 sites                                                                      | no                                                  |
| Hudson Rock Cavalier                                                | infostealer logs (email/username/domain)                                                             | no                                                  |
| LeakCheck                                                           | leaks (public endpoint / API v2)                                                                     | optional (`leakcheck_api_key`)                      |
| Dehashed                                                            | leaks                                                                                                | yes (`dehashed_email` + `dehashed_api_key`)         |
| Bluesky (AT Protocol public AppView)                                | Social: username                                                                                     | no                                                  |
| Mastodon (instance ActivityPub API)                                 | Social: username                                                                                     | no                                                  |
| Instagram (instaloader)                                             | Social: username                                                                                     | no                                                  |
| suncalc                                                             | Geo: sun/shadow (locally)                                                                            | no                                                  |
| NASA FIRMS                                                          | Geo: active fires                                                                                    | yes (`firms_map_key`)                               |
| GDACS                                                               | Geo: disasters                                                                                       | no                                                  |
| Wayback Machine (availability/CDX/save)                             | Archive                                                                                              | no                                                  |
| archive.today (archive.ph)                                          | Archive                                                                                              | no                                                  |

**License:** MIT (see `LICENSE`, `THIRD_PARTY_NOTICES.md`).
