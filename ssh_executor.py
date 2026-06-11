"""SSH executor for the B2B router-troubleshoot tool.

Dispatches a CLI command to a customer P2P MikroTik router, optionally
through a bastion/jump host.  Two backends are supported:

  * Netmiko  (preferred, has built-in bastion support)
  * Paramiko (fallback, no bastion yet)

A ``MOCK_SSH=1`` env flag short-circuits the real network and returns a
deterministic canned response so the UI can be exercised offline.
"""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass
class SshSettings:
    """Connection settings.  In production, load from env / vault."""

    JUMP_HOST: str = "bastion.example.com"
    jump_host: str = "bastion.example.com"
    JUMP_USER: str = "noc"
    jump_user: str = "noc"
    JUMP_PORT: int = 22
    jump_port: int = 22
    ROUTER_USER: str = ""
    router_user: str = ""
    ROUTER_PORT: int = 22
    router_port: int = 22
    ROUTER_PASSWORD: str = ""
    router_password: str = ""
    SSH_KEY_PATH: str = "~/.ssh/id_rsa"
    ssh_key_path: str = "~/.ssh/id_rsa"
    MOCK_SSH: str = "0"
    mock: bool = False

    def __init__(
        self,
        jump_host: str = "bastion.example.com",
        jump_user: str = "noc",
        jump_port: int = 22,
        router_user: str = "",
        router_password: str = "",
        router_port: int = 22,
        ssh_key_path: str = "~/.ssh/id_rsa",
        mock: bool = False,
    ) -> None:
        self.jump_host = jump_host
        self.jump_user = jump_user
        self.jump_port = jump_port
        self.router_user = router_user
        self.router_password = router_password
        self.router_port = router_port
        self.ssh_key_path = ssh_key_path
        self.mock = mock


def _resolve_command(action: str, router_ip: str, interface: str, target: str) -> str:
    """Turn an action name + context into the actual CLI string."""
    if action == "ping":
        return f"/ping {target or '8.8.8.8'} count=5"
    if action == "interface_status":
        return f"/interface print stats where name={interface}"
    if action == "traceroute":
        return f"/tool traceroute {target or '8.8.8.8'}"
    if action == "arp":
        return "/ip arp print"
    if action == "route":
        return "/ip route print"
    if action == "link_diagnose":
        # "Why is this P2P link down?" — run a battery of read-only checks.
        return (
            f"/interface print stats where name={interface}\n"
            f"/interface monitor-traffic {interface} duration=2\n"
            f"/ip address print where interface={interface}\n"
            f"/ip arp print where interface={interface}\n"
            f"/ip route print where dst-address=0.0.0.0/0\n"
            f"/ping {target or '192.168.200.22'} count=5 interface={interface}\n"
        )
    raise ValueError(f"unknown action: {action!r}")


def _mock_run(command: str) -> str:
    """A deterministic canned response so the UI is exercisable offline."""
    return (
        f"[mock-ssh] $ {command}\n"
        "  status: ok\n"
        "  rx-rate: 94.2 Mbps\n"
        "  tx-rate: 88.1 Mbps\n"
        "  errors:  0\n"
    )


