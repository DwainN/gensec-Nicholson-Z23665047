# IP Threat Triage Agent

An agentic defensive-security tool. Point it at a server log (or give it IP addresses) and it
finds the attacking IPs, checks each one against three threat-intelligence services, scores
them, and writes the firewall rules to block the bad ones, for you to review and run.

| Piece | File | Role |
|---|---|---|
| MCP server | `threat_server.py` | Six tools: log parsing, AbuseIPDB, GreyNoise, AlienVault OTX, combined triage score, firewall-rule generation |
| MCP client / agent | `app.py` | Starts the server over STDIO, loads its tools with `langchain-mcp-adapters`, runs a LangGraph ReAct agent on Gemini |
| Skill | `skills/ip-triage/SKILL.md` | The analyst workflow and report format the agent follows |
| Demo data | `sample_logs/auth.log`, `sample_logs/ufw.log` | SSH brute-force and firewall-block logs |

## Setup

```bash
cd final
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # then put your keys in .env
```

Free API keys:

- **Gemini** (required): https://aistudio.google.com/apikey
- **AbuseIPDB**: https://www.abuseipdb.com/account/api
- **AlienVault OTX**: https://otx.alienvault.com/api
- **GreyNoise** (optional, works without a key): https://viz.greynoise.io/account/api-key

Keys are read from `.env`, which `.gitignore` keeps out of the repository.

## Run

```bash
python app.py                                   # interactive chat (type "exit" to quit)
python app.py --query "Analyze auth.log"        # one question, then exit
```

The console shows each tool the agent calls (`[tool] name(args)`) and then its answer.

### Demo prompts

1. `Analyze auth.log and tell me which IPs I should block.`
2. `Is 8.8.8.8 malicious?` (a known-benign service: should be ALLOW)
3. `Check 185.220.101.45 on GreyNoise only.`
4. `Give me iptables rules for every IP you said to block.`
5. `Now check ufw.log. Did any of the same attackers show up?` (uses conversation memory)

### Limitations to show

- `Analyze ../app.py` or `/etc/passwd`: refused, because only files inside `LOG_DIR` can be read.
- `Triage 192.168.1.20`: refused, because private and reserved IPs have no threat-intel data.
- Remove `ABUSEIPDB_API_KEY` from `.env`: the verdict still comes back, the missing source is
  reported, and the score uses the remaining sources. With every source down the verdict is
  `UNKNOWN`, never `ALLOW`.
- Free-tier rate limits: AbuseIPDB allows 1,000 checks a day, and GreyNoise Community without a
  key allows only a few lookups a day.
- IPv4-only log parsing; GreyNoise Community covers IPv4 only.
- The score is a weighted heuristic (AbuseIPDB up to 60 points, GreyNoise +30/+10/-20, OTX
  3 points per pulse up to 30), not a trained model.
- Firewall rules are generated, never executed. A human has to review and run them.
