"""CRM/OSS lookup for the B2B troubleshoot tool.

Maps a customer ID to the (router IP, interface, customer name) tuple
the operator needs to dispatch a troubleshoot command.  In production
this would hit the real CRM/OSS via REST/SOAP/etc.
"""

from __future__ import annotations

# Tiny in-memory fixture so the UI is exercisable offline.
_CUSTOMERS: dict[str, dict[str, str]] = {
    "cust-1001": {
        "customer_id": "cust-1001",
        "customer_name": "Acme Logistics",
        "router_ip": "10.20.30.1",
        "interface": "ether5",
    },
    "cust-1002": {
        "customer_id": "cust-1002",
        "customer_name": "BluePort Bank",
        "router_ip": "10.20.30.2",
        "interface": "sfp-sfpplus1",
    },
    "cust-1003": {
        "customer_id": "cust-1003",
        "customer_name": "City Hospital",
        "router_ip": "10.20.31.1",
        "interface": "ether2",
    },
    "cust-1004": {
        "customer_id": "cust-1004",
        "customer_name": "DeltaMart",
        "router_ip": "10.20.31.2",
        "interface": "ether3",
    },
    # Real customer — P2P link keeps dropping.  Customer-side IP/30 is
    # 192.168.200.22/30, our side is 192.168.200.21/30 on ether2.
    "cust-2001": {
        "customer_id": "cust-2001",
        "customer_name": "Badal",
        "router_ip": "27.147.219.158",
        "router_port": 22,
        "router_user": "admin",
        "router_password": "admin@123",
        "interface": "ether2",
        "customer_ip": "192.168.200.22/30",
        "our_ip": "192.168.200.21/30",
    },
}


def lookup(customer_id: str) -> dict[str, str] | None:
    """Return the router/interface info for ``customer_id``.

    Returns ``None`` when the customer is not known.  Real
    implementation would query the CRM/OSS via REST/SOAP/etc.
    """
    rec = _CUSTOMERS.get(customer_id.strip().lower())
    if rec is None:
        return None
    return dict(rec)
