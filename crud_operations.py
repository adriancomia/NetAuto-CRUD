"""
crud_operations.py
------------------
Connection manager + all CRUD functions for the network automation tool.

Every function takes an open Netmiko connection (`conn`) as its first argument.
  CREATE / UPDATE / DELETE -> send_config_set(), then save_config(), then a
                              verification "show" command.
  READ                     -> send_command() only (nothing is changed).
"""
import os
import re
from datetime import datetime

from netmiko import (
    ConnectHandler,
    NetmikoAuthenticationException,
    NetmikoTimeoutException,
)

BACKUP_DIR = "backups"
ERROR_MARKERS = ("% Invalid", "% Incomplete", "% Ambiguous", "% Bad", "% Unknown", "% Cannot")


# --------------------------------------------------------------------------
# Connection manager
# --------------------------------------------------------------------------
def connect(device):
    """Open an SSH session to one device from the YAML entry.
    Returns the connection, or None if it failed (the script keeps running)."""
    params = {k: device[k] for k in
              ("device_type", "host", "username", "password", "secret", "port")
              if k in device}
    name = device.get("name", device.get("host"))
    try:
        conn = ConnectHandler(**params, conn_timeout=20)
        if params.get("secret"):
            conn.enable()                      # go to privileged EXEC
        conn.device_name = name
        return conn
    except NetmikoTimeoutException:
        print(f"[!] {name}: connection timed out ({device.get('host')}). "
              "Is the device up and reachable?")
    except NetmikoAuthenticationException:
        print(f"[!] {name}: authentication failed. Check username/password in devices.yaml.")
    except Exception as exc:                   # e.g. SSH key-exchange problems
        print(f"[!] {name}: unexpected connection error: {exc}")
    return None


def confirm(message):
    """Ask the user to type YES before a risky action."""
    return input(f"{message} Type YES to continue: ").strip() == "YES"


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------
def _norm_intf(name):
    """'GigabitEthernet0/0', 'Gi0/0', 'gi 0/0' -> 'gi0/0' for comparisons."""
    name = name.replace(" ", "").lower()
    letters = re.match(r"[a-z]+", name)
    return (letters.group(0)[:2] if letters else "") + re.sub(r"^[a-z]+", "", name)


def _mgmt_interface(conn):
    """Find which interface carries the IP we are SSH'd into."""
    for line in conn.send_command("show ip interface brief").splitlines():
        parts = line.split()
        if len(parts) > 1 and parts[1] == conn.host:
            return parts[0]
    return None


def _protect_mgmt(conn, interface):
    """Refuse changes to the management interface (would cut our own session)."""
    mgmt = _mgmt_interface(conn)
    if mgmt and _norm_intf(mgmt) == _norm_intf(interface):
        print(f"[!] {interface} is the management interface of {conn.device_name}. "
              "Changing it would drop the SSH session, so it is blocked.")
        return False
    return True


def _verify(conn, command):
    print(f"--- Verification: {command} ---")
    out = conn.send_command(command).strip()
    print(out if out else "(no matching output)")


def _push(conn, commands, verify_cmd):
    """send_config_set -> save_config -> verification show command."""
    print(f"[{conn.device_name}] Sending: {commands}")
    output = conn.send_config_set(commands)
    if any(marker in output for marker in ERROR_MARKERS):
        print("[!] The device rejected a command, config NOT saved:")
        print(output)
        return
    conn.save_config()                         # write memory
    print(f"[{conn.device_name}] Configuration saved.")
    _verify(conn, verify_cmd)


# --------------------------------------------------------------------------
# CREATE
# --------------------------------------------------------------------------
def create_loopback(conn, number, ip, mask):
    _push(conn,
          [f"interface Loopback{number}", f"ip address {ip} {mask}", "no shutdown"],
          f"show running-config interface Loopback{number}")


def create_vlan(conn, vlan_id, name):
    _push(conn, [f"vlan {vlan_id}", f"name {name}"], "show vlan brief")


def create_static_route(conn, network, mask, next_hop):
    _push(conn, [f"ip route {network} {mask} {next_hop}"],
          "show running-config | include ip route")


def create_ospf_network(conn, process, network, wildcard, area):
    _push(conn, [f"router ospf {process}", f"network {network} {wildcard} area {area}"],
          "show running-config | section router ospf")


def create_user(conn, username, password, privilege):
    _push(conn, [f"username {username} privilege {privilege} secret {password}"],
          "show running-config | include username")


# --------------------------------------------------------------------------
# READ  (send_command only, nothing is modified)
# --------------------------------------------------------------------------
def show_interfaces(conn):
    print(conn.send_command("show ip interface brief"))


def show_routes(conn):
    print(conn.send_command("show ip route"))


def show_vlans(conn):
    print(conn.send_command("show vlan brief"))


def backup_config(conn):
    """Save the running-config to backups/<name>_<timestamp>.txt"""
    os.makedirs(BACKUP_DIR, exist_ok=True)
    config = conn.send_command("show running-config")
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = os.path.join(BACKUP_DIR, f"{conn.device_name}_{stamp}.txt")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(config)
    print(f"[{conn.device_name}] Backup saved to {path} ({len(config)} characters)")


# --------------------------------------------------------------------------
# UPDATE
# --------------------------------------------------------------------------
def update_interface_ip(conn, interface, ip, mask):
    if not _protect_mgmt(conn, interface):
        return
    _push(conn, [f"interface {interface}", f"ip address {ip} {mask}"],
          f"show running-config interface {interface}")


def update_interface_description(conn, interface, description):
    _push(conn, [f"interface {interface}", f"description {description}"],
          f"show running-config interface {interface}")


def set_interface_state(conn, interface, state):
    """state is 'shutdown' or 'no shutdown'."""
    if state == "shutdown" and not _protect_mgmt(conn, interface):
        return
    _push(conn, [f"interface {interface}", state], "show ip interface brief")


def update_ospf_cost(conn, interface, cost):
    _push(conn, [f"interface {interface}", f"ip ospf cost {cost}"],
          f"show running-config interface {interface}")


# --------------------------------------------------------------------------
# DELETE  (the confirmation prompt is asked by main.py before these run)
# --------------------------------------------------------------------------
def delete_loopback(conn, number):
    _push(conn, [f"no interface Loopback{number}"],
          "show ip interface brief | include Loopback")


def delete_vlan(conn, vlan_id):
    if int(vlan_id) in (1, 1002, 1003, 1004, 1005):
        print("[!] VLAN 1 and 1002-1005 are default VLANs and cannot be deleted.")
        return
    _push(conn, [f"no vlan {vlan_id}"], "show vlan brief")


def delete_static_route(conn, network, mask, next_hop):
    _push(conn, [f"no ip route {network} {mask} {next_hop}"],
          "show running-config | include ip route")


def delete_user(conn, username):
    if username == conn.username:
        print(f"[!] '{username}' is the account this script logs in with. Not deleting it.")
        return
    _push(conn, [f"no username {username}"],
          "show running-config | include username")
