import asyncio
import ipaddress
import socket
import ssl
import uuid
from pathlib import Path
from urllib.parse import urlparse

import cloudscraper
import dns.resolver
import nmap
import requests
import whois
from bs4 import BeautifulSoup
from ddgs import DDGS
from fake_useragent import UserAgent
from loguru import logger

#: Used when the OS resolver configuration cannot be read by dnspython
#: (for example a dangling ``/etc/resolv.conf`` symlink).  dnspython raises
#: ``NoResolverConfiguration`` in that case and every DNS query silently
#: returned nothing.
_FALLBACK_NAMESERVERS = ("1.1.1.1", "8.8.8.8")

#: Locations that may describe the system resolver, most specific first.
_RESOLV_CONF_CANDIDATES = (
    "/run/systemd/resolve/resolv.conf",
    "/run/systemd/resolve/stub-resolv.conf",
    "/etc/resolv.conf",
)


def _read_system_nameservers():
    """Best-effort list of nameservers from the system resolver files."""
    for path in _RESOLV_CONF_CANDIDATES:
        try:
            text = Path(path).read_text(encoding="utf-8")
        except OSError:
            continue
        servers = []
        for raw in text.splitlines():
            line = raw.strip()
            if not line.startswith("nameserver"):
                continue
            parts = line.split()
            if len(parts) >= 2:
                servers.append(parts[1])
        if servers:
            return servers
    return []


