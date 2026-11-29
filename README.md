# AYUSH Multi-Agent RAG

Local-first AYUSH knowledge synthesis. The repository now contains device diagnostics plus a **containerized architecture proof of concept**; it is not yet a corpus-backed AYUSH application.

## Run the proof-of-concept stack

The container stack tests the architecture with synthetic, non-medical fixture data. It starts PostgreSQL with pgvector, Valkey, one coordinator, and three source-role workers (`classical`, `pharmacopeia`, and `chemistry`). Worker queries use fixture text matching plus the pgvector distance operator, so the test also proves the database extension is available. The coordinator queries workers concurrently, preserves their citations, caches completed answers, and abstains when the fixture corpus contains no evidence.

Requires Docker Compose. It does not download or run a language model, train an embedding model, ingest AYUSH source texts, or provide medical guidance.

```powershell
./scripts/run-compose-tests.ps1
```

```sh
sh scripts/run-compose-tests.sh
```

The command builds the shared application image, starts the test profile, verifies an uncached cited answer for `Tulsi`, verifies the cache path, verifies abstention for an unknown herb, and tears the containers and volumes down. To inspect the stack manually, run `docker compose up --build`, then post `{"question":"Tulsi"}` to `http://localhost:8000/answer`.

Run the focused tests without containers:

```sh
python -m pytest -q
```

The [evaluation](docs/PRACTICAL_EVALUATION.md) It is plausible that this many services are too slow and memory-heavy for a real student-device deployment.

## Run diagnostics

Requires Python 3.11+ on Windows, Linux, or macOS. No Python packages or administrator privileges are required.

```sh
python setup_device.py
python setup_device.py --data-dir /path/to/existing/data-directory --json
```

On Windows, a data-volume path can be supplied as `--data-dir "D:\AYUSH\data"`. The directory must already exist. The script reads resource information and performs bounded discovery; it does not install software, write data files, join a host, or change firewall settings.

The report includes logical CPU count, total/available RAM, free space on the selected volume, optional NVIDIA VRAM, and Docker/Podman/Ollama command availability. Command presence does not establish that a daemon is running or models are installed. AMD/Apple GPU memory is not queried; missing GPU information is not a resource failure. CPU inference remains possible and may be slow.

| Starter resource floor | Default | Override |
| --- | --- | --- |
| Logical CPUs | 4 | `--min-cpus` |
| Total usable RAM | 12 GiB | `--min-ram-gib` |
| Currently available RAM | 8 GiB | `--min-available-ram-gib` |
| Free data-volume space | 30 GiB | `--min-disk-gib` |

These configurable floors are provisional estimates for a small local prototype, **not a model-fit, storage-growth, or latency guarantee**. A `candidate` result means the measured floors pass; `insufficient` identifies a failed floor; `unknown` means a required measurement could not be obtained. A busy device may become eligible after freeing RAM or disk space. Windows uses `GlobalMemoryStatusEx`, Linux uses `/proc/meminfo`, and macOS estimates available RAM from `vm_stat` free/inactive/speculative pages. A benchmark with the selected model and real stack is still required.

To check resources without LAN discovery:

```sh
python setup_device.py --no-discovery
```

## Volunteer a host candidate

On a device whose owner wants it to be discoverable:

```sh
python setup_device.py --advertise
```

This explicitly starts an IPv4 UDP discovery responder on port **54545** until Ctrl+C. It advertises a timestamped resource-assessment snapshot, hostname, and prospective API port, even if the assessment is `insufficient` or `unknown`. It does **not** start a RAG API, Ollama, database, installer, or scheduler. Restart it to refresh the snapshot after changing resources.

On another device:

```sh
python setup_device.py
python setup_device.py --target 192.168.1.10
```

Replace the example IP with the volunteering device's address. Defaults query the local IPv4 broadcast address and loopback; `--target` can be repeated with unicast or subnet-broadcast addresses for additional interfaces. `--discovery-port` must match on both devices. Discovery is capped at 16 candidate endpoints and deduplicates repeated replies from each endpoint.

The output separates:

- **Volunteered devices:** discovery responders, labeled with their resource estimate. Advertising is not application readiness.
- **Running AYUSH hosts:** endpoints that pass the AYUSH-specific HTTP readiness check below. Resources and operational readiness are separate observations.

Broadcast discovery normally stays on a local subnet. Firewalls, guest Wi-Fi isolation, multiple interfaces, VPNs, or routed networks can hide a host. A timeout means no host was verified, not proof that none exists. Use an explicit target or URL in those cases; there is no subnet or port-range scan. If needed, the device owner must allow the chosen UDP discovery port and application HTTP port on their private network.

## Check a running AYUSH application

Use an explicit base URL when discovery is unavailable, including for an IPv6 or HTTPS endpoint:

```sh
python setup_device.py --no-discovery --host-url http://192.168.1.10:8000
```

`--host-url` is repeatable and accepts an optional URL path prefix. Credentials, queries, fragments, and redirects are rejected, and probes bypass environment HTTP proxies. Discovered candidates are checked at `http://<reply-sender-IP>:<advertised-api-port>/healthz`; arbitrary remote URLs in discovery packets are not followed. Set `--api-port` on the advertiser if the prospective application uses a port other than 8000.

The future API must return HTTP 200 with this JSON at `<base-url>/healthz` **only when it is ready to serve**:

```json
{"service": "ayush-rag", "status": "ready"}
```

An Ollama endpoint, unrelated HTTP 200, `status: "starting"`, malformed response, or unavailable service is not a verified running AYUSH host. The script does not implement this application endpoint. HTTP response bodies are limited to 8 KiB. `--timeout` controls the discovery receive window, connection timeout, and absolute HTTP response deadline (default 1 second, maximum 5); HTTP checks run with at most four threads. Slow-drip responses cannot extend the response deadline. DNS resolution for explicitly named hosts follows the operating system resolver settings and can take longer; discovered peers use numeric IP addresses.

Discovery version 1 uses JSON UDP messages with `service: "ayush-rag"`, `version: 1`, a 32-character hexadecimal request nonce, and `kind: "discover"`/`"announcement"`. Responses must echo the nonce. Announcements carry `hostname`, `candidate_status`, `checked_at`, and `api_port`. These are unauthenticated local-network hints; neither an announcement nor a readiness marker establishes trust or authorizes joining a host. No credentials or detailed hardware inventory are advertised.

`--json` prints the same observations as a JSON report. Exit code 0 means the report completed, even if resources are insufficient or no hosts were discovered; inspect `assessment.status` and `network.running_hosts` for those results. Exit code 1 indicates advertising failed, and 2 indicates invalid arguments or an unreadable data directory. Ctrl+C stops advertisement cleanly.

## Run checks

```sh
python -B -m unittest discover -s tests -v
```

Tests use synthetic resource readings and short-lived loopback UDP/HTTP servers; they do not require a GPU, another device, model downloads, or access to the LAN.
