"""Single registry of investigation modules and their GUI panels.

Before this module there were four independent lists (``CaseManager``,
``ReportController``, the MCP case categories and the documentation).  Keeping
the panel names, categories and report keys here means autosave, report
collection and the MCP API cannot drift apart again.
"""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class ModuleSpec:
    key: str
    category: str
    widgets: tuple[str, ...]
    title: str


def _slug(value: str) -> str:
    value = re.sub(r"(?<!^)(?=[A-Z])", "_", str(value or "")).lower()
    value = re.sub(r"[^a-z0-9]+", "_", value).strip("_")
    return value or "module"


def _title(value: str) -> str:
    value = str(value or "").removesuffix("Debug")
    value = re.sub(r"(?<!^)(?=[A-Z])", " ", value).strip()
    return value[:1].upper() + value[1:] if value else "Module"


# (widget objectName, category, human title)
_CATALOG: tuple[tuple[str, str, str], ...] = (
    # Domains / infrastructure
    ("serverWhoisDebug", "domains", "WHOIS"),
    ("serverWhoisHistoryDebug", "domains", "WHOIS history"),
    ("serverReverseWhoisDebug", "domains", "Reverse WHOIS"),
    ("serverDomainTimelineDebug", "domains", "Domain timeline"),
    ("serverDnsAnalyzeDebug", "domains", "DNS records"),
    ("serverSubdomainsDebug", "domains", "Subdomains"),
    ("serverLocationDebug", "domains", "IP geolocation"),
    ("serverRobotsDebug", "domains", "robots.txt"),
    ("serverTlsDebug", "domains", "TLS certificate"),
    ("serverWafDebug", "domains", "WAF detection"),
    ("cookiesDebug", "domains", "Cookies"),
    ("securityTxtDebug", "domains", "security.txt"),
    ("socialTagsDebug", "domains", "Social tags"),
    ("serverNmapDebug", "domains", "NMAP"),
    ("serverMalwareDebug", "domains", "Malware reputation"),
    ("certTrDebug", "domains", "Certificate transparency"),
    ("domainsOnIpDebug", "domains", "Domains on IP"),
    ("serverJsSecretsDebug", "domains", "JavaScript secrets"),
    ("serverThreatIntelDebug", "domains", "Threat intelligence"),
    ("ip2locationGeoDebug", "domains", "IP2Location geolocation"),
    ("ip2locationNetworkDebug", "domains", "IP2Location network"),
    ("ip2locationThreatDebug", "domains", "IP2Location threat"),
    ("serverNetAPIDebug", "domains", "NetAPI"),
    # Telegram
    ("telegramDownloaderDebug", "telegram", "Telegram downloader"),
    ("telegramAnalyzerDebug", "telegram", "Telegram analyzer"),
    ("telegramOsintDebug", "telegram", "Telegram OSINT"),
    ("ipLoggerDebug", "ip_logger", "IP Logger"),
    # Usernames / social
    ("usernameResultsDebug", "username", "Username search"),
    ("socialDebug", "social", "Social profiles"),
    ("redditOsintDebug", "reddit", "Reddit OSINT"),
    # Email
    ("mailSearchDebug", "email", "Email search"),
    ("hibpDebug", "email", "HIBP"),
    ("emailHeaderDebug", "email", "Email headers"),
    ("emailAccountsDebug", "email", "Email accounts"),
    # Leaks / geo / archive
    ("leakDebug", "leaks", "Leaks"),
    ("geoDebug", "geo", "Geo analysis"),
    ("archiveDebug", "archive", "Web archive"),
    # Code / hosting / phone / network
    ("githubDebug", "github", "GitHub"),
    ("shodanDebug", "shodan", "Shodan"),
    ("phoneDebug", "phone", "Phone"),
    ("macAddrLocationDebug", "mac", "MAC geolocation"),
    ("wifiDebug", "wifi", "Wi-Fi"),
    ("bcDebug", "blockchain", "Blockchain"),
    # Files
    ("metadataDebug", "files", "File metadata"),
    ("stringsFileDebug", "files", "Strings"),
    ("virustotalFileDebug", "files", "VirusTotal file"),
    # Steganography
    ("LSBDebug", "steganography", "LSB analysis"),
    ("spectralAnalysisDebug", "steganography", "Spectral analysis"),
    ("EOIDebug", "steganography", "EOI check"),
    ("tailDataDetectionDebug", "steganography", "Tail data detection"),
    ("elaDebug", "steganography", "Error level analysis"),
    # Output / downloads
    ("aiReportDebug", "reports", "AI report"),
    ("dorksResult", "dorking", "Dork results"),
    ("downloadFileDebug", "downloads", "Download log"),
)


def _build_modules() -> tuple[ModuleSpec, ...]:
    modules = []
    seen: set[str] = set()
    for widget, category, title in _CATALOG:
        key = f"{category}.{_slug(widget.removesuffix('Debug'))}"
        if key in seen:
            key = f"{key}_{len(seen)}"
        seen.add(key)
        modules.append(
            ModuleSpec(
                key=key,
                category=category,
                widgets=(widget,),
                title=title or _title(widget),
            )
        )
    return tuple(modules)


MODULES: tuple[ModuleSpec, ...] = _build_modules()
MODULE_BY_KEY: dict[str, ModuleSpec] = {spec.key: spec for spec in MODULES}
MODULE_BY_WIDGET: dict[str, ModuleSpec] = {
    widget: spec for spec in MODULES for widget in spec.widgets
}
CATEGORY_MAP: dict[str, str] = {
    widget: spec.category for widget, spec in MODULE_BY_WIDGET.items()
}
CATEGORIES: tuple[str, ...] = tuple(
    dict.fromkeys([spec.category for spec in MODULES] + ["graph", "downloads", "files"])
)
CASE_CATEGORIES: frozenset[str] = frozenset(CATEGORIES)
REPORT_PLACEHOLDERS: frozenset[str] = frozenset(
    {"REPORT", "INTELX", "HIBP", "METADATA", "VIRUSTOTAL", "STRINGS"}
)


def spec_for_widget(widget: str) -> ModuleSpec | None:
    return MODULE_BY_WIDGET.get(str(widget or ""))


def category_for_widget(widget: str) -> str | None:
    spec = spec_for_widget(widget)
    return spec.category if spec else None


def report_key_for_widget(widget: str) -> str:
    spec = spec_for_widget(widget)
    return spec.key if spec else _slug(widget)
