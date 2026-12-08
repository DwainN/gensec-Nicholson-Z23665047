"""IP Threat Triage MCP server.

Exposes defensive threat-intelligence tools over MCP (STDIO transport):

* ``extract_ips_from_log``  - pull public IPs and failed-auth counts out of a log file
* ``check_abuseipdb``       - AbuseIPDB abuse-confidence lookup
* ``check_greynoise``       - GreyNoise Community scanner / benign-service lookup
* ``check_otx``             - AlienVault OTX threat-pulse lookup

API keys are read from environment variables (see ``.env.example``); none are
stored in source code.
"""

import ipaddress
import os
import re
from collections import Counter
from pathlib import Path

import requests
from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

mcp = FastMCP("ip-threat-triage", log_level="WARNING")

LOG_DIR = Path(os.getenv("LOG_DIR") or BASE_DIR / "sample_logs").resolve()
HTTP_TIMEOUT_SECONDS = 10

# Log lines containing any of these markers count as failed / denied attempts.
FAILURE_MARKERS = (
    "failed password",
    "invalid user",
    "authentication failure",
    "connection closed by authenticating user",
    "[ufw block]",
    "deny",
)
IPV4_PATTERN = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")


def _public_ip(value: str) -> str:
    """Validate that ``value`` is a public (globally routable) IP address.

    Args:
        value: Candidate IP address string.

    Returns:
        The normalised IP address string.

    Raises:
        ValueError: If the value is not an IP address, or is private, loopback,
            reserved or otherwise not globally routable.
    """
    ip = ipaddress.ip_address(value.strip())
    if not ip.is_global:
        raise ValueError(f"{ip} is not a public IP address (private, loopback or reserved)")
    return str(ip)


def _get_json(url: str, headers: dict, params: dict | None = None) -> tuple[int, dict]:
    """Send a GET request and decode the JSON body.

    Args:
        url: Endpoint URL.
        headers: Request headers (API keys go here, never in the URL).
        params: Optional query-string parameters.

    Returns:
        Tuple of (HTTP status code, decoded JSON body or empty dict).
    """
    response = requests.get(url, headers=headers, params=params, timeout=HTTP_TIMEOUT_SECONDS)
    try:
        body = response.json()
    except ValueError:
        body = {}
    return response.status_code, body


def _lookup_abuseipdb(ip: str) -> dict:
    """Query AbuseIPDB for an IP's abuse confidence score (requires ABUSEIPDB_API_KEY)."""
    api_key = os.getenv("ABUSEIPDB_API_KEY")
    if not api_key:
        return {"source": "abuseipdb", "error": "ABUSEIPDB_API_KEY is not set"}
    status, body = _get_json(
        "https://api.abuseipdb.com/api/v2/check",
        headers={"Key": api_key, "Accept": "application/json"},
        params={"ipAddress": ip, "maxAgeInDays": 90},
    )
    if status != 200:
        return {"source": "abuseipdb", "error": f"HTTP {status}: {body.get('errors', body)}"}
    data = body.get("data", {})
    return {
        "source": "abuseipdb",
        "abuse_confidence_score": data.get("abuseConfidenceScore", 0),
        "total_reports": data.get("totalReports", 0),
        "distinct_reporters": data.get("numDistinctUsers", 0),
        "last_reported_at": data.get("lastReportedAt"),
        "country": data.get("countryCode"),
        "isp": data.get("isp"),
        "usage_type": data.get("usageType"),
        "is_tor": data.get("isTor", False),
        "is_whitelisted": data.get("isWhitelisted", False),
    }


def _lookup_greynoise(ip: str) -> dict:
    """Query the GreyNoise Community API (GREYNOISE_API_KEY optional, raises rate limits)."""
    headers = {"Accept": "application/json"}
    api_key = os.getenv("GREYNOISE_API_KEY")
    if api_key:
        headers["key"] = api_key
    status, body = _get_json(f"https://api.greynoise.io/v3/community/{ip}", headers=headers)
    if status == 404:
        # GreyNoise answers 404 for IPs it has never seen scanning the internet.
        return {"source": "greynoise", "seen_scanning": False, "classification": "not observed"}
    if status != 200:
        return {"source": "greynoise", "error": f"HTTP {status}: {body.get('message', body)}"}
    return {
        "source": "greynoise",
        "seen_scanning": body.get("noise", False),
        "known_benign_service": body.get("riot", False),
        "classification": body.get("classification", "unknown"),
        "actor_name": body.get("name"),
        "last_seen": body.get("last_seen"),
        "link": body.get("link"),
    }


