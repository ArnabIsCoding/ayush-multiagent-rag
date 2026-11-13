"""Focused diagnostics/discovery checks; all network traffic stays on loopback."""

from contextlib import contextmanager, redirect_stderr, redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
from pathlib import Path
import socket
import subprocess
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import setup_device as setup


def device(cpus=4, total=12, available=8, disk=30):
    return {"logical_cpus": cpus, "memory": {"total_gib": total,
            "available_gib": available}, "disk": {"free_gib": disk}}


def packet(**changes):
    message = {"service": setup.SERVICE, "version": 1, "kind": "announcement",
               "nonce": "a" * 32, "hostname": "test-device", "api_port": 8000,
               "candidate_status": "candidate", "checked_at": "test-time"}
    message.update(changes)
    return json.dumps(message).encode()


@contextmanager
def health_server(body, status=200, redirect=False, bad_status=False, drip_interval=0):
    requests = []
    stop = threading.Event()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            requests.append(self.path)
            if bad_status:
                self.wfile.write(b"not an HTTP response\r\n\r\n")
                self.close_connection = True
                return
            self.send_response(302 if redirect else status)
            if redirect:
                self.send_header("Location", "/redirected")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            try:
                if drip_interval:
                    for byte in body:
                        if stop.is_set():
                            break
                        self.wfile.write(bytes([byte]))
                        self.wfile.flush()
                        if stop.wait(drip_interval):
                            break
                else:
                    self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01})
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}", requests
    finally:
        stop.set()
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
        if thread.is_alive():
            raise AssertionError("HTTP fixture did not stop")


class DiagnosticsTests(unittest.TestCase):
    def test_assessment_boundary_unknown_and_failure_precedence(self):
        for report, expected in ((device(), "candidate"),
                                 (device(available=7.99), "insufficient"),
                                 (device(cpus=None), "unknown"),
                                 (device(cpus=None, disk=1), "insufficient")):
            with self.subTest(expected=expected, report=report):
                self.assertEqual(setup.assess(report)["status"], expected)
        self.assertEqual(setup.assess(device(), min_disk_gib=31)["status"], "insufficient")

    def test_optional_command_missing_or_stalled(self):
        for error in (FileNotFoundError(), subprocess.TimeoutExpired("tool", 2),
                      subprocess.CalledProcessError(1, "tool")):
            with self.subTest(error=type(error).__name__):
                with patch.object(setup.subprocess, "run", side_effect=error):
                    self.assertIsNone(setup.run_command("tool"))

    def test_gpu_unavailable_and_malformed_rows(self):
        with patch.object(setup, "run_command", return_value=None):
            self.assertEqual(setup.gpu_info(), [])
        with patch.object(setup, "run_command", return_value="bad row\nGPU, 6144, 2048\nGPU, N/A, N/A"):
            self.assertEqual(setup.gpu_info(), [{"name": "GPU", "total_gib": 6, "free_gib": 2}])

    def test_missing_memory_is_unknown(self):
        with patch.object(setup.sys, "platform", "linux"), patch.object(
                Path, "read_text", side_effect=OSError("unavailable")):
            measured = setup.memory_info()
        self.assertIsNone(measured["total_gib"])
        self.assertIsNone(measured["available_gib"])

    def test_linux_and_macos_memory_parsers_preserve_unknown_availability(self):
        mac_stats = ("Mach Virtual Memory Statistics: (page size of 4096 bytes)\n"
                     "Pages free: 262144.\nPages inactive: 262144.\nPages speculative: 0.\n")
        cases = (("linux", "MemTotal: 16777216 kB\nMemAvailable: 8388608 kB\n", 8),
                 ("linux", "MemTotal: 16777216 kB\n", None),
                 ("darwin", mac_stats, 2), ("darwin", "unavailable", None))
        for system, source, available in cases:
            with self.subTest(system=system, available=available), patch.object(
                    setup.sys, "platform", system), patch.object(Path, "read_text", return_value=source), patch.object(
                    setup, "run_command", side_effect=[str(16 * setup.GIB), source]):
                measured = setup.memory_info()
            self.assertEqual(measured["total_gib"], 16)
            self.assertEqual(measured["available_gib"], available)

    def test_data_directory_must_exist_and_be_a_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(OSError):
                setup.collect_diagnostics(Path(directory) / "missing")
            file = Path(directory) / "file"
            file.write_text("fixture")
            with self.assertRaises(ValueError):
                setup.collect_diagnostics(file)


