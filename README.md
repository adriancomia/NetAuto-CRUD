# NetAuto-CRUD

A Python network automation tool that uses **Netmiko** to manage a virtual Cisco network in **EVE-NG** (running in Oracle VirtualBox). It connects to three devices over SSH and performs full **CRUD** operations (Create, Read, Update, Delete) from an interactive menu.

Networking 2 - Automated Network project.

## What it can do

| Operation | Actions | Netmiko method |
|---|---|---|
| **Create** | Loopback interface, VLAN, static route, OSPF network statement, local user | `send_config_set()` |
| **Read** | Interface status, routing table, VLAN list, timestamped config backup | `send_command()` |
| **Update** | Interface IP, description, shutdown / no shutdown, OSPF cost | `send_config_set()` |
| **Delete** | Loopback, VLAN, static route, local user | `send_config_set()` |

After every Create, Update and Delete the tool saves the configuration (`write memory`) and runs a `show` command to verify the change.

## Topology

| Device | Role | Image | IP address |
|---|---|---|---|
| R1 | Router | Cisco IOSv | 192.168.56.111 |
| R2 | Router | Cisco IOSv | 192.168.56.112 |
| SW1 | Switch | Cisco IOSvL2 | 192.168.56.113 (Vlan1) |
| EVE-NG VM | Lab server | EVE-NG | 192.168.56.101 |

All three devices connect through `Gi0/0` to **Cloud0** (management network `192.168.56.0/24`), which the host PC reaches over a VirtualBox Host-Only adapter. The diagram and the exported `.unl` lab are in `labFiles/`.

## How it works

```
devices.yaml  ->  main.py (menu)  ->  crud_operations.py  ->  SSH (Netmiko)  ->  R1, R2, SW1
```

| File | Purpose |
|---|---|
| `sourceCode/devices.yaml` | Device inventory and logins (nothing is hardcoded in the Python code) |
| `sourceCode/main.py` | Interactive menu, input checks, delete confirmation |
| `sourceCode/crud_operations.py` | Connection manager and all CRUD functions |
| `sourceCode/requirements.txt` | Python dependencies |
| `sourceCode/backups/` | Sample configuration backups |
| `labFiles/` | EVE-NG lab export and topology diagram |
| `docs/` | Technical report |

## Safety features

- Deleting asks you to type `YES` first
- Blocks changes to the management interface (it would cut its own SSH session)
- Will not delete the account it logs in with, or the default VLANs
- Connection errors (`NetmikoTimeoutException`, `NetmikoAuthenticationException`) are caught, and the tool continues with the next device
- VLAN actions are skipped on routers

## Requirements

- Windows with **Python 3.11**
- **Oracle VirtualBox** and the EVE-NG VM with the lab running (see below)
- The lab devices reachable at `192.168.56.111`, `.112` and `.113`

The EVE-NG VM and the Cisco IOSv / IOSvL2 images are **not included** in this repository because of their size and licensing.

## Quick start

1. Start the EVE-NG VM, open `http://192.168.56.101` (`admin` / `eve`), open the lab, start all nodes and wait about 5 minutes.
2. Check that the devices answer: `ping 192.168.56.111`, `.112`, `.113`.
3. Install and run the tool:

```
cd sourceCode
python -m venv netauto-env
netauto-env\Scripts\activate
pip install -r requirements.txt
python main.py
```

Device logins (lab only) are in `devices.yaml`: user `admin`, password `secret`.

## Menu

```
1. Read    2. Create    3. Update    4. Delete
5. Change target devices
0. Exit
```

Quick test: `1` then `1` shows the interface table of all three devices. Create a Loopback with `2` then `1` (for example Loopback 20, `20.20.20.1`, `255.255.255.255`), then remove it with `4` then `1`.

## Known issue: SSH key exchange error

The IOSv image only offers old SHA-1 SSH key exchange, which the newest Paramiko rejects (`no acceptable kex algorithm`). `requirements.txt` therefore pins `paramiko<4`.

## Tech stack

Python 3.11 - Netmiko 4.8.0 - Paramiko 3.5.1 - PyYAML - EVE-NG - Oracle VirtualBox - Cisco IOSv / IOSvL2