def _lookup_otx(ip: str) -> dict:
    """Query AlienVault OTX for threat pulses mentioning an IPv4 address (requires OTX_API_KEY)."""
    api_key = os.getenv("OTX_API_KEY")
    if not api_key:
        return {"source": "otx", "error": "OTX_API_KEY is not set"}
    ip_type = "IPv6" if ipaddress.ip_address(ip).version == 6 else "IPv4"
    status, body = _get_json(
        f"https://otx.alienvault.com/api/v1/indicators/{ip_type}/{ip}/general",
        headers={"X-OTX-API-KEY": api_key},
    )
    if status != 200:
        return {"source": "otx", "error": f"HTTP {status}"}
    pulse_info = body.get("pulse_info", {})
    pulses = pulse_info.get("pulses", [])
    return {
        "source": "otx",
        "pulse_count": pulse_info.get("count", 0),
        "recent_pulse_names": [pulse.get("name") for pulse in pulses[:5]],
        "country": body.get("country_name"),
    }


def _safe_lookup(lookup, ip: str, source: str) -> dict:
    """Run one lookup, turning network failures into an error entry instead of an exception."""
    try:
        return lookup(ip)
    except requests.RequestException as exc:
        return {"source": source, "error": f"network error: {exc.__class__.__name__}"}


@mcp.tool()
def extract_ips_from_log(filename: str, max_ips: int = 10) -> dict:
    """Extract public IP addresses from a log file and rank them by failed attempts.

    Only files inside the configured LOG_DIR can be read. Private, loopback and
    reserved addresses are skipped because threat-intel services have no data
    on them.

    Args:
        filename: Log file name relative to LOG_DIR (e.g. "auth.log").
        max_ips: Maximum number of IPs to return (1-50).

    Returns:
        Dict with the ranked IPs (total lines and failed/denied lines per IP)
        and the number of non-public addresses skipped.
    """
    log_path = (LOG_DIR / filename).resolve()
    if not log_path.is_relative_to(LOG_DIR):
        return {"error": "Access denied: the file must be inside the log directory"}
    if not log_path.is_file():
        available = sorted(path.name for path in LOG_DIR.glob("*") if path.is_file())
        return {"error": f"Log file not found: {filename}", "available_logs": available}

    total_hits: Counter = Counter()
    failure_hits: Counter = Counter()
    skipped = set()
    with log_path.open(encoding="utf-8", errors="replace") as log_file:
        for line in log_file:
            is_failure = any(marker in line.lower() for marker in FAILURE_MARKERS)
            for candidate in IPV4_PATTERN.findall(line):
                try:
                    ip = _public_ip(candidate)
                except ValueError:
                    skipped.add(candidate)
                    continue
                total_hits[ip] += 1
                if is_failure:
                    failure_hits[ip] += 1

    limit = max(1, min(max_ips, 50))
    ranked = sorted(total_hits, key=lambda ip: (failure_hits[ip], total_hits[ip]), reverse=True)
    return {
        "log_file": log_path.name,
        "unique_public_ips": len(total_hits),
        "skipped_non_public_ips": sorted(skipped),
        "top_ips": [
            {"ip": ip, "lines": total_hits[ip], "failed_or_denied": failure_hits[ip]}
            for ip in ranked[:limit]
        ],
    }


@mcp.tool()
def check_abuseipdb(ip: str) -> dict:
    """Look up an IP's abuse reports on AbuseIPDB (last 90 days).

    Args:
        ip: Public IPv4 or IPv6 address.

    Returns:
        Abuse confidence score (0-100), report counts, ISP, country and Tor status.
    """
    try:
        return _safe_lookup(_lookup_abuseipdb, _public_ip(ip), "abuseipdb")
    except ValueError as exc:
        return {"error": str(exc)}


@mcp.tool()
def check_greynoise(ip: str) -> dict:
    """Check whether GreyNoise has seen an IP mass-scanning the internet.

    Args:
        ip: Public IPv4 address.

    Returns:
        Whether the IP is internet background noise, a known benign service
        (e.g. a search-engine crawler or public DNS), and its classification.
    """
    try:
        return _safe_lookup(_lookup_greynoise, _public_ip(ip), "greynoise")
    except ValueError as exc:
        return {"error": str(exc)}


@mcp.tool()
def check_otx(ip: str) -> dict:
    """Look up AlienVault OTX threat pulses that reference an IP.

    Args:
        ip: Public IPv4 or IPv6 address.

    Returns:
        Number of community threat pulses mentioning the IP and up to five pulse names.
    """
    try:
        return _safe_lookup(_lookup_otx, _public_ip(ip), "otx")
    except ValueError as exc:
        return {"error": str(exc)}


if __name__ == "__main__":
    mcp.run(transport="stdio")