class DiscoveryTests(unittest.TestCase):
    def test_rejects_malformed_wrong_service_nonce_and_invalid_fields(self):
        invalid = [b"not json", b"\xff", b"[]", b"[" * 1100 + b"]" * 1100,
                   packet(service="other"),
                   packet(version=True), packet(kind="discover"), packet(nonce="b" * 32),
                   packet(api_port=True), packet(api_port=0), packet(hostname=""),
                   packet(candidate_status="ready")]
        for payload in invalid:
            with self.subTest(payload=payload):
                self.assertIsNone(setup.parse_announcement(payload, "a" * 32, "127.0.0.1"))
        result = setup.parse_announcement(packet(), "a" * 32, "127.0.0.1")
        self.assertEqual(result["url"], "http://127.0.0.1:8000")

    def test_reply_requires_a_valid_discovery_request(self):
        candidate = {"hostname": "test-device", "candidate_status": "candidate", "api_port": 8000}
        self.assertIsNone(setup.discovery_reply(packet(kind="discover", nonce="invalid"), candidate))
        self.assertIsNone(setup.discovery_reply(packet(), candidate))
        reply = setup.discovery_reply(packet(kind="discover"), candidate)
        self.assertIsNotNone(setup.parse_announcement(reply, "a" * 32, "127.0.0.1"))

    def test_unreachable_recipient_does_not_hide_a_later_announcement(self):
        with patch.object(setup.socket, "socket") as factory, patch.object(
                setup.secrets, "token_hex", return_value="a" * 32):
            sock = factory.return_value.__enter__.return_value
            sock.recvfrom.side_effect = [ConnectionResetError(10054, "recipient unavailable"),
                                        (packet(), ("192.0.2.1", 54545)), TimeoutError()]
            peers, warnings = setup.discover_candidates(["127.0.0.1"], 54545, 0.2)
        self.assertEqual(warnings, [])
        self.assertEqual([peer["url"] for peer in peers], ["http://192.0.2.1:8000"])
        self.assertEqual(sock.recvfrom.call_count, 3)

    def test_real_udp_handshake_deduplicates_and_stops_cleanly(self):
        candidate = {"hostname": "loopback", "candidate_status": "candidate", "api_port": 8000}
        stop = threading.Event()
        failures = []
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as listener:
            listener.bind(("127.0.0.1", 0))

            def serve():
                try:
                    setup.serve_advertisements(listener, candidate, stop)
                except Exception as exc:
                    failures.append(exc)

            thread = threading.Thread(target=serve)
            thread.start()
            try:
                peers, warnings = setup.discover_candidates(
                    ["127.0.0.1", "127.0.0.1"], listener.getsockname()[1], 0.2)
                self.assertEqual(warnings, [])
                self.assertEqual(len(peers), 1)
                self.assertEqual(peers[0]["hostname"], "loopback")
            finally:
                stop.set()
                thread.join(timeout=2)
            self.assertFalse(thread.is_alive(), "UDP fixture did not stop")
            self.assertEqual(failures, [])

    def test_discovery_separates_candidates_from_verified_apps(self):
        candidate = {"url": "http://127.0.0.1:8000", "candidate_status": "candidate"}
        with patch.object(setup, "discover_candidates", return_value=([candidate], [])), patch.object(
                setup, "probe_host", return_value={"url": candidate["url"], "ready": False,
                                                  "detail": "not an app"}) as probe:
            result = setup.find_hosts(["127.0.0.1"], 54545, 0.1, [candidate["url"]])
        self.assertEqual(result["candidates"], [candidate])
        self.assertEqual(result["running_hosts"], [])
        self.assertEqual(probe.call_count, 1)
        self.assertEqual(len(result["warnings"]), 1)


class HealthAndCliTests(unittest.TestCase):
    def test_health_marker_and_prefix(self):
        body = json.dumps({"service": setup.SERVICE, "status": "ready"}).encode()
        with health_server(body) as (url, requests):
            self.assertTrue(setup.probe_host(url + "/api/")["ready"])
            self.assertEqual(requests, ["/api/healthz"])

    def test_unrelated_unready_malformed_and_oversized_health_responses(self):
        for body in (b'{"status":"ready"}', b'{"service":"other","status":"ready"}',
                     b'{"service":"ayush-rag","status":"starting"}', b"not json",
                     b"[]", b"[" * 1100 + b"]" * 1100, b" " * 8193):
            with self.subTest(body=body[:80]):
                with health_server(body) as (url, _):
                    self.assertFalse(setup.probe_host(url)["ready"])

    def test_redirect_is_not_followed(self):
        with health_server(b"", redirect=True) as (url, requests):
            self.assertFalse(setup.probe_host(url)["ready"])
            self.assertEqual(requests, ["/healthz"])

    def test_malformed_http_status_is_a_failed_probe(self):
        with health_server(b"", bad_status=True) as (url, _):
            self.assertFalse(setup.probe_host(url)["ready"])

    def test_drip_fed_response_cannot_extend_the_probe_deadline(self):
        body = json.dumps({"service": setup.SERVICE, "status": "ready"}).encode()
        with health_server(body, drip_interval=0.03) as (url, _):
            started = time.monotonic()
            result = setup.probe_host(url, timeout=0.15)
            elapsed = time.monotonic() - started
            self.assertFalse(result["ready"])
            self.assertLess(elapsed, 1.0, "dripping bytes reset the total probe deadline")

    def test_json_no_discovery_mode_does_not_open_network_sockets(self):
        output = io.StringIO()
        with patch.object(setup, "collect_diagnostics", return_value=device()), patch.object(
                setup.socket, "socket", side_effect=AssertionError("unexpected network socket")), redirect_stdout(output):
            self.assertEqual(setup.main(["--no-discovery", "--json"]), 0)
        report = json.loads(output.getvalue())
        self.assertEqual(report["assessment"]["status"], "candidate")
        self.assertFalse(report["network"]["attempted"])
        self.assertEqual(report["network"]["running_hosts"], [])

    def test_invalid_cli_numbers_and_urls_exit_before_diagnostics(self):
        invalid_args = (("--timeout", "nan"), ("--timeout", "6"), ("--min-cpus", "0"),
                        ("--min-cpus", "1.5"), ("--min-disk-gib", "-1"),
                        ("--discovery-port", "65536"), ("--target", "not-an-ip"),
                        ("--host-url", "http://user:password@localhost"),
                        ("--host-url", "http://localhost/\n"))
        for arguments in invalid_args:
            with self.subTest(arguments=arguments), redirect_stderr(io.StringIO()), patch.object(
                    setup, "collect_diagnostics") as collect:
                with self.assertRaises(SystemExit) as raised:
                    setup.main(arguments)
                self.assertEqual(raised.exception.code, 2)
                collect.assert_not_called()


if __name__ == "__main__":
    unittest.main()
