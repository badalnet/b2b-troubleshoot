# B2B Router Troubleshoot

A small FastAPI + single-page UI for NOC engineers to look up a B2B customer
in the CRM and run a battery of MikroTik RouterOS diagnostic commands against
their edge router, returning parsed + colourised output.

Designed for one workflow: **"customer calls in saying they're down → look
them up, click one button, see the diagnosis."**

---

## Project layout

```
b2b_troubleshoot/
├── app.py              FastAPI backend — /api/resolve, /api/troubleshoot, etc.
├── crm_lookup.py       In-memory fixture CRM (customer → router + creds)
├── ssh_executor.py     SSH dispatch (paramiko / netmiko) + mock fallback
├── parser.py           Line-by-line output classifier (ok / warn / error)
├── static/
│   ├── index.html      3-panel UI
│   ├── app.css         Dark theme
│   └── app.js          UI logic
├── test_api.py         End-to-end smoke test (mocked SSH)
├── run_and_test.ps1    PowerShell launcher + smoke test
└── requirements.txt
```

---

## Quick start

```powershell
# 1. Activate the venv (already has fastapi / uvicorn / pydantic / paramiko)
& d:\Puko\.venv\Scripts\Activate.ps1

# 2. Start the server (mock SSH — no real router needed for development)
cd D:\Puko\b2b_troubleshoot
$env:MOCK_SSH = "1"
d:\Puko\.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8000

# 3. Open the UI
start http://127.0.0.1:8000/

# 4. Try a customer
#    cust-1001  …  …  …  …  …  generic B2B customer
#    cust-2001  …  …  …  …  …  Badal — real link-down case
```

To connect to a real router, **unset** `MOCK_SSH`:

```powershell
Remove-Item Env:\MOCK_SSH
d:\Puko\.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8000
```

The SSH executor will fall back to paramiko (which is in `requirements.txt`).
netmiko is optional — install it for richer device-specific handling.

---

## Use case: customer "Badal" reports link is down

Customer: **Badal**  ·  Router: `27.147.219.158:22`  ·  User: `admin` /
`admin@123`  ·  Interface: `ether2`  ·  Customer IP: `192.168.200.22/30`
(our side: `192.168.200.21/30`)

### Step 1 — open the UI

Navigate to <http://127.0.0.1:8000/>. The form is pre-filled with
`cust-2001`.

### Step 2 — resolve

Click **Resolve**. The info panel populates with:

| Field        | Value                  |
|--------------|------------------------|
| Customer     | Badal                  |
| Customer ID  | cust-2001              |
| Router IP    | 27.147.219.158         |
| Our IP /30   | 192.168.200.21/30      |
| Customer IP  | 192.168.200.22/30      |
| Interface    | ether2                 |

### Step 3 — diagnose

Click **⚠ Why is this customer down?** — the button runs a 6-command
battery on the real router:

```routeros
/interface print stats where name=ether2
/interface monitor-traffic ether2 duration=2
/ip address print where interface=ether2
/ip arp print where interface=ether2
/ip route print where dst-address=0.0.0.0/0
/ping 192.168.200.22 count=5 interface=ether2
```

### Sample live result

| Signal | What we see | Meaning |
|---|---|---|
| `monitor-traffic ether2` | `0 bps` both directions, 0 errors | L1 link is up, no traffic |
| `ip address` | `192.168.200.21/30` on ether2 | Our side is configured |
| `ip arp` | `192.168.200.22 status=failed` | Customer's device is **not answering ARP** |
| `ip route 0.0.0.0/0` | `→ 27.147.219.157` | Default route healthy |
| `ping 192.168.200.22` | `5 sent, 0 received, 100% loss` | Customer side unreachable |

**Verdict:** L1 is fine, our side is fine, the default route is fine — but
the **customer's CPE on 192.168.200.22 is silent**. Most likely a powered-off
or hung customer router. Recommend calling the customer to confirm device
state; if unreachable, dispatch a field tech.

---

## API reference

### `POST /api/resolve`

Look up a customer in the CRM.

