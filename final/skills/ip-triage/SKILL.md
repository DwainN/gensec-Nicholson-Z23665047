---
name: ip-triage
description: Use to triage suspicious IP addresses or the IPs found in a log file, decide whether to block them, and produce firewall rules for the ones that should be blocked.
---

# IP threat triage

## Tools (from the ip-threat-triage MCP server)

| Tool | Use it to |
|---|---|
| `extract_ips_from_log(filename, max_ips)` | Find the public IPs in a log file, ranked by failed/denied attempts |
| `triage_ip(ip)` | Get one combined risk score and verdict from AbuseIPDB, GreyNoise and OTX |
| `check_abuseipdb` / `check_greynoise` / `check_otx` | Drill into a single source when the user asks about it |
| `generate_block_rules(ips, firewall)` | Produce ufw / iptables / nftables commands (never executed) |

## Workflow

1. **Collect the IPs.** If the user names a log file, call `extract_ips_from_log` first.
   If the file is not found, show the user the `available_logs` list.
   If the user gives IPs directly, use those.
2. **Triage each IP** with `triage_ip`, at most 10 IPs per request.
   Do not triage private, loopback or reserved addresses; say they were skipped.
3. **Report** using the format below.
4. **Recommend action.** Offer to call `generate_block_rules` only for IPs whose verdict is BLOCK,
   unless the user explicitly asks for others. Use the firewall the user names; default to `ufw`.
5. **Never claim a rule was applied.** The commands are for the user to review and run.

## Report format

Start with one sentence summarising the result, then a table:

| IP | Risk score | Verdict | Key evidence | Failed attempts (log only) |
|---|---|---|---|---|

Then:

- **Sources unavailable:** list any source that returned an error (missing API key, rate limit,
  network failure) and say the score is based on the remaining sources only.
- **Next step:** one concrete recommendation (block, watch, or no action).

## Rules

- Base every verdict on tool output. Do not invent reputation data.
- A known benign service (GreyNoise RIOT, e.g. public DNS or a search crawler) should not be
  blocked even if it appears in a log, unless the user insists.
- If every source failed for an IP, the verdict is "UNKNOWN", not ALLOW.