def _mock_diagnose(command: str) -> str:
    """Canned 'link down' diagnosis so the UI can be exercised offline."""
    return (
        f"[mock-ssh] $ /interface print stats where name=ether2\n"
        "Flags: X - disabled, R - running, D - dynamic\n"
        "  #   NAME      TYPE       ACTUAL-MTU   MAC-ADDRESS         RX-RATE     TX-RATE\n"
        "  0 R ether2    ether      1500         AA:BB:CC:00:11:22   0 bps       0 bps\n"
        "      status: link-ok (advertised: 1G, negotiated: no-link)\n"
        "      last-link-up-time: jun/09/2026 08:11:42\n"
        "      last-link-down-time: jun/09/2026 11:47:03\n"
        "      link-downs: 14\n\n"
        f"[mock-ssh] $ /ip address print where interface=ether2\n"
        "Flags: X - disabled, I - invalid, D - dynamic\n"
        "  #   ADDRESS            NETWORK         INTERFACE\n"
        "  0   192.168.200.21/30  192.168.200.20  ether2\n\n"
        f"[mock-ssh] $ /ip arp print where interface=ether2\n"
        "Flags: X - disabled, I - invalid, H - DHCP, D - dynamic, P - published, C - complete\n"
        "  #   ADDRESS            MAC-ADDRESS       INTERFACE\n"
        "  0 D 192.168.200.22     AA:BB:CC:33:44:55 ether2\n\n"
        f"[mock-ssh] $ /ping 192.168.200.22 count=5 interface=ether2\n"
        "  SEQ HOST                                     SIZE TTL TIME       STATUS\n"
        "    0 192.168.200.22                                         timeout\n"
        "    1 192.168.200.22                                         timeout\n"
        "    2 192.168.200.22                                         timeout\n"
        "    3 192.168.200.22                                         timeout\n"
        "    4 192.168.200.22                                         timeout\n"
        "    sent=5 received=0 packet-loss=100%\n"
    )


def run_on_router(
    action: str,
    router_ip: str,
    interface: str,
    target: str,
    settings: SshSettings | None = None,
    *,
    router_password: str = "",
) -> str:
    """Execute ``action`` on the customer router and return raw output.

    ``router_password`` is preferred over the value on ``settings`` so a
    per-customer password from the CRM record can be used without leaking
    into the global ``SshSettings`` instance.

    Raises ``RuntimeError`` on connection failure.  Network errors are
    surfaced verbatim so the UI can show them in red.
    """
    settings = settings or SshSettings()
    command = _resolve_command(action, router_ip, interface, target)

    if settings.mock or os.environ.get("MOCK_SSH") == "1":
        return _mock_diagnose(command) if action == "link_diagnose" else _mock_run(command)

    pw = router_password or settings.router_password

    try:
        from netmiko import ConnectHandler  # type: ignore
    except ImportError:
        try:
            import paramiko  # type: ignore
        except ImportError:
            raise RuntimeError(
                "Neither netmiko nor paramiko is installed.  "
                "Run `pip install -r requirements.txt`."
            )
        return _paramiko_run(command, router_ip, settings, pw, action)

    try:
        conn = ConnectHandler(
            device_type="mikrotik_routeros",
            host=router_ip,
            username=settings.router_user,
            password=pw,
            port=settings.router_port,
            session_log=os.path.expanduser("~/.ssh/ssh_session.log"),
        )
        if action == "link_diagnose":
            # Run each line as its own command so the output is grouped.
            chunks = []
            for line in command.strip().splitlines():
                chunks.append(f"[netmiko] $ {line}")
                chunks.append(conn.send_command(line))
            return "\n".join(chunks) + "\n"
        return conn.send_command(command)
    except Exception as exc:                               # noqa: BLE001
        raise RuntimeError(f"SSH to {router_ip} failed: {exc}") from exc


def _paramiko_run(
    command: str,
    router_ip: str,
    settings: SshSettings,
    password: str,
    action: str,
) -> str:
    """Paramiko fallback (no Netmiko).  No bastion support yet."""
    import paramiko  # type: ignore

    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    client.connect(
        hostname=router_ip,
        port=settings.router_port,
        username=settings.router_user,
        password=password,
        allow_agent=False,
        look_for_keys=False,
        timeout=10,
        banner_timeout=10,
        auth_timeout=10,
    )
    try:
        if action == "link_diagnose":
            chunks: list[str] = []
            for line in command.strip().splitlines():
                chunks.append(f"[paramiko] $ {line}")
                _stdin, stdout, _stderr = client.exec_command(line)
                chunks.append(stdout.read().decode("utf-8", errors="replace"))
            return "\n".join(chunks) + "\n"
        _stdin, stdout, _stderr = client.exec_command(command)
        return stdout.read().decode("utf-8", errors="replace")
    finally:
        client.close()
