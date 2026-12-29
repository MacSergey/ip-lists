
import ipaddress
import re
import html

import requests

from pathlib import Path
from html.parser import HTMLParser


# Paths
BASE_DIR = Path(__file__).resolve().parent.parent
SOURCES_FILE = BASE_DIR / "sources.txt"
CUSTOM_FILE = BASE_DIR / "custom.txt"
OUTPUT_DIR = BASE_DIR / "public"


class TextExtractor(HTMLParser):
    """Extract readable text from HTML pages."""

    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)

    def get_text(self):
        return " ".join(self.parts)


def download_source(url):
    """Download a source and return its text."""

    print(f"Downloading: {url}")

    response = requests.get(
        url,
        timeout=60,
        headers={
            "User-Agent": "IP-Lists-Aggregator/1.0"
        }
    )

    response.raise_for_status()
    response.encoding = response.apparent_encoding or "utf-8"

    content = response.text

    # Extract text from HTML if necessary
    if "<html" in content.lower() or "<table" in content.lower():
        parser = TextExtractor()
        parser.feed(content)
        content = parser.get_text()

    return html.unescape(content)


def extract_ips(content):
    """Extract IPv4, IPv6 and CIDR networks."""

    result = set()

    candidates = re.findall(
        r"[0-9A-Fa-f:.]+(?:/\d{1,3})?",
        content
    )

    for candidate in candidates:

        candidate = candidate.strip(
            ".,;:()[]{}<>\"'"
        )

        if not candidate:
            continue

        if "." not in candidate and ":" not in candidate:
            continue

        try:
            ip = ipaddress.ip_address(candidate)
            result.add(str(ip))
            continue

        except ValueError:
            pass

        try:
            network = ipaddress.ip_network(
                candidate,
                strict=False
            )

            result.add(str(network))

        except ValueError:
            continue

    return result


def load_custom_ips():
    """Load manually specified IPs and networks."""

    result = set()

    if not CUSTOM_FILE.exists():
        print("custom.txt not found. Skipping custom entries.")
        return result

    print(f"Loading custom addresses: {CUSTOM_FILE}")

    content = CUSTOM_FILE.read_text(encoding="utf-8")

    for line_number, line in enumerate(content.splitlines(), 1):

        line = line.split("#", 1)[0].strip()

        if not line:
            continue

        try:
            # Individual IP address
            ip = ipaddress.ip_address(line)
            result.add(str(ip))
            continue

        except ValueError:
            pass

        try:
            # CIDR network
            network = ipaddress.ip_network(
                line,
                strict=False
            )

            result.add(str(network))

        except ValueError:
            raise ValueError(
                f"Invalid address in custom.txt, "
                f"line {line_number}: {line}"
            )

    print(f"Custom entries loaded: {len(result)}")

    return result


def sort_ips(items):
    """Sort IP addresses and networks."""

    def sort_key(item):

        if "/" in item:
            network = ipaddress.ip_network(item)

            return (
                network.version,
                int(network.network_address),
                network.prefixlen
            )

        ip = ipaddress.ip_address(item)

        return (
            ip.version,
            int(ip),
            129 if ip.version == 6 else 33
        )

    return sorted(items, key=sort_key)


def save_list(filename, items):
    """Save a list to a TXT file."""

    path = OUTPUT_DIR / filename

    path.write_text(
        "\n".join(sort_ips(items)) + "\n",
        encoding="utf-8"
    )

    print(f"Saved {filename}: {len(items)} entries")


def main():

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    if not SOURCES_FILE.exists():
        raise FileNotFoundError("sources.txt not found")

    sources = [
        line.strip()
        for line in SOURCES_FILE.read_text(
            encoding="utf-8"
        ).splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]

    if not sources:
        raise RuntimeError("No sources configured")

    all_ips = set()

    print(f"Sources found: {len(sources)}")

    # Download and process remote sources
    for url in sources:

        content = download_source(url)
        ips = extract_ips(content)

        if not ips:
            raise RuntimeError(
                f"No IP addresses found in source: {url}"
            )

        print(f"Extracted: {len(ips)} entries")

        all_ips.update(ips)

    # Add custom addresses
    custom_ips = load_custom_ips()
    all_ips.update(custom_ips)

    if not all_ips:
        raise RuntimeError("No IP addresses collected")

    # Separate IPv4 and IPv6
    ipv4 = set()
    ipv6 = set()

    for item in all_ips:

        if "/" in item:
            version = ipaddress.ip_network(item).version
        else:
            version = ipaddress.ip_address(item).version

        if version == 4:
            ipv4.add(item)
        else:
            ipv6.add(item)

    # Save results
    save_list("all.txt", all_ips)
    save_list("ipv4.txt", ipv4)
    save_list("ipv6.txt", ipv6)

    # Generate index page
    index = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>IP Lists</title>
</head>
<body>
<h1>Combined IP Lists</h1>
<ul>
<li><a href="all.txt">All IP addresses</a></li>
<li><a href="ipv4.txt">IPv4 only</a></li>
<li><a href="ipv6.txt">IPv6 only</a></li>
</ul>
</body>
</html>
"""

    (OUTPUT_DIR / "index.html").write_text(
        index,
        encoding="utf-8"
    )

    print("--------------------------------")
    print(f"Remote + custom entries: {len(all_ips)}")
    print(f"Custom entries: {len(custom_ips)}")
    print(f"IPv4 entries: {len(ipv4)}")
    print(f"IPv6 entries: {len(ipv6)}")
    print("Update completed successfully!")


if __name__ == "__main__":
    main()
