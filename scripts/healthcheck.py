from urllib.request import urlopen


with urlopen("http://127.0.0.1:8000/healthz", timeout=1) as response:
    if response.status != 200:
        raise SystemExit(1)
