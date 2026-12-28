<div align="center">

# `SkyFall Project`

`! For educational purposes only !`

<img src="resources/img.png" width="95%" />

<br/>

<p align="center" style="max-width: 500px">
<picture><source media="(prefers-color-scheme: dark)" srcset="https://www.shieldcn.dev/github/stars/Nighty3098/SkyFall.svg?variant=secondary&amp;mode=dark&amp;theme=grey&amp;font=geist"><img alt="GitHub Stars" src="https://www.shieldcn.dev/github/stars/Nighty3098/SkyFall.svg?variant=secondary&amp;mode=light&amp;theme=grey&amp;font=geist"></picture>
<picture><source media="(prefers-color-scheme: dark)" srcset="https://www.shieldcn.dev/github/forks/Nighty3098/SkyFall.svg?variant=secondary&amp;mode=dark&amp;theme=grey&amp;font=geist"><img alt="GitHub Forks" src="https://www.shieldcn.dev/github/forks/Nighty3098/SkyFall.svg?variant=secondary&amp;mode=light&amp;theme=grey&amp;font=geist"></picture>
<picture><source media="(prefers-color-scheme: dark)" srcset="https://www.shieldcn.dev/github/last-commit/Nighty3098/SkyFall.svg?variant=secondary&amp;mode=dark&amp;theme=grey&amp;font=geist"><img alt="Last commit" src="https://www.shieldcn.dev/github/last-commit/Nighty3098/SkyFall.svg?variant=secondary&amp;mode=light&amp;theme=grey&amp;font=geist"></picture>
<picture><source media="(prefers-color-scheme: dark)" srcset="https://www.shieldcn.dev/github/open-issues/Nighty3098/SkyFall.svg?variant=secondary&amp;mode=dark&amp;theme=grey&amp;font=geist"><img alt="Open issues" src="https://www.shieldcn.dev/github/open-issues/Nighty3098/SkyFall.svg?variant=secondary&amp;mode=light&amp;theme=grey&amp;font=geist"></picture>
<picture><source media="(prefers-color-scheme: dark)" srcset="https://www.shieldcn.dev/github/closed-issues/Nighty3098/SkyFall.svg?variant=ghost&amp;mode=dark&amp;theme=green&amp;font=geist"><img alt="Closed issues" src="https://www.shieldcn.dev/github/closed-issues/Nighty3098/SkyFall.svg?variant=ghost&amp;mode=light&amp;theme=green&amp;font=geist"></picture>
<picture><source media="(prefers-color-scheme: dark)" srcset="https://www.shieldcn.dev/github/open-prs/Nighty3098/SkyFall.svg?variant=secondary&amp;mode=dark&amp;theme=grey&amp;font=geist"><img alt="Open PRs" src="https://www.shieldcn.dev/github/open-prs/Nighty3098/SkyFall.svg?variant=secondary&amp;mode=light&amp;theme=grey&amp;font=geist"></picture>
<picture><source media="(prefers-color-scheme: dark)" srcset="https://www.shieldcn.dev/github/ci/Nighty3098/SkyFall.svg?variant=secondary&amp;mode=dark&amp;theme=grey&amp;font=geist"><img alt="CI" src="https://www.shieldcn.dev/github/ci/Nighty3098/SkyFall.svg?variant=secondary&amp;mode=light&amp;theme=grey&amp;font=geist"></picture>
<picture><source media="(prefers-color-scheme: dark)" srcset="https://www.shieldcn.dev/github/license/Nighty3098/SkyFall.svg?variant=ghost&amp;mode=dark&amp;theme=green&amp;font=geist"><img alt="License" src="https://www.shieldcn.dev/github/license/Nighty3098/SkyFall.svg?variant=ghost&amp;mode=light&amp;theme=green&amp;font=geist"></picture>
</p>

<br />

**Desktop OSINT investigation toolkit**

Domain, Telegram, username, email, Reddit, phone, MAC, social, leaks, geo,
archive, blockchain, file and image analysis wired into an interactive
relationship graph and MCP
server so agents can drive the tools.

<br />

## Install:

