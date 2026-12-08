"""IP Threat Triage MCP server.

Exposes defensive threat-intelligence tools over MCP (STDIO transport):

* ``extract_ips_from_log``  - pull public IPs and failed-auth counts out of a log file
"""

import ipaddress
import os
import re
from collections import Counter
from pathlib import Path

from mcp.server.fastmcp import FastMCP

BASE_DIR = Path(__file__).resolve().parent

mcp = FastMCP("ip-threat-triage", log_level="WARNING")

LOG_DIR = Path(os.getenv("LOG_DIR") or BASE_DIR / "sample_logs").resolve()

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


if __name__ == "__main__":
    mcp.run(transport="stdio")
