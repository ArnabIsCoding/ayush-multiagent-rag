#!/usr/bin/env python3
"""Read-only device diagnostics and opt-in AYUSH LAN discovery (Python 3.11+)."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import csv
import ctypes
from datetime import datetime, timezone
from http.client import HTTPConnection, HTTPException, HTTPSConnection
import io
import ipaddress
import json
import math
import os
from pathlib import Path
import platform
import re
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
from urllib.parse import urlsplit, urlunsplit

SERVICE = "ayush-rag"
DISCOVERY_PORT = 54545
GIB = 1024**3
MAX_PEERS = 16


def run_command(*args):
    """An unavailable or stalled optional tool must not stop diagnostics."""
    try:
        return subprocess.run(
            args, capture_output=True, text=True, encoding="utf-8", errors="replace",
            check=True, timeout=2, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None


def memory_info():
    total = available = None
    method = "unavailable"
    try:
        if sys.platform == "win32":
            class MemoryStatus(ctypes.Structure):
                _fields_ = [("length", ctypes.c_uint32), ("load", ctypes.c_uint32)] + [
                    (name, ctypes.c_uint64) for name in
                    ("total", "available", "page_total", "page_available",
                     "virtual_total", "virtual_available", "extended_available")
                ]

            status = MemoryStatus()
            status.length = ctypes.sizeof(status)
            read_memory = ctypes.WinDLL("kernel32", use_last_error=True).GlobalMemoryStatusEx
            read_memory.argtypes = [ctypes.POINTER(MemoryStatus)]
            read_memory.restype = ctypes.c_int
            if read_memory(ctypes.byref(status)):
                total, available = status.total, status.available
                method = "GlobalMemoryStatusEx"
        elif sys.platform.startswith("linux"):
            entries = dict(re.findall(r"^(MemTotal|MemAvailable):\s+(\d+) kB", Path(
                "/proc/meminfo").read_text(), re.MULTILINE))
            total = int(entries["MemTotal"]) * 1024 if "MemTotal" in entries else None
            available = int(entries["MemAvailable"]) * 1024 if "MemAvailable" in entries else None
            method = "/proc/meminfo"
        elif sys.platform == "darwin":
            size = run_command("sysctl", "-n", "hw.memsize")
            total = int(size) if size else None
            stats = run_command("vm_stat") or ""
            page_size = re.search(r"page size of (\d+) bytes", stats)
            pages = dict(re.findall(r"^(Pages (?:free|inactive|speculative)):\s+(\d+)\.",
                                    stats, re.MULTILINE))
            if page_size and len(pages) == 3:
                available = sum(map(int, pages.values())) * int(page_size[1])
            method = "sysctl; available RAM estimated from free/inactive/speculative pages"
    except (OSError, ValueError):
        method += " (measurement failed)"
    return {"total_gib": total / GIB if total is not None else None,
            "available_gib": available / GIB if available is not None else None,
            "method": method}


def gpu_info():
    output = run_command("nvidia-smi", "--query-gpu=name,memory.total,memory.free",
                         "--format=csv,noheader,nounits")
    gpus = []
    for row in csv.reader(io.StringIO(output or "")):
        try:
            name, total, free = row
            gpus.append({"name": name.strip(), "total_gib": float(total) / 1024,
                         "free_gib": float(free) / 1024})
        except ValueError:
            continue
    return gpus


def collect_diagnostics(data_dir):
    data_dir = Path(data_dir).resolve(strict=True)
    if not data_dir.is_dir():
        raise ValueError("--data-dir must be an existing directory")
    usage = shutil.disk_usage(data_dir)
    return {"hostname": socket.gethostname(), "platform": platform.platform(),
            "checked_at": datetime.now(timezone.utc).isoformat(),
            "logical_cpus": os.cpu_count(), "memory": memory_info(),
            "disk": {"path": str(data_dir), "total_gib": usage.total / GIB,
                     "free_gib": usage.free / GIB}, "nvidia_gpus": gpu_info(),
            "installed_commands": {name: shutil.which(name) is not None
                                   for name in ("docker", "podman", "ollama")}}


def assess(device, min_cpus=4, min_ram_gib=12, min_available_ram_gib=8, min_disk_gib=30):
    checks = []
    for name, actual, minimum in (
        ("logical_cpus", device["logical_cpus"], min_cpus),
        ("total_ram_gib", device["memory"]["total_gib"], min_ram_gib),
        ("available_ram_gib", device["memory"]["available_gib"], min_available_ram_gib),
        ("free_disk_gib", device["disk"]["free_gib"], min_disk_gib),
    ):
        status = "unknown" if actual is None else "pass" if actual >= minimum else "fail"
        checks.append({"name": name, "actual": actual, "minimum": minimum, "status": status})
    states = {check["status"] for check in checks}
    status = "insufficient" if "fail" in states else "unknown" if "unknown" in states else "candidate"
    return {"status": status, "checks": checks}


def host_url(value):
    try:
        parts = urlsplit(value)
        if (parts.scheme not in ("http", "https") or not parts.hostname or
                any(character.isspace() or ord(character) < 32 for character in value) or
                parts.username is not None or parts.password is not None or
                parts.query or parts.fragment or parts.port == 0):
            raise ValueError
        return urlunsplit((parts.scheme, parts.netloc, parts.path.rstrip("/"), "", ""))
    except ValueError:
        raise ValueError("host URL must be http(s)://host[:port][/prefix], without credentials/query/fragment") from None


def stop_socket(transport):
    try:
        transport.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass


def probe_host(url, timeout=1):
    result = {"url": url, "ready": False, "detail": "AYUSH readiness marker missing"}
    try:
        url = host_url(url)
        parts = urlsplit(url)
        connection_type = HTTPSConnection if parts.scheme == "https" else HTTPConnection
        deadline = time.monotonic() + timeout
        # Direct connections bypass proxies and never follow redirects.
        with closing(connection_type(parts.hostname, parts.port, timeout=timeout)) as connection:
            connection.connect()
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                result["detail"] = "health probe deadline exceeded"
                return result
            # A socket inactivity timeout alone allows an endless trickle of response bytes.
            timer = threading.Timer(remaining, stop_socket, args=(connection.sock,))
            timer.daemon = True
            timer.start()
            try:
                connection.request("GET", parts.path + "/healthz", headers={"Accept": "application/json"})
                with connection.getresponse() as response:
                    body = response.read(8193)
                    if response.status != 200 or len(body) > 8192:
                        result["detail"] = "health response has invalid status or exceeds 8 KiB"
                        return result
                    data = json.loads(body)
                if time.monotonic() >= deadline:
                    result["detail"] = "health probe deadline exceeded"
                    return result
            finally:
                timer.cancel()
        result["ready"] = isinstance(data, dict) and data.get("service") == SERVICE and data.get("status") == "ready"
        if result["ready"]:
            result["detail"] = "AYUSH /healthz readiness check passed"
    except (OSError, ValueError, HTTPException, RecursionError) as exc:
        result["detail"] = str(exc)
    return result


def decode_message(payload):
    try:
        message = json.loads(payload)
    except (ValueError, UnicodeError, RecursionError):
        return None
    if (isinstance(message, dict) and message.get("service") == SERVICE and
            type(message.get("version")) is int and message["version"] == 1):
        return message
    return None


def discovery_reply(payload, candidate):
    request = decode_message(payload)
    if (request is None or request.get("kind") != "discover" or
            not isinstance(request.get("nonce"), str) or
            not re.fullmatch(r"[0-9a-f]{32}", request["nonce"])):
        return None
    return json.dumps({"service": SERVICE, "version": 1, "kind": "announcement",
                       "nonce": request["nonce"], **candidate}).encode()


def parse_announcement(payload, nonce, address):
    message = decode_message(payload)
    if (message is None or message.get("kind") != "announcement" or message.get("nonce") != nonce or
            message.get("candidate_status") not in ("candidate", "insufficient", "unknown") or
            type(message.get("api_port")) is not int or not 1 <= message["api_port"] <= 65535 or
            not isinstance(message.get("hostname"), str) or not 1 <= len(message["hostname"]) <= 255):
        return None
    return {"address": address, "hostname": message["hostname"],
            "candidate_status": message["candidate_status"], "checked_at": message.get("checked_at"),
            "url": f"http://{address}:{message['api_port']}"}


def discover_candidates(addresses, port, timeout):
    peers, warnings = {}, []
    nonce = secrets.token_hex(16)
    request = json.dumps({"service": SERVICE, "version": 1, "kind": "discover", "nonce": nonce}).encode()
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            sock.settimeout(timeout)
            for address in addresses:
                try:
                    sock.sendto(request, (address, port))
                except OSError as exc:
                    warnings.append(f"Discovery send to {address} failed: {exc}")
            deadline = time.monotonic() + timeout
            # ponytail: IPv4 discovery is capped at 16 peers; use explicit URLs for routed/IPv6 hosts.
            while len(peers) < MAX_PEERS and time.monotonic() < deadline:
                sock.settimeout(max(0.001, deadline - time.monotonic()))
                try:
                    payload, (address, _) = sock.recvfrom(4096)
                except TimeoutError:
                    break
                except ConnectionResetError:
                    # Windows reports ICMP port-unreachable for an earlier UDP target.
                    continue
                peer = parse_announcement(payload, nonce, address)
                if peer:
                    peers[peer["url"]] = peer
    except OSError as exc:
        warnings.append(f"LAN discovery unavailable: {exc}")
    return list(peers.values()), warnings


def find_hosts(addresses, port, timeout, urls=()):
    peers, warnings = discover_candidates(addresses, port, timeout) if addresses else ([], [])
    targets = list(dict.fromkeys([peer["url"] for peer in peers] + list(urls)))
    with ThreadPoolExecutor(max_workers=4) as pool:
        probes = list(pool.map(lambda url: probe_host(url, timeout), targets))
    running = [probe for probe in probes if probe["ready"]]
    for probe in probes:
        if not probe["ready"] and probe["url"] in urls:
            warnings.append(f"Host not verified: {probe['url']} ({probe['detail']})")
    return {"attempted": bool(addresses or urls), "candidates": peers,
            "running_hosts": running, "warnings": warnings}


def serve_advertisements(sock, candidate, stop):
    sock.settimeout(0.2)
    while not stop.is_set():
        try:
            payload, sender = sock.recvfrom(4096)
        except TimeoutError:
            continue
        except ConnectionResetError:
            continue
        reply = discovery_reply(payload, candidate)
        if reply:
            try:
                sock.sendto(reply, sender)
            except OSError:
                continue


def print_report(report):
    device, assessment, network = report["device"], report["assessment"], report["network"]
    print(f"Device: {device['hostname']} ({device['platform']})")
    print(f"Host resource estimate: {assessment['status'].upper()}")
    for check in assessment["checks"]:
        actual = "unknown" if check["actual"] is None else f"{check['actual']:.1f}"
        print(f"  {check['status'].upper():7} {check['name']}: {actual}; minimum {check['minimum']}")
    print(f"Data volume: {device['disk']['path']} (no files written)")
    print(f"RAM measurement: {device['memory']['method']}")
    for gpu in device["nvidia_gpus"]:
        print(f"NVIDIA GPU: {gpu['name']}; {gpu['free_gib']:.1f}/{gpu['total_gib']:.1f} GiB VRAM free")
    if not device["nvidia_gpus"]:
        print("NVIDIA VRAM unavailable; AMD/Apple GPUs are not queried. GPU is optional.")
    print("Commands on PATH (services/models not checked): " + ", ".join(
        f"{name}={'yes' if installed else 'no'}" for name, installed in device["installed_commands"].items()))
    print("Resource thresholds are starter estimates, not a model-fit or latency guarantee.")
    for host in network["running_hosts"]:
        print(f"Running AYUSH host: {host['url']} (readiness check passed)")
    for peer in network["candidates"]:
        print(f"Volunteered device: {json.dumps(peer['hostname'])} at {peer['address']}; "
              f"resource estimate={peer['candidate_status']} (advertisement is not app readiness)")
    if network["attempted"] and not network["running_hosts"]:
        print("No running AYUSH host verified. Discovery can miss offline, filtered, or routed hosts.")
    if not network["attempted"]:
        print("Network discovery/probing skipped.")
    for warning in network["warnings"]:
        print(f"Warning: {warning}")


def positive_number(value):
    number = float(value)
    if not math.isfinite(number) or number <= 0:
        raise ValueError("must be a finite positive number")
    return number


def port_number(value):
    number = int(value)
    if not 1 <= number <= 65535:
        raise ValueError("port must be between 1 and 65535")
    return number


def positive_integer(value):
    number = int(value)
    if number < 1:
        raise ValueError("must be a positive integer")
    return number


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path.cwd(), help="existing directory on the intended data volume")
    parser.add_argument("--json", action="store_true", help="print a JSON report")
    parser.add_argument("--min-cpus", type=positive_integer, default=4, help="minimum logical CPU count (default: 4)")
    parser.add_argument("--min-ram-gib", type=positive_number, default=12)
    parser.add_argument("--min-available-ram-gib", type=positive_number, default=8)
    parser.add_argument("--min-disk-gib", type=positive_number, default=30)
    parser.add_argument("--timeout", type=positive_number, default=1, help="discovery/HTTP timeout in seconds, up to 5 (default: 1)")
    parser.add_argument("--discovery-port", type=port_number, default=DISCOVERY_PORT)
    parser.add_argument("--target", type=lambda value: str(ipaddress.IPv4Address(value)), action="append",
                        help="IPv4 broadcast or unicast discovery target; repeatable")
    parser.add_argument("--host-url", type=host_url, action="append", default=[], help="explicit AYUSH base URL; repeatable")
    parser.add_argument("--no-discovery", action="store_true", help="skip UDP discovery; explicit URLs are still checked")
    parser.add_argument("--advertise", action="store_true", help="volunteer this device until Ctrl+C; does not start AYUSH")
    parser.add_argument("--api-port", type=port_number, default=8000, help="HTTP port to check on advertised devices (default: 8000)")
    args = parser.parse_args(argv)
    if args.timeout > 5:
        parser.error("--timeout must be at most 5 seconds")
    try:
        device = collect_diagnostics(args.data_dir)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    assessment = assess(device, args.min_cpus, args.min_ram_gib, args.min_available_ram_gib, args.min_disk_gib)
    addresses = [] if args.no_discovery or args.advertise else args.target or ["255.255.255.255", "127.0.0.1"]
    network = find_hosts(addresses, args.discovery_port, args.timeout, args.host_url)
    report = {"device": device, "assessment": assessment, "network": network}
    print(json.dumps(report, indent=2)) if args.json else print_report(report)
    if args.advertise:
        candidate = {"hostname": device["hostname"], "candidate_status": assessment["status"],
                     "checked_at": device["checked_at"], "api_port": args.api_port}
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                sock.bind(("0.0.0.0", args.discovery_port))
                print(f"Advertising setup candidate on UDP {args.discovery_port}; Ctrl+C to stop. "
                      "This does not start the AYUSH application.", file=sys.stderr, flush=True)
                serve_advertisements(sock, candidate, threading.Event())
        except OSError as exc:
            print(f"Cannot advertise: {exc}", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(0)