```json
// request
{ "customer_id": "cust-2001" }

// 200 response
{
  "customer_id":   "cust-2001",
  "router_ip":     "27.147.219.158",
  "interface":     "ether2",
  "customer_name": "Badal",
  "customer_ip":   "192.168.200.22/30",
  "our_ip":        "192.168.200.21/30",
  "router_port":   22,
  "router_user":   "admin"
}
```

### `POST /api/troubleshoot`

Run a single diagnostic action against the resolved customer's router.

```json
// request
{
  "customer_id": "cust-2001",
  "action":      "link_diagnose",   // see below
  "target":      ""                  // optional, defaults per action
}

// 200 response
{
  "customer_id": "cust-2001",
  "action":      "link_diagnose",
  "command":     "/interface print stats …\n/interface monitor-traffic …\n…",
  "lines": [
    { "text": "[paramiko] $ /interface print stats where name=ether2", "severity": "ok" },
    { "text": "0 ether2        0        0  0  0        0        0  …",  "severity": "ok" },
    { "text": "0 D 192.168.200.22  ether2  main  failed",              "severity": "error" }
    /* … */
  ],
  "summary": { "ok": 62, "warning": 1, "error": 7, "total": 70 }
}
```

### Actions

| Action              | What it runs                                    | When to use |
|---------------------|-------------------------------------------------|-------------|
| `ping`              | `/ping {target} count=5`                        | Quick liveness check |
| `traceroute`        | `/tool traceroute {target}`                     | Path discovery |
| `interface_status`  | `/interface print stats where name={iface}`     | Single-port L1/L2 stats |
| `link_diagnose`     | 6-command battery (stats, monitor-traffic, IP, ARP, route, ping) | Customer reports down — full one-shot diagnosis |
| `arp`               | `/ip arp print where interface={iface}`         | L2 resolution check |
| `route`             | `/ip route print`                               | Routing table snapshot |

---

## Development

### Smoke test (no real router needed)

```powershell
$env:MOCK_SSH = "1"
d:\Puko\.venv\Scripts\python.exe test_api.py
```

Covers: all 5 fixture customers resolve, all 6 actions return parsed
output, 404s for unknown customers, malformed JSON returns 422.

### Mock vs real SSH

`ssh_executor.py` checks `MOCK_SSH` env var. When set, it skips paramiko
and returns canned output. When unset, it:

1. Tries `netmiko.ConnectHandler` (if installed) with
   `device_type="mikrotik_routeros"`.
2. Falls back to `paramiko.SSHClient` with
   `allow_agent=False, look_for_keys=False, password=…` for password auth.

For multi-command actions like `link_diagnose`, the command string is
split on newlines and each line is sent in its own `exec_command` /
`send_command` call.

### Adding a new customer

Edit `crm_lookup.py` and add to `_CUSTOMERS`:

```python
"cust-3001": {
    "customer_id":    "cust-3001",
    "customer_name":  "New Customer",
    "router_ip":      "10.0.0.1",
    "router_port":    22,
    "router_user":    "admin",
    "router_password":"secret",
    "interface":      "ether3",
    "customer_ip":    "10.10.0.2/30",
    "our_ip":         "10.10.0.1/30",
},
```

### Adding a new action

In `ssh_executor.py`, add a case in `_resolve_command()` (returns the
RouterOS command string) and a matching `_mock_<action>()` function (for
offline testing). The UI gets a new `<input type="radio">` and an entry in
`actionLabel` in `app.js`.

### Line classifier

`parser.py` colourises each output line as `ok` / `warning` / `error` based
on substrings (`fail`, `timeout`, `error`, `down` → error;
`packet-loss`, `% loss` → warning; default → ok). The summary pills in
the UI count each severity so the operator can see at a glance how
healthy the output was.

---

## Security notes

- Customer router passwords are stored in plaintext in `crm_lookup.py`.
  This is a fixture for development — production should use a secrets
  store (HashiCorp Vault, AWS Secrets Manager, etc.) and load on demand.
- All API endpoints are unauthenticated. Run behind a VPN or add an
  auth layer (e.g. FastAPI `Depends(get_current_user)`) before exposing
  externally.
- The `/api/troubleshoot` endpoint shells out to the network — there is
  no input allow-listing on `target` (only the RouterOS action
  dispatcher is restricted). In production, validate `target` against
  `ipaddress.ip_network()`.

---

## License

Internal tool — no public license.
