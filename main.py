"""
main.py
-------
Interactive CLI menu for the network automation tool.
Reads devices.yaml, lets you pick one or more devices, then runs a CRUD
action on each selected device in turn.

Usage:  python main.py
"""
import ipaddress
import os
from getpass import getpass

import yaml

import crud_operations as ops

HERE = os.path.dirname(os.path.abspath(__file__))

# --------------------------------------------------------------------------
# Menu definition:  label, function, [(param, prompt, kind)], switch_only, dangerous
# kinds: int | ip | text | secret | state | priv
# --------------------------------------------------------------------------
MENU = {
    "1": ("READ", [
        ("Show interface status",   ops.show_interfaces, [], False, False),
        ("Show routing table",      ops.show_routes,     [], False, False),
        ("Show VLAN database",      ops.show_vlans,      [], True,  False),
        ("Backup running-config",   ops.backup_config,   [], False, False),
    ]),
    "2": ("CREATE", [
        ("Loopback interface", ops.create_loopback,
         [("number", "Loopback number", "int"), ("ip", "IP address", "ip"),
          ("mask", "Subnet mask", "ip")], False, False),
        ("VLAN", ops.create_vlan,
         [("vlan_id", "VLAN ID (2-1001)", "int"), ("name", "VLAN name", "text")], True, False),
        ("Static route", ops.create_static_route,
         [("network", "Destination network", "ip"), ("mask", "Subnet mask", "ip"),
          ("next_hop", "Next hop IP", "ip")], False, False),
        ("OSPF network statement", ops.create_ospf_network,
         [("process", "OSPF process ID", "int"), ("network", "Network", "ip"),
          ("wildcard", "Wildcard mask (e.g. 0.0.0.255)", "ip"),
          ("area", "Area", "int")], False, False),
        ("Local user account", ops.create_user,
         [("username", "New username", "text"), ("password", "Password", "secret"),
          ("privilege", "Privilege level (1-15)", "priv")], False, False),
    ]),
    "3": ("UPDATE", [
        ("Interface IP address", ops.update_interface_ip,
         [("interface", "Interface (e.g. Loopback10, Gi0/1)", "text"),
          ("ip", "New IP address", "ip"), ("mask", "Subnet mask", "ip")], False, False),
        ("Interface description", ops.update_interface_description,
         [("interface", "Interface", "text"), ("description", "Description", "text")], False, False),
        ("Interface shutdown / no shutdown", ops.set_interface_state,
         [("interface", "Interface", "text"), ("state", "State", "state")], False, False),
        ("OSPF interface cost", ops.update_ospf_cost,
         [("interface", "Interface", "text"), ("cost", "New cost", "int")], False, False),
    ]),
    "4": ("DELETE", [
        ("Loopback interface", ops.delete_loopback,
         [("number", "Loopback number", "int")], False, True),
        ("VLAN", ops.delete_vlan,
         [("vlan_id", "VLAN ID", "int")], True, True),
        ("Static route", ops.delete_static_route,
         [("network", "Destination network", "ip"), ("mask", "Subnet mask", "ip"),
          ("next_hop", "Next hop IP", "ip")], False, True),
        ("Local user account", ops.delete_user,
         [("username", "Username to remove", "text")], False, True),
    ]),
}


# --------------------------------------------------------------------------
# Input helpers
# --------------------------------------------------------------------------
def ask(prompt, kind):
    """Prompt until the answer is valid for its kind."""
    while True:
        if kind == "secret":
            value = getpass(f"  {prompt}: ")
        elif kind == "state":
            choice = input(f"  {prompt} (1 = shutdown, 2 = no shutdown): ").strip()
            if choice in ("1", "2"):
                return "shutdown" if choice == "1" else "no shutdown"
            print("  Enter 1 or 2.")
            continue
        else:
            value = input(f"  {prompt}: ").strip()
        if not value:
            print("  This cannot be empty.")
            continue
        try:
            if kind == "int":
                return int(value)
            if kind == "priv":
                number = int(value)
                if 1 <= number <= 15:
                    return number
                print("  Privilege must be 1-15.")
                continue
            if kind == "ip":
                ipaddress.IPv4Address(value)
        except ValueError:
            print(f"  '{value}' is not valid here.")
            continue
        return value


def load_devices():
    with open(os.path.join(HERE, "devices.yaml"), encoding="utf-8") as fh:
        return yaml.safe_load(fh)["devices"]


def choose_devices(devices):
    print("\nAvailable devices:")
    for i, dev in enumerate(devices, 1):
        print(f"  {i}. {dev['name']:<5} {dev['host']:<16} ({dev.get('role', '?')})")
    raw = input("Select devices (e.g. 1,2 or 'all'): ").strip().lower()
    if raw in ("all", ""):
        return list(devices)
    try:
        picks = [devices[int(x) - 1] for x in raw.split(",")]
    except (ValueError, IndexError):
        print("Invalid selection, keeping all devices.")
        return list(devices)
    return picks


# --------------------------------------------------------------------------
# Run one action on every selected device
# --------------------------------------------------------------------------
def run_action(selected, label, func, specs, switch_only, dangerous):
    params = {name: ask(prompt, kind) for name, prompt, kind in specs}

    if dangerous:
        names = ", ".join(d["name"] for d in selected)
        print(f"\n  About to DELETE ({label}) {params} on: {names}")
        if not ops.confirm("  This removes configuration."):
            print("  Cancelled.")
            return

    for dev in selected:
        print(f"\n{'=' * 60}\n  {dev['name']} ({dev['host']})\n{'=' * 60}")
        if switch_only and dev.get("role") != "switch":
            print("  Skipped: this action only applies to switches.")
            continue
        conn = ops.connect(dev)
        if conn is None:
            continue                            # error already printed, go to next device
        try:
            func(conn, **params)
        except Exception as exc:                # never crash the whole menu
            print(f"[!] {dev['name']}: operation failed: {exc}")
        finally:
            conn.disconnect()


def submenu(title, actions, selected):
    print(f"\n--- {title} ---")
    for i, action in enumerate(actions, 1):
        print(f"  {i}. {action[0]}")
    print("  0. Back")
    choice = input("Choose: ").strip()
    if choice == "0" or not choice.isdigit() or not 1 <= int(choice) <= len(actions):
        return
    label, func, specs, switch_only, dangerous = actions[int(choice) - 1]
    run_action(selected, label, func, specs, switch_only, dangerous)
    input("\nDone. Press Enter to return to the menu...")   # keep the output on screen


def check_paramiko():
    """Paramiko 4+ cannot talk to the old IOSv SSH settings. Warn early."""
    try:
        import paramiko
    except ImportError:
        return True
    if int(paramiko.__version__.split(".")[0]) >= 4:
        print(f"[!] Paramiko {paramiko.__version__} is too new for the IOSv SSH settings.")
        print('    Fix:  pip install "paramiko<4"   then start the program again.')
        return False
    return True


def main():
    if not check_paramiko():
        return
    devices = load_devices()
    selected = list(devices)
    while True:
        names = ", ".join(d["name"] for d in selected)
        print(f"\n===== Network Automation (CRUD) =====\nTarget devices: {names}")
        print("  1. Read    2. Create    3. Update    4. Delete")
        print("  5. Change target devices")
        print("  0. Exit")
        choice = input("Choose: ").strip()
        if choice == "0":
            print("Bye.")
            break
        if choice == "5":
            selected = choose_devices(devices)
        elif choice in MENU:
            title, actions = MENU[choice]
            submenu(title, actions, selected)
        else:
            print("Invalid choice.")


if __name__ == "__main__":
    main()