```bash

curl -fsSL https://raw.githubusercontent.com/Nighty3098/SkyFall/main/install.sh | bash

```

```

Invoke-RestMethod -Uri "https://raw.githubusercontent.com/Nighty3098/SkyFall/main/install.ps1" | Invoke-Expression

```

<br />

[Full feature documentation](./DOC.md) · [License (MIT)](./LICENSE) · [Issues](https://github.com/Nighty3098/SkyFall/issues)

<br /><br />

</div>

## `FEATURES`

| Module                | What it does                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     |
| --------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Web / Domain**      | 16-step domain recon: IP + geolocation, DNS, WHOIS, SSL/TLS, headers + WAF, robots.txt, security.txt, cookies, social tags, subdomains (passive + brute), Certificate Transparency, ports (NMAP), threat intel (AbuseIPDB/GreyNoise/IPGeolocation.io/IP2Location.io/ThreatFox/URLHaus), reputation aggregator (VirusTotal/Google Safe Browsing/CRDF/AbuseIPDB/GreyNoise/IPGeolocation.io/IP2Location.io/ThreatFox/URLHaus), JS secrets scan, domains on IP (PTR/Shodan InternetDB/HackerTarget); separate **WHOIS** tab runs WHOIS history + historical DNS + investigation timeline + reverse WHOIS (WhoisFreaks, optional key) |
| **Telegram**          | Channel/group collection via MTProto into SQLite (posts, members, links, media, avatars) + analyzer that builds a relationship graph and exports GraphML/GEXF/JSON/CSV/PNG/HTML/Obsidian                                                                                                                                                                                                                                                                                                                                                                                                                                         |
| **Username**          | Maigret (~510 sites) + a Sherlock-style engine (~481 sites) with WAF detection; links confirmed by both engines are flagged ✅ at the top, single-engine hits are grouped by source                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| **Mail**              | IntelX search, Have I Been Pwned, `.eml`/header analyzer (SPF/DKIM/DMARC, Received chain, IP geolocation, verdict), and registered-accounts discovery (Gravatar/Microsoft/Mozilla/ProtonMail/Duolingo/Twitter + a `holehe` sweep of ~120 sites)                                                                                                                                                                                                                                                                                                                                                                                  |
| **Social**            | Username lookup on open networks — Bluesky (AT Protocol), Mastodon (ActivityPub) and Instagram (`instaloader`); profile, bio, followers/posts, plus handle matches                                                                                                                                                                                                                                                                                                                                                                                                                                                               |
| **Reddit**            | Archival profile OSINT from Arctic Shift + PullPush queried concurrently (no keys): posts/comments merged by id and classified live/removed/deleted, activity histograms + timezone estimate, PII exposure score, top subreddits and technologies, extracted identifiers; optional OAuth live profile                                                                                                                                                                                                                                                                                                                            |
| **Leaks**             | Leak & infostealer search by email/username/domain: Hudson Rock infostealer logs (no key), LeakCheck, Have I Been Pwned, Dehashed                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                |
| **Geo**               | Sun/shadow geometry and inverse shadow geolocation (local `suncalc`), NASA FIRMS active fires, GDACS disaster alerts                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             |
| **Archive**           | Wayback Machine (closest snapshot, CDX listing, on-demand save) and archive.today checks                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         |
| **GitHub**            | User, repo, commit, email and secret scanning (~240 patterns) over the REST API with multi-token rotation                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                        |
| **Shodan**            | Host lookup, full-text search + facets, count, DNS records, honeyscore, exploit database, on-demand scans, alerts and API catalog — plus one-click graph export and graph transforms                                                                                                                                                                                                                                                                                                                                                                                                                                             |
| **Phone**             | Parse/validate (phonenumbers), reverse lookup (NumVerify/AbstractAPI), leaks (IntelX), reviews (7tel.ru)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         |
| **MAC**               | BSSID geolocation via Yandex/Apple/Google/Microsoft/Mylnikov with a map, plus MAC vendor (OUI) lookup and an Organization node in the Graph                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| **IP Logger**         | Serves an HTML "trap" site on a chosen port and logs every visitor: real client IP (PROXY protocol + X-Forwarded-For spoofing protection), geolocation, ISP/ASN, user-agent, referrer and browser details; templates from `src/templates` / `~/.skyfall/data/www_templates`, privileged ports below 1024 opened through the native admin prompt, dual-stack IPv4/IPv6, a public-IP link and a Leaflet hit map                                                                                                                                                                                                                    |
| **Blockchain**        | Find transactions by indirect data (time, amount, memo) across Tron, TON, Ethereum, BSC, Base, Solana, BTC, LTC, DOGE, BCH                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| **Steganography**     | LSB counts + chi-square, FFT spectral analysis, end-of-file payloads, tail-data detection, ELA heatmap                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                           |
| **Files**             | Metadata + hashes, printable strings, VirusTotal, GPS map, and metadata cleaning (many formats)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| **Public camera map** | Map of public cameras                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                            |
| **WI-FI map**         | A map showing access points with the option to upload a WiGLE CSV/JSON/SQLite database; common variations in column names are supported                                                                                                                                                                                                                                                                                                                                                                                                                                                                                          |
| **Search4Faces**      | Reverse face search (VK photos)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| **Dorking**           | ~7,900 Google dorks in 14 categories via DuckDuckGo or a local SearXNG                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                           |
| **Graph**             | 28 entity types, 30 relation types, drag-and-drop palette, type-specific circular nodes with image previews, Shift-drag connections, dotted canvas, Fit View, transforms that enrich nodes via the modules above (incl. Reddit OSINT, merged username, leaks, archive, geo, Shodan, MAC geolocation/vendor), **custom transform plugins from `~/.skyfall/transforms`**, agent-friendly build via MCP (dedup + auto-placement), shortest path / centrality / community detection, JSON + image export                                                                                                                                                                            |
| **MCP**               | 184 tools over stdio/SSE so AI agents can drive the modules, including Shodan, camera inventory, Telegram OSINT/analyzer/downloader, IP Logger, proxy/download controls, metadata cleaning, graph transforms, cases and settings; bearer-token auth (always required) and a token-protected graph bridge on `127.0.0.1:9878`                                                                                                                                                                                                                                                                                                                           |
| **Cases**             | Investigation workspace under `~/.skyfall/cases/` with `case.json` manifests, per-case SQLite storage (`case.db`: runs, results, evidence, notes, events, FTS5 search), automatic per-module Markdown autosave, recent-cases menu, per-case graph snapshots and Telegram storage, plus shared GUI/MCP case tools and zip export                                                                                                                                                                                                                                                                                                  |

> Detailed per-tab reference, settings and API keys: [`DOC.md`](./DOC.md).

## `IP LOGGER`

Serves an HTML "trap" site on a chosen port and logs every visitor. Drop your own pages into `src/templates/` or `~/.skyfall/data/www_templates/`, pick one in the **site selector**, and a tracking beacon is injected into the page automatically.

- **Client address** — the real TCP peer is logged by default; `X-Forwarded-For` / `X-Real-IP` are honoured only when the immediate peer is a configured trusted proxy.
- **Privileged ports (<1024)** — a small elevated helper (native `pkexec` / UAC / `osascript` prompt) owns the low port and relays with the **PROXY protocol**, so the real client IP survives the relay.
- **Dual-stack** — non-privileged binds listen on IPv4 **and** IPv6; the router's public IP is detected and shown as an external link.
- **Debug panel** — per-hit geolocation, ISP/ASN, user-agent, referrer, browser details (screen, timezone, language) and proxy headers, plus a Leaflet hit map.

## `CUSTOM GRAPH TRANSFORMS`

SkyFall automatically loads graph transform plugins from `~/.skyfall/transforms/*.py`. The directory and a `README.md` template are created on first launch; override the path with `SKYFALL_TRANSFORMS_DIR` if needed. Plugins appear in the same `Ctrl+T` transform picker as built-ins, and the directory is refreshed automatically when a file changes.

```python
from src.transforms import ChildNodeDef, TransformDef, TransformResult


def lookup(value, modules):
    # value: node title/content, modules: SkyFall module objects
    del modules
    return TransformResult(
        children=[
            ChildNodeDef(
                title=f"Result for {value}",
                entity_type="Custom",
                content="Details produced by the plugin.",
            )
        ]
    )


TRANSFORMS = [
    TransformDef(
        name="My Custom Transform",
        description="What this transform does",
        input_types=["Domain", "IP", "Custom"],
        handler=lookup,
    )
]
```

- A plugin must expose `TRANSFORMS` or a `get_transforms()` function returning `TransformDef` objects.
- Handlers receive `(value, modules)` and may be synchronous or asynchronous.
- Handlers may return `TransformResult`, `ChildNodeDef`(s), a string, a mapping with `children`/`content`/`evidence`, or `None`.
- Supported input types: `Person`, `Domain`, `IP`, `Email`, `Phone`, `MAC`, `Username`, `Crypto`, `Organization`, `Passport`, `Photo`, `Geolocation`, `URL`, `ASN`, `Netblock`, `Port`, `Service`, `Certificate`, `Hash`, `SocialMedia`, `Device`, `Event`, `Document`, `Vehicle`, `Malware`, `Nameserver`, `Phrase`, `Custom`.
- Broken plugins are logged and skipped; built-in transforms are unaffected. If a plugin reuses a built-in `(entity type, name)` pair, the built-in wins.
- Ready-to-copy example: [`examples/transforms/example_transform.py`](./examples/transforms/example_transform.py). Full API reference: [DOC.md](./DOC.md#custom-graph-transforms).

> **Security.** Plugins are ordinary Python code with SkyFall's permissions. Only install code you trust.

## `REQUIREMENTS`

- **Python 3.13+** (CI targets 3.14)
- **PySide6 / Qt 6** and a working display (X11 or Wayland)
- **NMAP** installed system-wide (for the port-scan step)
- **Docker** (optional) — for a local SearXNG instance used by Dorking
- **Telegram API ID/Hash + phone** — only for the Telegram modules
- Optional API keys (VirusTotal, IntelX, HIBP, GitHub, Shodan, Etherscan, LeakCheck, Dehashed, NASA FIRMS, …) — see [`DOC.md`](./DOC.md)

## `SETUP SEARXNG`

To work with dorking, you need to run searxng via docker:

```bash

docker compose up --build

```

## `DOWNLOAD`

```bash

git clone https://github.com/Nighty3098/SkyFall --recurse-submodules

```

## `INSTALL`

```bash

curl -fsSL https://raw.githubusercontent.com/Nighty3098/SkyFall/main/install.sh | bash

```

OR

The installer defaults to the current user and creates a virtual environment.
Clone the repository with its required `txfetch` submodule:

```bash
git clone --recurse-submodules https://github.com/Nighty3098/SkyFall
cd SkyFall
python3 setup.py
```

On Linux, this installs under `~/.local/share/skyfall` and creates a launcher
and application-menu entry for the current user. Add `~/.local/bin` to `PATH`
to launch `skyfall` from a terminal. To install system-wide on Linux instead:

```bash
sudo python3 setup.py --system
```

On macOS, the installer creates `~/Applications/SkyFall.app`. On Windows, run
`py -3 setup.py` from PowerShell after cloning; the installer creates a
per-user installation and Start menu shortcut. To bootstrap Windows without
manually cloning, download `install.ps1` and run it from PowerShell:

```powershell
.\install.ps1
```

The `install.sh` bootstrap works on Linux and macOS and installs for the
current user by default. To uninstall, run `python3 setup.py uninstall` on
Linux/macOS or `py -3 setup.py uninstall` on Windows from the cloned repository.

## `RUN (without install)`

```bash

python3 -m venv venv
source venv/bin/activate
pip3 install -r requirements.txt

python3 main.py

# debug mode (verbose logs)
python3 main.py -d

```

## `TELEGRAM SESSION`

Set the Telegram API ID and Hash in Settings, then open the Telegram tab and
select **Sign in to Telegram**. The phone code and optional two-step password are
entered in a separate window. SkyFall stores the Telethon session at
`~/.skyfall/tg_session.session`; the Telegram tab, downloader, analyzer, and
Telegram graph transforms all reuse it.

## `CONNECT MCP TO OPENCODE`

The project ships an MCP server exposing the OSINT tools. To use it from [opencode](https://opencode.ai):

1. **Start the server** — either run the GUI and click `Start MCP Server` in `SETTINGS`, or launch it standalone:

```bash
python3 src/skyfall_mcp_server.py --transport sse --host 127.0.0.1 --port 9877
```

2. **Configure opencode** — add the following to `opencode.json` in your project root (an identical config is already provided):

```json
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "skyfall": {
      "type": "remote",
      "url": "http://127.0.0.1:9877/sse",
      "enabled": true
    }
  }
}
```

3. Restart opencode and verify the server appears in `/mcp`.

### MCP authentication (optional)

In Settings, **Require MCP authentication** controls bearer-token authentication for the MCP HTTP endpoint (the choice is saved with the other settings and takes effect the next time the server starts). It is enabled by default. When enabled, the server binds to `127.0.0.1` and clients must send the token generated/stored at `~/.skyfall/mcp_token` (`0600`). In `opencode.json`:

```json
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "skyfall": {
      "type": "remote",
      "url": "http://127.0.0.1:9877/sse",
      "enabled": true,
      "headers": {
        "Authorization": "Bearer <contents of ~/.skyfall/mcp_token>"
      }
    }
  }
}
```

When authentication is disabled in Settings, remove the `headers` entry from the client configuration. For a standalone loopback deployment, the token can be supplied via `SKYFALL_MCP_TOKEN`; pass `--no-auth` to disable MCP HTTP authentication:

```bash
python3 src/skyfall_mcp_server.py --transport sse --host 127.0.0.1 --port 9877 --no-auth
```

The graph bridge on `127.0.0.1:9878` remains token-protected even when MCP HTTP authentication is disabled; the MCP server uses that private token to communicate with a running GUI.

## `SECURITY`

- **Secrets at rest** — API keys and tokens are encrypted (Fernet) inside `~/.skyfall/settings.json`; the encryption key lives in `~/.skyfall/secret.key` (`0600`). Existing plaintext files are migrated automatically the next time you press **Save** in `SETTINGS`.
- **Local access token** — `~/.skyfall/mcp_token` (`0600`) secures the graph bridge and, when enabled in Settings, the MCP HTTP endpoint. Keep both services bound to loopback; disabling MCP auth allows any local process to call MCP tools.
- **Bindings** — the MCP server (`127.0.0.1:9877`) and graph bridge (`127.0.0.1:9878`) listen on loopback only.

> The encryption key is stored next to the data, so at-rest encryption protects
> against backups, screenshots and accidental sharing — not against software
> running as your OS user. Use a full-disk/OS keyring if you need more.

## `DATA & STORAGE`

- **`~/.skyfall/`** — `settings.json` (encrypted secrets), `secret.key`, `mcp_token`, `proxies.txt`, `logs/`, `data/`, `transforms/` (custom graph transforms and their README template).
- **Cases** — folder per investigation with `domains/`, `telegram/`, `username/`, `email/`, `social/`, `leaks/`, `geo/`, `archive/`, `github/`, `phone/`, `mac/`, `blockchain/`, `files/`, `steganography/`, `reports/`, `dorking/`, `downloads/`, `graph/`.
- **Telegram DB** — SQLite `SkyFall_TG.db` (`channels`, `users`, `posts`, `discussions`, `members`, `links`) and `SkyFall_TG_media/`.

## `CONTACTS`

Main Developer: https://t.me/Night3098

GitHub: https://github.com/Nighty3098

## `THIRDPARTY`

### TXFetch — Blockchain Transaction Search Engine

Blockchain transaction retrieval tool — find a transaction hash using only indirect data: time, amount, and network.

- **Author:** xaynov (https://github.com/xaynov-osint)
- **License:** [MIT](./thirdparty/txfetch/LICENSE)
- **Repository:** https://github.com/xaynov-osint/txfetch
- **Copyright:** Copyright (c) 2026 xaynov

## `GENERATE THIRD-PARTY NOTICES`

```bash

pip install pip-licenses
pip-licenses --with-authors --with-urls --format=markdown > THIRD_PARTY_NOTICES.md

```