class DomainAnalyzer:
    def __init__(
        self,
        virustotal_api_key,
        google_safe_api_key,
        ipinfo_api_key,
        abuseipdb_api_key: str = "",
        greynoise_api_key: str = "",
        whoisfreaks_api_key: str = "",
        ipgeolocation_api_key: str = "",
        ip2locationio_api_key: str = "",
    ) -> None:
        logger.debug("Init: DomainAnalyzer")
        self.API_KEYS = {
            "VIRUSTOTAL": virustotal_api_key,
            "GOOGLE_SAFE": google_safe_api_key,
            "IPINFO": ipinfo_api_key,
            "ABUSEIPDB": abuseipdb_api_key or "",
            "GREYNOISE": greynoise_api_key or "",
            "WHOISFREAKS": whoisfreaks_api_key or "",
            "IPGEOLOCATION": ipgeolocation_api_key or "",
            "IP2LOCATIONIO": ip2locationio_api_key or "",
        }
        self.ua = UserAgent()

    def update_threat_keys(
        self,
        abuseipdb_api_key="",
        greynoise_api_key="",
        whoisfreaks_api_key="",
        ipgeolocation_api_key="",
        ip2locationio_api_key="",
    ):
        self.API_KEYS["ABUSEIPDB"] = abuseipdb_api_key or ""
        self.API_KEYS["GREYNOISE"] = greynoise_api_key or ""
        self.API_KEYS["WHOISFREAKS"] = whoisfreaks_api_key or ""
        self.API_KEYS["IPGEOLOCATION"] = ipgeolocation_api_key or ""
        self.API_KEYS["IP2LOCATIONIO"] = ip2locationio_api_key or ""

    @staticmethod
    def _normalize_host(value):
        """Reduce a user supplied value to a bare lower-case host name.

        Accepts full URLs (``https://host/path``), ``host:port`` pairs, IPv4 /
        IPv6 literals and values with a trailing dot; returns ``""`` when
        nothing usable is left.
        """
        value = (value or "").strip()
        if not value:
            return ""
        try:
            return str(ipaddress.ip_address(value))
        except ValueError:
            pass
        if "://" in value:
            value = urlparse(value).hostname or ""
        else:
            value = value.split("/")[0]
        if value.startswith("["):  # bracketed IPv6 with optional port
            value = value[1:].split("]", 1)[0]
        elif value.count(":") == 1:  # host:port
            value = value.split(":", 1)[0]
        return value.strip().strip(".").lower()

    @staticmethod
    def _system_ips(host):
        """Resolve through the OS stack; returns a set of IP strings."""
        try:
            infos = socket.getaddrinfo(host, None)
        except OSError:
            return set()
        return {info[4][0] for info in infos}

    async def _resolve_ips(self, host):
        """Return every A/AAAA address for ``host`` as a set of strings."""
        host = self._normalize_host(host)
        if not host:
            return set()
        try:
            ipaddress.ip_address(host)
            return {host}
        except ValueError:
            pass
        return await asyncio.to_thread(self._system_ips, host)

    _fallback_resolver = None

    @classmethod
    def _record_resolver(cls):
        """Explicitly configured resolver used when the system one is unreadable."""
        if cls._fallback_resolver is None:
            resolver = dns.resolver.Resolver(configure=False)
            servers = _read_system_nameservers() or list(_FALLBACK_NAMESERVERS)
            resolver.nameservers = servers
            resolver.timeout = 3
            resolver.lifetime = 5
            cls._fallback_resolver = resolver
            logger.debug(f"DNS fallback resolver using nameservers: {servers}")
        return cls._fallback_resolver

    @classmethod
    def _dns_answer(cls, host, rtype):
        """Resolve ``rtype`` for ``host`` and never raise.

        Falls back to an explicitly configured resolver when dnspython cannot
        read the system resolver configuration, so DNS based fields keep
        working instead of coming back empty.
        """
        try:
            return list(dns.resolver.resolve(host, rtype))
        except dns.resolver.NoResolverConfiguration:
            pass
        except Exception:
            return []
        try:
            return list(cls._record_resolver().resolve(host, rtype))
        except Exception:
            return []

    async def get_robots_txt(self, domain):
        logger.debug("Trying to get robots.txt")
        try:
            response = await asyncio.to_thread(
                requests.get,
                f"https://{domain}/robots.txt",
                timeout=5,
                headers={"User-Agent": self.ua.random},
            )
            return {
                "domain": domain,
                "found": response.status_code == 200,
                "status": response.status_code,
                "content": response.text,
            }

        except Exception as e:
            logger.error(f"Robots.txt: Error: {e}")
            return {"domain": domain, "error": str(e)}

    @staticmethod
    def _geo_consensus(results):
        """Return ``(consensus, confidence)`` from multiple geo providers.

        Country is compared by ISO code when available (provider names differ,
        e.g. "United States" vs "United States of America"); city and ASN are
        compared after light normalisation.  A value is only considered
        consensus when at least two providers agree.
        """

        def _norm(value):
            return " ".join(str(value).strip().lower().split()) if value else ""

        def _country_key(result):
            return _norm(result.get("country_code")) or _norm(result.get("country"))

        def _asn_key(result):
            raw = _norm(result.get("asn"))
            if raw.startswith("as"):
                raw = raw[2:].strip()
            return raw.split(" ", 1)[0]

        specs = {
            "country": (_country_key, lambda result: result.get("country")),
            "city": (
                lambda result: _norm(result.get("city")),
                lambda result: result.get("city"),
            ),
            "asn": (_asn_key, lambda result: result.get("asn")),
        }

        consensus = {}
        total = len(results)
        for field, (key_fn, display_fn) in specs.items():
            counts = {}
            display = {}
            for result in results:
                key = key_fn(result)
                if not key:
                    continue
                counts[key] = counts.get(key, 0) + 1
                display.setdefault(key, display_fn(result))
            if not counts:
                continue
            key, count = max(counts.items(), key=lambda item: item[1])
            if count >= 2:
                consensus[field] = display.get(key)
                consensus[f"{field}_agreement"] = f"{count}/{total}"

        if "country" in consensus and "city" in consensus:
            confidence = "high"
        elif "country" in consensus:
            confidence = "medium"
        else:
            confidence = "low"
        consensus["providers"] = total
        return consensus, confidence

    @staticmethod
    def _geo_summary(result):
        """Compact provider entry used in the multi-provider result."""
        keys = (
            "provider",
            "country",
            "country_code",
            "region",
            "city",
            "asn",
            "lat",
            "lon",
            "usage_type",
        )
        summary = {key: result.get(key) for key in keys if result.get(key)}
        if "is_proxy" in result:
            summary["is_proxy"] = result["is_proxy"]
        return summary

    async def _fetch_geo_provider(self, provider):
        try:
            response = await asyncio.to_thread(requests.get, provider["url"], timeout=4)
            if response.status_code != 200:
                return None, f"Error {provider['url']}: HTTP {response.status_code}"
            data = response.json()
            if not isinstance(data, dict) or data.get("status") == "fail":
                return None, f"Error {provider['url']}: bad response"
            return provider["parser"](data), None
        except Exception as err:
            logger.error(f"Error {provider['url']}: {err}")
            return None, f"Error {provider['url']}: {err}"

    async def _fetch_ip2location(self, ip):
        try:
            from src.modules.ip2location_io import IP2LocationIO

            result = await IP2LocationIO(self.API_KEYS.get("IP2LOCATIONIO", "")).lookup(
                ip
            )
            if result.get("status") in ("ERROR", "SKIPPED"):
                return None, f"Error IP2Location.io: {result.get('note', '')}"
            result["provider"] = "IP2Location.io"
            return result, None
        except Exception as err:
            logger.error(f"Error IP2Location.io: {err}")
            return None, f"Error IP2Location.io: {err}"

    async def get_ip_and_location(self, domain):
        logger.debug("Trying to get IP and location")
        ips = await self._resolve_ips(domain)
        if not ips:
            return {"error": "GET IP: Domain did not resolve to any IP"}

        # Geo providers (the free ip-api tier in particular) are IPv4-only, so
        # pick an IPv4 address when one exists and keep the rest for callers.
        ip = next((addr for addr in sorted(ips) if ":" not in addr), sorted(ips)[0])
        all_ips = sorted(ips)

        ipinfo_url = f"https://ipinfo.io/{ip}/json"
        if self.API_KEYS["IPINFO"]:
            ipinfo_url += "?token=" + self.API_KEYS["IPINFO"]

        providers = [
            {
                "url": f"https://ipapi.co/{ip}/json/",
                "parser": lambda res: {
                    "ip": ip,
                    "country": res.get("country_name"),
                    "country_code": res.get("country_code"),
                    "city": res.get("city"),
                    "asn": res.get("org"),
                    "lat": res.get("latitude"),
                    "lon": res.get("longitude"),
                    "provider": "ipapi.co",
                },
            },
            {
                "url": f"http://ip-api.com/json/{ip}",
                "parser": lambda res: {
                    "ip": ip,
                    "country": res.get("country"),
                    "country_code": res.get("countryCode"),
                    "city": res.get("city"),
                    "asn": res.get("as"),
                    "lat": res.get("lat"),
                    "lon": res.get("lon"),
                    "provider": "ip-api.com",
                },
            },
            {
                "url": ipinfo_url,
                "parser": lambda res: {
                    "ip": ip,
                    "country": res.get("country"),
                    "city": res.get("city"),
                    "asn": res.get("org"),
                    "lat": res.get("loc", "").split(",")[0] if res.get("loc") else None,
                    "lon": res.get("loc", "").split(",")[1] if res.get("loc") else None,
                    "provider": "ipinfo.io",
                },
            },
        ]

        fetched = await asyncio.gather(
            *(self._fetch_geo_provider(provider) for provider in providers),
            self._fetch_ip2location(ip),
        )

        results = []
        errors = []
        for result, error in fetched:
            if result:
                results.append(result)
            if error:
                errors.append(error)

        if not results:
            return {
                "ip": ip,
                "all_ips": all_ips,
                "error": "GEO Error.",
                "details": errors,
            }

        primary = dict(results[0])
        consensus, confidence = self._geo_consensus(results)
        primary["all_ips"] = all_ips
        primary["sources"] = [r.get("provider", "?") for r in results]
        primary["providers"] = [self._geo_summary(r) for r in results]
        primary["consensus"] = consensus
        primary["confidence"] = confidence
        # Prefer agreed values for the headline fields while keeping the
        # provider-specific latitude/longitude untouched.
        if consensus.get("country"):
            primary["country"] = consensus["country"]
        if consensus.get("city"):
            primary["city"] = consensus["city"]
        if errors:
            primary["provider_errors"] = errors
        return primary

    async def get_domains_on_ip(self, ip):
        logger.debug(f"Trying to find domains on IP: {ip}")
        result = {"ip": ip, "ptr": [], "hostnames": [], "hacker_target": []}

        try:
            ip_addr = ipaddress.ip_address(ip.strip())
        except ValueError:
            result["error"] = f"Invalid IP address: {ip}"
            return result

        def _clean(entries):
            cleaned = []
            for entry in entries:
                host = str(entry).strip().rstrip(".").lower()
                if host:
                    cleaned.append(host)
            return cleaned

        try:
            answers = await asyncio.to_thread(
                dns.resolver.resolve, ip_addr.reverse_pointer, "PTR"
            )
            result["ptr"] = _clean(str(rdata) for rdata in answers)
        except Exception as e:
            logger.debug(f"PTR lookup failed for {ip}: {e}")

        try:
            response = await asyncio.to_thread(
                requests.get,
                f"https://internetdb.shodan.io/{ip}",
                timeout=10,
            )
            if response.status_code == 200:
                data = response.json()
                result["hostnames"] = _clean(data.get("hostnames", []))
        except Exception as e:
            logger.debug(f"InternetDB failed for {ip}: {e}")

        try:
            response = await asyncio.to_thread(
                requests.get,
                f"https://api.hackertarget.com/reverseiplookup/?q={ip}",
                timeout=10,
            )
            if response.status_code == 200 and "error" not in response.text.lower():
                result["hacker_target"] = _clean(response.text.strip().split("\n"))
        except Exception as e:
            logger.debug(f"HackerTarget failed for {ip}: {e}")

        raw = set(result["ptr"] + result["hostnames"] + result["hacker_target"])
        all_domains = set()
        for entry in raw:
            try:
                ipaddress.ip_address(entry)
                continue
            except ValueError:
                pass
            if ":" in entry:  # leftover IPv6 / port notation
                continue
            all_domains.add(entry)
        result["total_unique"] = len(all_domains)
        result["all_domains"] = sorted(all_domains)
        logger.info(f"Domains on IP {ip}: {len(all_domains)} unique domains found")

        return result

    async def get_ssl_tls_info(self, domain):
        logger.debug("Trying to get SSL and TLS info")

        def _fetch_ssl():
            context = ssl.create_default_context()
            with socket.create_connection((domain, 443), timeout=5) as sock:
                with context.wrap_socket(sock, server_hostname=domain) as ssock:
                    cert = ssock.getpeercert()
                    return {
                        "version": ssock.version(),
                        "cipher": ssock.cipher(),
                        "issuer": {k: v for t in cert.get("issuer", []) for k, v in t},
                        "subject": {
                            k: v for t in cert.get("subject", []) for k, v in t
                        },
                        "expires": cert.get("notAfter"),
                    }

        try:
            return await asyncio.to_thread(_fetch_ssl)
        except Exception as e:
            logger.error(f"Error SSL/TLS: {e}")
            return {"error": f"Error SSL/TLS: {e}"}

    async def get_http_headers(self, domain):
        logger.debug("Trying to get HTTP headers")
        try:
            response = await asyncio.to_thread(
                requests.get,
                f"https://{domain}",
                timeout=5,
                headers={"User-Agent": self.ua.random},
                allow_redirects=True,
            )
            return {
                "status_code": response.status_code,
                "headers": dict(response.headers),
                "final_url": response.url,
            }
        except Exception as e:
            logger.error(f"HTTP Headers Error: {e}")
            return {"error": f"HTTP Headers Error: {e}"}

    async def detect_waf(self, domain):
        logger.debug("Trying to detect WAF")
        try:
            response = await asyncio.to_thread(
                requests.get,
                f"https://{domain}",
                timeout=5,
                headers={"User-Agent": self.ua.random},
            )
            headers = {k.lower(): v for k, v in response.headers.items()}
            server = headers.get("server", "").lower()

            waf_signatures = {
                "cloudflare": ["cf-ray", "cloudflare"],
                "akamai": ["akamai", "akamaighost"],
                "cloudfront": ["cloudfront", "x-amz-cf-id"],
                "fastly": ["fastly", "x-fastly"],
                "sucuri": ["sucuri", "x-sucuri-id"],
                "imperva": ["imperva", "incap_ses"],
                "fortinet": ["fortiweb"],
                "barracuda": ["barracounter"],
                "f5": ["bigip", "f5"],
                "dosarrest": ["dosarrest"],
                "radware": ["radware"],
            }

            detected = []
            for waf_name, signatures in waf_signatures.items():
                for sig in signatures:
                    header_match = any(sig in str(v).lower() for v in headers.values())
                    if header_match or sig in server:
                        detected.append(waf_name)
                        break

            return {
                "waf_detected": bool(detected),
                "waf_providers": detected if detected else ["NONE"],
                "server": headers.get("server", "Unknown"),
            }
        except Exception as e:
            logger.error(f"WAF Detection Error: {e}")
            return {"error": f"WAF Detection Error: {e}"}

    async def get_dns(self, domain):
        logger.debug("Trying to get DNS info")
        try:
            domain = self._normalize_host(domain)
            if not domain:
                return {"error": "Error DNS: empty domain"}
            record_types = ["A", "AAAA", "MX", "TXT", "NS", "CNAME"]
            dns_results = {}
            for r_type in record_types:
                answers = await asyncio.to_thread(self._dns_answer, domain, r_type)
                dns_results[r_type] = [str(rdata) for rdata in answers]

            soa_answer = await asyncio.to_thread(self._dns_answer, domain, "SOA")
            if soa_answer:
                soa = soa_answer[0]
                dns_results["SOA"] = {
                    "mname": str(soa.mname),
                    "rname": str(soa.rname),
                    "serial": soa.serial,
                    "refresh": soa.refresh,
                    "retry": soa.retry,
                    "expire": soa.expire,
                    "minimum": soa.minimum,
                }
            else:
                dns_results["SOA"] = {}

            ns_ips = {}
            for ns in dns_results.get("NS", []):
                answers = await asyncio.to_thread(self._dns_answer, ns.rstrip("."), "A")
                ns_ips[ns] = [str(rdata) for rdata in answers]
            dns_results["NS_IP"] = ns_ips

            return dns_results
        except Exception as e:
            logger.error(f"Error DNS: {e}")
            return {"error": f"Error DNS: {e}"}

    async def get_hosts(self, domain):
        logger.debug("Trying to get associated hosts")
        try:
            domain = self._normalize_host(domain)
            if not domain:
                return []
            # Reuse the shared brute-force wordlist instead of a second,
            # hard-coded list so the check stays consistent with
            # ``find_subdomains``.
            labels = self.SUBDOMAIN_WORDLIST[:8]
            hosts = [f"{label}.{domain}" for label in labels]
            resolved = await asyncio.gather(*[self._resolve_ips(h) for h in hosts])
            return [host for host, ips in zip(hosts, resolved, strict=True) if ips]
        except Exception as e:
            logger.error(f"Error hosts: {e}")
            return {"error": f"Error hosts: {e}"}

    async def analyze_web_stack(self, domain):
        logger.debug("Trying to analyze web stack")
        try:
            response = await asyncio.to_thread(
                requests.get,
                f"https://{domain}",
                timeout=5,
                headers={"User-Agent": self.ua.random},
            )
            headers = dict(response.headers)
            html = response.text.lower()

            waf = "NOT FOUND"
            if "cloudflare" in headers.get("Server", "").lower() or "cf-ray" in headers:
                waf = "Cloudflare"
            elif (
                "sucuri" in headers.get("X-Sucuri-ID", "")
                or "x-sucuri-cache" in headers
            ):
                waf = "Sucuri"

            tech_stack = []
            if "nginx" in headers.get("Server", "").lower():
                tech_stack.append("Nginx")
            if "apache" in headers.get("Server", "").lower():
                tech_stack.append("Apache")
            if "wp-content" in html:
                tech_stack.append("WordPress CMS")
            if "bitrix" in html:
                tech_stack.append("1C-Bitrix")
            if "jquery" in html:
                tech_stack.append("jQuery")

            return {
                "http_headers": headers,
                "web_server": headers.get("Server", "Not resolve"),
                "waf": waf,
                "detected_tech": tech_stack if tech_stack else "DEFAULT HTML/JS",
            }
        except Exception as e:
            logger.error(f"Stack Error: {e}")
            return {"error": f"Stack Error: {e}"}

    async def get_whois_info(self, domain):
        logger.debug("Trying to get whois info")
        try:
            w = await asyncio.to_thread(whois.whois, domain)
            return w
        except Exception as e:
            logger.error(f"Error WHOIS: {e}")
            return {"error": f"Error WHOIS: {e}"}

    async def get_whois_history(self, domain, limit=50):
        logger.debug("Trying to get WHOIS history")
        from src.modules.whois_freaks import WhoisFreaks

        try:
            wf = WhoisFreaks(self.API_KEYS.get("WHOISFREAKS", ""))
            return await wf.history(domain, limit=limit)
        except Exception as e:
            logger.error(f"Error WHOIS history: {e}")
            return {"error": f"Error WHOIS history: {e}"}

    async def reverse_whois(
        self,
        email="",
        company="",
        owner="",
        keyword="",
        page=1,
        mode="mini",
        exact=None,
    ):
        logger.debug("Trying to get reverse WHOIS")
        from src.modules.whois_freaks import WhoisFreaks

        try:
            wf = WhoisFreaks(self.API_KEYS.get("WHOISFREAKS", ""))
            return await wf.reverse(
                email=email,
                company=company,
                owner=owner,
                keyword=keyword,
                page=page,
                mode=mode,
                exact=exact,
            )
        except Exception as e:
            logger.error(f"Error reverse WHOIS: {e}")
            return {"error": f"Error reverse WHOIS: {e}"}

    async def reverse_whois_from_query(self, query, page=1, mode="mini"):
        logger.debug("Trying to get reverse WHOIS from query")
        from src.modules.whois_freaks import parse_reverse_query

        params = parse_reverse_query(query)
        if not params:
            return {
                "source": "WhoisFreaks",
                "kind": "reverse",
                "status": "ERROR",
                "note": "Empty reverse WHOIS query",
            }
        return await self.reverse_whois(page=page, mode=mode, **params)

    async def reverse_whois_from_pivots(
        self, history=None, current_whois=None, max_pivots=2
    ):
        logger.debug("Trying to get reverse WHOIS from WHOIS pivots")
        from src.modules.whois_freaks import build_reverse_pivots, merge_reverse_results

        pivots = build_reverse_pivots(
            history,
            current_whois=current_whois,
            max_pivots=max_pivots,
        )
        if not pivots:
            return merge_reverse_results([], [])

        results = []
        for pivot in pivots:
            results.append(
                await self.reverse_whois(
                    page=1,
                    mode="mini",
                    **{pivot["type"]: pivot["value"]},
                )
            )
        return merge_reverse_results(results, pivots)

    async def get_dns_history(self, domain, dns_type="all", max_pages=5):
        logger.debug("Trying to get historical DNS")
        try:
            from src.modules.whois_freaks import WhoisFreaks

            wf = WhoisFreaks(self.API_KEYS.get("WHOISFREAKS", ""))
            return await wf.dns_history(domain, dns_type=dns_type, max_pages=max_pages)
        except Exception as e:
            logger.debug(f"DNS history failed for {domain}: {e}")
            return {
                "source": "WhoisFreaks",
                "kind": "dns_history",
                "status": "ERROR",
                "domain": domain,
                "note": str(e)[:200],
            }

    async def build_domain_timeline(
        self, dns_history=None, whois_history=None, current_whois=None
    ):
        logger.debug("Building domain investigation timeline")
        try:
            from src.modules.whois_freaks import build_domain_timeline

            return await asyncio.to_thread(
                build_domain_timeline,
                dns_history,
                whois_history,
                current_whois,
            )
        except Exception as e:
            logger.debug(f"Timeline build failed: {e}")
            return {"status": "ERROR", "events": [], "note": str(e)[:200]}

    async def check_ip_security(self, ip):
        logger.debug("Trying to get IP security")
        try:
            from src.modules.ipgeolocation_security import IPGeolocationSecurity

            return await IPGeolocationSecurity(
                self.API_KEYS.get("IPGEOLOCATION", "")
            ).check(ip)
        except Exception as e:
            logger.debug(f"IP security check failed for {ip}: {e}")
            return {
                "source": "IPGeolocation",
                "status": "ERROR",
                "note": str(e)[:200],
            }

    async def check_ip2location(self, target):
        """Look up an IP (or resolve a host) with IP2Location.io."""
        logger.debug("Trying to get IP2Location.io data")
        target = (
            (target or "")
            .strip()
            .lower()
            .removeprefix("http://")
            .removeprefix("https://")
            .split("/")[0]
        )
        try:
            import ipaddress

            ip = str(ipaddress.ip_address(target))
        except ValueError:
            try:
                ip = await asyncio.to_thread(socket.gethostbyname, target)
            except Exception as e:
                return {
                    "source": "IP2Location.io",
                    "status": "SKIPPED",
                    "note": f"Could not resolve host: {e}",
                }

        try:
            from src.modules.ip2location_io import IP2LocationIO

            return await IP2LocationIO(self.API_KEYS.get("IP2LOCATIONIO", "")).lookup(
                ip
            )
        except Exception as e:
            logger.debug(f"IP2Location.io check failed for {target}: {e}")
            return {
                "source": "IP2Location.io",
                "status": "ERROR",
                "note": str(e)[:200],
            }

    async def run_nmap_scan(self, domain, ports="1-1024"):
        logger.debug("Trying to get nmap info")
        try:
            nm = nmap.PortScanner()
            await asyncio.to_thread(
                nm.scan, domain, ports, arguments="-T4 --open --script=vuln"
            )

            scan_data = {}
            for host in nm.all_hosts():
                scan_data[host] = []
                for proto in nm[host].all_protocols():
                    for port in nm[host][proto].keys():
                        port_info = nm[host][proto][port]
                        script_output = port_info.get("script")
                        domain_vulns = ""
                        if script_output:
                            for script_name, output in script_output.items():
                                domain_vulns += f" '{script_name}' "
                        scan_data[host].append(
                            {
                                "port": port,
                                "state": port_info["state"],
                                "service": port_info["name"],
                                "version": port_info["version"],
                                "product": port_info["product"],
                                "extrainfo": port_info["extrainfo"],
                                "conf": port_info["conf"],
                                "vulns": domain_vulns,
                            }
                        )
            return scan_data if scan_data else "ALL PORT CLOSED"
        except Exception as e:
            logger.error(f"Error NMAP: {e}")
            return {"error": f"NMAP not found: {e}"}

    async def check_malware_reputation(self, domain, include_intel=True):
        logger.debug("Trying to get malware info")
        sources = []

        if self.API_KEYS["VIRUSTOTAL"]:
            try:
                url = f"https://www.virustotal.com/api/v3/domains/{domain}"
                headers = {"x-apikey": self.API_KEYS["VIRUSTOTAL"]}
                res = await asyncio.to_thread(
                    requests.get, url, headers=headers, timeout=5
                )
                if res.status_code == 200:
                    stats = (
                        res.json()
                        .get("data", {})
                        .get("attributes", {})
                        .get("last_analysis_stats", {})
                    )
                    malicious = stats.get("malicious", 0)
                    sources.append(
                        {
                            "source": "VirusTotal",
                            "status": "MALICIOUS" if malicious > 0 else "CLEAN",
                            "malicious_votes": malicious,
                            "harmless": stats.get("harmless", 0),
                            "undetected": stats.get("undetected", 0),
                        }
                    )
            except Exception as e:
                logger.error(f"Error VirusTotal API: {e}")
                sources.append(
                    {"source": "VirusTotal", "status": "ERROR", "note": str(e)[:200]}
                )

        if self.API_KEYS["GOOGLE_SAFE"]:
            try:
                url = f"https://safebrowsing.googleapis.com/v4/threatMatches:find?key={self.API_KEYS['GOOGLE_SAFE']}"
                payload = {
                    "client": {"clientId": "scanner-app", "clientVersion": "1.0.0"},
                    "threatInfo": {
                        "threatTypes": [
                            "MALWARE",
                            "SOCIAL_ENGINEERING",
                            "UNWANTED_SOFTWARE",
                        ],
                        "platformTypes": ["ANY_PLATFORM"],
                        "threatEntryTypes": ["URL"],
                        "threatEntries": [{"url": f"http://{domain}/"}],
                    },
                }
                res = await asyncio.to_thread(
                    requests.post, url, json=payload, timeout=5
                )
                if res.status_code == 200:
                    matches = res.json().get("matches", [])
                    sources.append(
                        {
                            "source": "Google Safe Browsing",
                            "status": "MALICIOUS" if matches else "CLEAN",
                            "matches": len(matches),
                        }
                    )
            except Exception as e:
                logger.error(f"Error Google Safe Browsing API: {e}")
                sources.append(
                    {
                        "source": "Google Safe Browsing",
                        "status": "ERROR",
                        "note": str(e)[:200],
                    }
                )

        try:
            url = f"https://www.crdf.fr/{domain}"
            response = await asyncio.to_thread(requests.get, url, timeout=5)
            if response.status_code == 200:
                data = response.json()
                sources.append(
                    {
                        "source": "CRDF Labs (FREE)",
                        "status": "MALICIOUS"
                        if data.get("danger_score", 0) > 0
                        else "CLEAN",
                    }
                )
        except Exception as e:
            logger.debug(f"CRDF failed: {e}")

        # ── AbuseIPDB / GreyNoise / ThreatFox / URLHaus ──
        verdict = ""
        if include_intel:
            try:
                intel = await self.check_threat_intel(domain)
                if isinstance(intel, dict):
                    for r in intel.get("results", []):
                        if r.get("status") not in ("SKIPPED",):
                            sources.append(r)
                    verdict = intel.get("verdict", "")
            except Exception as e:
                logger.debug(f"Threat intel aggregation failed: {e}")

        if not sources:
            return {"status": "CLEAN", "note": "API KEYS NOT FOUND", "sources": []}

        overall = "CLEAN"
        for s in sources:
            if s.get("status") == "MALICIOUS":
                overall = "MALICIOUS"
                break
        if overall != "MALICIOUS" and any(
            s.get("status") in ("SUSPICIOUS", "NOISE") for s in sources
        ):
            overall = "SUSPICIOUS"
        return {"status": overall, "verdict": verdict or overall, "sources": sources}

    async def check_threat_intel(self, target):
        logger.debug("Trying to get threat intel")
        from src.modules.threat_intel import ThreatIntel

        target = (
            (target or "")
            .strip()
            .lower()
            .removeprefix("http://")
            .removeprefix("https://")
            .split("/")[0]
        )
        resolved_ip = ""
        try:
            resolved_ip = await asyncio.to_thread(socket.gethostbyname, target)
        except Exception:
            resolved_ip = ""
        ti = ThreatIntel(
            abuseipdb_api_key=self.API_KEYS.get("ABUSEIPDB", ""),
            greynoise_api_key=self.API_KEYS.get("GREYNOISE", ""),
            ipgeolocation_api_key=self.API_KEYS.get("IPGEOLOCATION", ""),
            ip2locationio_api_key=self.API_KEYS.get("IP2LOCATIONIO", ""),
        )
        return await ti.aggregate(target, resolved_ip=resolved_ip)

    async def check_netapi(self, target):
        """Check a domain or IP against the NetAPI compromised feed."""
        logger.debug("Trying to get NetAPI data")
        from src.modules.threat_intel import ThreatIntel

        target = (
            (target or "")
            .strip()
            .lower()
            .removeprefix("http://")
            .removeprefix("https://")
            .split("/")[0]
        )
        try:
            return await ThreatIntel().check_netapi(target)
        except Exception as e:
            logger.debug(f"NetAPI check failed for {target}: {e}")
            return {
                "source": "NetAPI",
                "status": "ERROR",
                "note": str(e)[:200],
            }

    async def scan_js_secrets(self, domain, max_files=15):
        logger.debug("Trying to scan JS secrets")
        from src.modules.js_secrets import scan_domain_js

        try:
            return await scan_domain_js(domain, max_files=max_files)
        except Exception as e:
            logger.error(f"JS secrets scan error: {e}")
            return {"domain": domain, "error": str(e)}

    SUBDOMAIN_WORDLIST = [
        "www",
        "mail",
        "ftp",
        "api",
        "dev",
        "test",
        "stage",
        "staging",
        "prod",
        "admin",
        "portal",
        "blog",
        "shop",
        "forum",
        "vpn",
        "remote",
        "mx",
        "webmail",
        "cpanel",
        "whm",
        "ns1",
        "ns2",
        "dns",
        "cdn",
        "static",
        "assets",
        "img",
        "images",
        "media",
        "files",
        "docs",
        "drive",
        "cloud",
        "app",
        "mobile",
        "beta",
        "alpha",
        "demo",
        "sandbox",
        "internal",
        "intranet",
        "extranet",
        "crm",
        "erp",
        "hr",
        "pay",
        "billing",
        "secure",
        "login",
        "sso",
        "auth",
        "oauth",
        "git",
        "gitlab",
        "github",
        "jira",
        "confluence",
        "jenkins",
        "ci",
        "cd",
        "monitoring",
        "grafana",
        "kibana",
        "elastic",
        "db",
        "mysql",
        "postgres",
        "redis",
        "mongo",
        "kafka",
        "rabbit",
        "proxy",
        "gw",
        "gateway",
        "edge",
        "origin",
        "m",
        "wap",
        "old",
        "new",
        "v2",
        "vpn2",
        "backup",
        "mirror",
        "status",
        "health",
        "metrics",
        "logs",
        "sentry",
        "analytics",
        "ads",
        "cdn1",
        "cdn2",
        "s1",
        "s2",
        "lb",
        "balancer",
        "k8s",
        "docker",
        "registry",
        "artifacts",
        "packages",
        "releases",
        "support",
        "help",
        "helpdesk",
        "ticket",
        "chat",
        "meet",
        "zoom",
        "call",
        "video",
        "stream",
        "live",
        "news",
        "press",
        "events",
        "careers",
        "jobs",
        "partner",
        "partners",
        "reseller",
        "affiliate",
        "checkout",
        "cart",
        "order",
        "account",
        "profile",
        "user",
        "dashboard",
        "console",
        "panel",
        "manage",
        "my",
        "id",
        "devops",
        "secops",
        "soc",
        "siem",
        "waf",
        "fw",
        "ids",
        "honeypot",
    ]

    async def _subdomains_ddg(self, domain):
        def _search():
            local = set()
            try:
                with DDGS() as ddgs:
                    for r in ddgs.text(f"site:{domain} -www", max_results=200):
                        url = r.get("href")
                        if url:
                            host = urlparse(url).hostname
                            if host and (host == domain or host.endswith("." + domain)):
                                local.add(host.lower())
            except Exception as e:
                logger.debug(f"DDG subdomains failed: {e}")
            return local

        return await asyncio.to_thread(_search)

    async def _crtsh_json(self, query):
        """Fetch crt.sh JSON for ``query`` with one retry on server errors.

        crt.sh regularly answers ``502`` under load; a single short retry turns
        a transient failure into a usable result instead of an empty field.
        """

        def _fetch():
            last = None
            for _ in range(2):
                try:
                    scraper = cloudscraper.create_scraper()
                    resp = scraper.get(
                        f"https://crt.sh/?q={query}&output=json",
                        timeout=30,
                        headers={"User-Agent": self.ua.random},
                    )
                except Exception as e:  # network/timeout
                    last = e
                    continue
                if resp.status_code == 200:
                    try:
                        return resp.json()
                    except Exception as e:
                        last = e
                        continue
                last = f"HTTP {resp.status_code}"
                if resp.status_code < 500:
                    break
            logger.debug(f"crt.sh request failed: {last}")
            return None

        return await asyncio.to_thread(_fetch)

    async def _subdomains_crtsh(self, domain):
        data = await self._crtsh_json(f"%25.{domain}")
        if not data:
            return set()
        out = set()
        for entry in data:
            for name in str(entry.get("name_value", "")).split("\n"):
                name = name.strip().lower().lstrip("*.")
                if name == domain or name.endswith("." + domain):
                    out.add(name)
        return out

    async def _subdomains_otx(self, domain):
        def _fetch():
            try:
                resp = requests.get(
                    f"https://otx.alienvault.com/api/v1/indicators/domain/{domain}/passive_dns",
                    timeout=15,
                    headers={"User-Agent": self.ua.random},
                )
                if resp.status_code != 200:
                    return set()
                out = set()
                for row in resp.json().get("passive_dns", []):
                    host = str(row.get("hostname", "")).lower().lstrip("*.")
                    if host == domain or host.endswith("." + domain):
                        out.add(host)
                return out
            except Exception as e:
                logger.debug(f"OTX subdomains failed: {e}")
                return set()

        return await asyncio.to_thread(_fetch)

    async def _subdomains_hackertarget(self, domain):
        def _fetch():
            try:
                resp = requests.get(
                    f"https://api.hackertarget.com/hostsearch/?q={domain}", timeout=15
                )
                if resp.status_code != 200 or "error" in resp.text.lower():
                    return set()
                out = set()
                for ln in resp.text.strip().split("\n"):
                    host = ln.split(",")[0].strip().lower()
                    if host == domain or host.endswith("." + domain):
                        out.add(host)
                return out
            except Exception as e:
                logger.debug(f"HackerTarget subdomains failed: {e}")
                return set()

        return await asyncio.to_thread(_fetch)

    async def _subdomains_anubis(self, domain):
        def _fetch():
            try:
                resp = requests.get(
                    f"https://jldc.me/anubis/subdomains/{domain}",
                    timeout=15,
                    headers={"User-Agent": self.ua.random},
                )
                if resp.status_code != 200:
                    return set()
                data = resp.json()
                subs = data if isinstance(data, list) else data.get("subdomains", [])
                out = set()
                for s in subs:
                    host = str(s).strip().lower().lstrip("*.")
                    if host == domain or host.endswith("." + domain):
                        out.add(host)
                return out
            except Exception as e:
                logger.debug(f"AnubisDB subdomains failed: {e}")
                return set()

        return await asyncio.to_thread(_fetch)

    async def _certspotter_issuances(self, domain):
        """Return Cert Spotter issuances for ``domain`` or ``None`` on failure.

        Cert Spotter is a free, key-less Certificate Transparency API used as a
        fallback when crt.sh is unavailable and to enrich subdomain discovery.
        """

        def _fetch():
            try:
                resp = requests.get(
                    "https://api.certspotter.com/v1/issuances",
                    params={
                        "domain": domain,
                        "include_subdomains": "true",
                        "expand": "dns_names",
                    },
                    timeout=20,
                    headers={"User-Agent": self.ua.random},
                )
                if resp.status_code != 200:
                    return None
                data = resp.json()
                return data if isinstance(data, list) else None
            except Exception as e:
                logger.debug(f"Cert Spotter failed: {e}")
                return None

        return await asyncio.to_thread(_fetch)

    async def _subdomains_certspotter(self, domain):
        data = await self._certspotter_issuances(domain)
        if not data:
            return set()
        out = set()
        for entry in data:
            for name in entry.get("dns_names", []):
                host = str(name).strip().lower().lstrip("*.")
                if host == domain or host.endswith("." + domain):
                    out.add(host)
        return out

    async def _subdomains_brute(self, domain, wordlist=None, concurrency=40):
        words = wordlist or self.SUBDOMAIN_WORDLIST
        sem = asyncio.Semaphore(concurrency)
        found = set()

        # Detect wildcard DNS first: if ``*.domain`` resolves, every label
        # would otherwise appear to exist and flood the results.
        wildcard = await self._resolve_ips(f"{uuid.uuid4().hex}.{domain}")
        if wildcard:
            logger.info(
                f"Wildcard DNS detected for {domain} "
                f"({', '.join(sorted(wildcard))}); filtering brute hits"
            )

        async def _probe(label):
            async with sem:
                host = f"{label}.{domain}"
                ips = await self._resolve_ips(host)
                if not ips:
                    return
                if wildcard and ips <= wildcard:
                    return
                found.add(host.lower())

        await asyncio.gather(*[_probe(w) for w in words])
        return found

    async def find_subdomains(self, domain, use_brute=True, wordlist=None):
        logger.debug("Trying to find subdomains")
        try:
            domain = self._normalize_host(domain)
            if not domain:
                return {"domain": domain, "error": "Invalid domain"}
            ddg, crt, certspotter, otx, ht, anubis = await asyncio.gather(
                self._subdomains_ddg(domain),
                self._subdomains_crtsh(domain),
                self._subdomains_certspotter(domain),
                self._subdomains_otx(domain),
                self._subdomains_hackertarget(domain),
                self._subdomains_anubis(domain),
            )
            per_source = {
                "DuckDuckGo": ddg,
                "crt.sh": crt,
                "Cert Spotter": certspotter,
                "AlienVault OTX": otx,
                "HackerTarget": ht,
                "AnubisDB": anubis,
            }
            if use_brute:
                per_source["DNS brute"] = await self._subdomains_brute(
                    domain, wordlist=wordlist
                )

            all_subs = sorted(set().union(*per_source.values())) if per_source else []
            return {
                "domain": domain,
                "total": len(all_subs),
                "subdomains": all_subs,
                "sources": {
                    src: sorted(subs) for src, subs in per_source.items() if subs
                },
            }

        except Exception as e:
            logger.error(f"Subdomains: Error: {e}")
            return {"domain": domain, "error": str(e)}

    async def get_security_txt(self, domain):
        logger.debug("Trying to find security.txt")

        try:
            response = await asyncio.to_thread(
                requests.get, f"https://{domain}/.well-known/security.txt", timeout=5
            )
            found = response.status_code != 404
            return {
                "domain": domain,
                "found": found,
                "status": response.status_code,
                "content": response.text if found else "",
            }
        except Exception as e:
            logger.error(f"Security.txt: Error: {e}")
            return {"domain": domain, "error": str(e)}

    async def get_cookies(self, domain):
        logger.debug("Trying to get cookies")

        try:
            response = await asyncio.to_thread(
                requests.get, f"https://{domain}", timeout=5
            )

            cookies = []
            for cookie in response.cookies:
                cookies.append(
                    {
                        "name": cookie.name,
                        "value": cookie.value,
                        "domain": cookie.domain,
                        "path": cookie.path,
                        "secure": bool(cookie.secure),
                        "httponly": cookie.has_nonstandard_attr("HttpOnly"),
                    }
                )
            return {"domain": domain, "count": len(cookies), "cookies": cookies}
        except Exception as e:
            logger.error(f"Cookies: Error: {e}")
            return {"domain": domain, "error": str(e)}

    async def get_certificate_transparency(self, domain):
        logger.debug("Trying to get Certificate Transparency logs")
        try:
            data = await self._crtsh_json(domain)
            source = "crt.sh"
            if data is None:
                cs = await self._certspotter_issuances(domain)
                if cs is None:
                    return {
                        "domain": domain,
                        "error": "crt.sh and Cert Spotter unavailable",
                    }
                source = "Cert Spotter"
                data = [
                    {
                        "id": e.get("id"),
                        "name_value": "\n".join(e.get("dns_names", [])),
                        "issuer_name": "",
                        "common_name": (e.get("dns_names") or [""])[0],
                        "not_before": e.get("not_before", ""),
                        "not_after": e.get("not_after", ""),
                        "serial_number": str(e.get("cert_sha256", ""))[:16],
                    }
                    for e in cs
                ]
            if not data:
                return {
                    "domain": domain,
                    "source": source,
                    "total": 0,
                    "domains": [],
                    "issuers": [],
                    "certs": [],
                }

            unique_domains = set()
            unique_issuers = set()
            certs = []
            for entry in data[:100]:
                names = entry.get("name_value", "")
                for n in names.split("\n"):
                    unique_domains.add(n.strip().lower())
                issuer = entry.get("issuer_name", "")
                unique_issuers.add(issuer)
                certs.append(
                    {
                        "id": entry.get("id"),
                        "issuer": issuer,
                        "common_name": entry.get("common_name", ""),
                        "not_before": entry.get("not_before", ""),
                        "not_after": entry.get("not_after", ""),
                        "serial": entry.get("serial_number", ""),
                    }
                )

            return {
                "domain": domain,
                "source": source,
                "total": min(len(data), 100),
                "domains": sorted(d for d in unique_domains if d),
                "issuers": sorted(i for i in unique_issuers if i),
                "certs": certs,
            }

        except requests.exceptions.Timeout:
            return {"domain": domain, "error": "crt.sh request timed out (30s)"}
        except requests.exceptions.RequestException as e:
            logger.error(f"Certificate Transparency request error: {e}")
            return {
                "domain": domain,
                "error": f"Certificate Transparency request error: {e}",
            }
        except Exception as e:
            logger.error(f"Certificate Transparency error: {e}")
            return {"domain": domain, "error": f"Certificate Transparency error: {e}"}

    async def get_social_tags(self, domain):
        logger.debug("Trying to get social tags")
        try:
            response = await asyncio.to_thread(
                requests.get, f"https://{domain}", timeout=5
            )
            soup = BeautifulSoup(response.text, "html.parser")

            tags = {}
            for meta in soup.find_all("meta"):
                key = meta.get("property") or meta.get("name")
                if not key:
                    continue
                if isinstance(key, list):
                    key = " ".join(key)
                if key.startswith("og:") or key.startswith("twitter:"):
                    tags[key] = meta.get("content", "")

            return {"domain": domain, "count": len(tags), "tags": tags}
        except Exception as e:
            logger.error(f"Social tags: Error: {e}")
            return {"domain": domain, "error": str(e)}
