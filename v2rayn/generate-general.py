# /// script
# requires-python = ">=3.10"
# dependencies = ["maxminddb==2.7.0"]
# ///

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import hashlib
from ipaddress import collapse_addresses, ip_network
import json
from pathlib import Path
import re
from urllib.request import urlopen

import maxminddb


ROOT = Path(__file__).resolve().parents[1]
SHADOWROCKET = ROOT / "shadowrocket"
LAZY = (
    "https://raw.githubusercontent.com/johnshall/Shadowrocket-ADBlock-Rules-Forever/"
    "72cd8161866fb5257669f9a9df939216d259acf6/lazy_group.conf"
)
PINS = {
    ("iab0x00", "ProxyRules", "main"): "96cfe3360e70a2031b034fa0e8dd8228d1a7c3c7",
    ("blackmatrix7", "ios_rule_script", "master"): "0b6897dc17e0c513d25449c935a9694818e32f0c",
}
GEO_DIR = Path(
    "/Applications/Shadowrocket.app/Contents/PlugIns/MacPacketTunnel.appex/Contents/Resources"
)
DOMAIN_PREFIXES = {
    "DOMAIN": "full:", "HOST": "full:",
    "DOMAIN-SUFFIX": "domain:", "HOST-SUFFIX": "domain:",
    "DOMAIN-KEYWORD": "", "HOST-KEYWORD": "",
}
IP_TYPES = {"IP-CIDR", "IP-CIDR6", "IP6-CIDR"}
ALIASES = {"claude": "Claude Japan fixed", "openai": "OpenAI US fixed"}


def sections(text):
    result = defaultdict(list)
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith(("#", ";", "//")):
            continue
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1].lower()
        else:
            result[section].append(line)
    return result


def fetch(url):
    with urlopen(url, timeout=20) as response:
        return response.read().decode("utf-8-sig")


def load_list(url):
    remote = "https://raw.githubusercontent.com/"
    own = remote + "scubers/rule-set/main/shadowrocket/"
    if url.startswith(own):
        name = url[len(own):]
        if Path(name).name != name or not name.endswith(".list"):
            raise ValueError(f"Invalid local rule-set name: {name}")
        path = SHADOWROCKET / name
        return f"shadowrocket/{name}", path.read_text(encoding="utf-8-sig")
    if not url.startswith(remote):
        raise ValueError(f"Unpinned rule-set: {url}")
    user, repo, branch, path = url[len(remote):].split("/", 3)
    revision = PINS[user, repo, branch]
    pinned = f"{remote}{user}/{repo}/{revision}/{path}"
    return pinned, fetch(pinned)


def networks(path, extract, wanted):
    matches = defaultdict(list)
    with maxminddb.open_database(str(path), maxminddb.MODE_MMAP) as db:
        for network, record in db:
            label = extract(record)
            if label in wanted:
                matches[label].append(network)
    result = {}
    for label in wanted:
        if not matches[label]:
            raise ValueError(f"{path.name} has no data for {label}")
        result[label] = [
            str(net)
            for version in (4, 6)
            for net in collapse_addresses(n for n in matches[label] if n.version == version)
        ]
    return result


def route_entries(source, text, policy):
    for index, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith(("#", ";", "//")):
            continue
        parts = [part.strip() for part in line.split(",")]
        kind, value = parts[:2]
        yield source, index, policy, kind.upper(), value, parts[2:]


def outbound_for(policy, groups, overrides, trail=()):
    key = policy.casefold()
    if key in overrides:
        return overrides[key]
    if key in ALIASES:
        return ALIASES[key]
    if key in ("direct", "proxy"):
        return key
    if key in ("reject", "reject-drop", "reject-no-drop"):
        return "block"
    if key in trail:
        raise ValueError(f"Policy group cycle: {trail + (key,)}")
    mode, first, *_ = groups[key]
    if mode != "select":
        raise ValueError(f"Add an explicit binding for {policy} ({mode})")
    return outbound_for(first, groups, overrides, trail + (key,))


def save(path, document):
    path.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def settings(lines):
    return {key.strip(): value.strip() for key, value in
            (line.split("=", 1) for line in lines)}


def generate(geo_dir, output, overrides):
    general_path = SHADOWROCKET / "extended-general.conf"
    general = sections(general_path.read_text(encoding="utf-8"))
    includes = [item.split("=", 1)[1].strip() for item in general["general"]
                if item.partition("=")[0].strip() == "include"]
    if includes != ["lazy_group.conf"]:
        raise ValueError("Expected the General entry to include lazy_group.conf")
    lazy_text = fetch(LAZY)
    lazy = sections(lazy_text)
    groups = {}
    for line in lazy["proxy group"] + general["proxy group"]:
        name, spec = line.split("=", 1)
        groups[name.strip().casefold()] = [value.strip() for value in spec.split(",")]
    chunks = [("General", line) for line in general["rule"]] + [
        ("lazy_group", line) for line in lazy["rule"]
    ]
    if not chunks or chunks[-1][1] != "FINAL,PROXY":
        raise ValueError("Expected FINAL,PROXY as the last rule")
    urls = [line.split(",")[1].strip() for _, line in chunks if line.startswith("RULE-SET,")]
    with ThreadPoolExecutor(max_workers=10) as pool:
        lists = dict(zip(urls, pool.map(load_list, urls)))
    country_path = geo_dir / "GeoLite2-Country.mmdb"
    asn_path = geo_dir / "GeoLite2-ASN.mmdb"
    entries = []
    for source, line in chunks:
        parts = [field.strip() for field in line.split(",")]
        kind, value = parts[:2]
        if kind == "RULE-SET":
            if len(parts) != 3:
                raise ValueError(f"Unexpected RULE-SET options: {line}")
            origin, text = lists[value]
            entries.append((origin.rsplit("/", 1)[-1], list(route_entries(origin, text, parts[2]))))
        elif kind == "FINAL":
            if line != "FINAL,PROXY":
                raise ValueError(f"Unexpected final policy: {line}")
        else:
            entries.append((source, list(route_entries(source, line, parts[2]))))
    wanted_asns = {
        int(value.upper().removeprefix("AS"))
        for _, chunk in entries for _, _, _, kind, value, _ in chunk if kind == "IP-ASN"
    }
    country = networks(country_path, lambda r: r.get("country", {}).get("iso_code"), {"CN"})
    asns = networks(asn_path, lambda r: r.get("autonomous_system_number"), wanted_asns)
    types = Counter()
    policy_bindings = {}
    unsupported = []
    no_resolve = Counter()
    output_rules = {"Domain": [], "Ip": []}
    for name, chunk in entries:
        match_sets = defaultdict(list)
        for origin, line_no, policy, kind, value, options in chunk:
            tag = outbound_for(policy, groups, overrides)
            policy_bindings[policy] = tag
            types[kind] += 1
            if "no-resolve" in (option.lower() for option in options):
                no_resolve[origin] += 1
            if kind in DOMAIN_PREFIXES:
                match_sets["Domain", policy, tag].append(DOMAIN_PREFIXES[kind] + value)
            elif kind in ("DOMAIN-WILDCARD", "HOST-WILDCARD"):
                pattern = re.escape(value).replace(r"\*", ".*").replace(r"\?", ".")
                match_sets["Domain", policy, tag].append("regexp:^" + pattern + "$")
            elif kind in IP_TYPES:
                match_sets["Ip", policy, tag].append(str(ip_network(value, strict=False)))
            elif kind == "GEOIP":
                match_sets["Ip", policy, tag].extend(country[value])
            elif kind == "IP-ASN":
                match_sets["Ip", policy, tag].extend(asns[int(value.upper().removeprefix("AS"))])
            else:
                unsupported.append({
                    "source": origin, "line": line_no, "policy": policy, "type": kind, "match": value
                })
        for (field, policy, tag), values in match_sets.items():
            output_rules[field].append({
                "Remarks": f"{policy} · {name}", "Enabled": True, "OutboundTag": tag,
                field: list(dict.fromkeys(values)),
            })
    general_settings = settings(lazy["general"] + general["general"])
    hosts = settings(lazy["host"] + general["host"])
    remote_dns = [general_settings[key].removesuffix("#proxy")
                  for key in ("dns-server", "fallback-dns-server")]
    if not all(value.startswith("https://") for value in remote_dns):
        raise ValueError("Expected HTTPS resolvers for General")
    if general_settings["dns-direct-system"] != "true":
        raise ValueError("Expected system DNS for direct traffic")
    dns = {
        "DirectDNS": "localhost",
        "RemoteDNS": ",".join(remote_dns),
        "ParallelQuery": False,
        "DirectExpectedIPs": "",
        "AddCommonHosts": False,
        "FakeIP": False,
        "Hosts": "\n".join(f"{name} {value}" for name, value in hosts.items()
                           if not value.startswith("server:")),
    }
    output.mkdir(parents=True, exist_ok=True)
    rules = output_rules["Domain"] + output_rules["Ip"]
    save(output / "general-xray.json", rules)
    save(output / "general-dns.json", dns)
    save(output / "general-report.json", {
        "entry": "shadowrocket/extended-general.conf",
        "lazy_group": {"url": LAZY, "sha256": hashlib.sha256(lazy_text.encode()).hexdigest()},
        "rule_sets": [
            {"source": path, "sha256": hashlib.sha256(text.encode()).hexdigest()}
            for path, text in lists.values()
        ],
        "geoip_sha256": {file.name: hashlib.sha256(file.read_bytes()).hexdigest()
                         for file in (country_path, asn_path)},
        "input_types": dict(types),
        "policy_bindings": policy_bindings,
        "unsupported": unsupported,
        "no_resolve": dict(no_resolve),
        "dns_and_transport_differences": [
            "Xray IPIfNonMatch applies DNS resolution globally, including per-rule no-resolve inputs.",
            "FINAL uses the first outbound (proxy) so it does not suppress the second IP pass.",
            "v2rayN simple DNS uses system DNS for direct-domain rules and remote DoH for proxy rules. "
            "Host-specific server overrides and exact fallback ordering can differ.",
            "Transport bypass, STUN, QUIC policy and DNS interception are platform settings.",
            "URL Rewrite and MITM are Shadowrocket application features.",
        ],
    })
    print(f"{len(lists)} lists, {sum(types.values())} matches, {len(rules)} Xray entries, "
          f"{len(unsupported)} unsupported, {sum(no_resolve.values())} no-resolve")


def main():
    parser = argparse.ArgumentParser(description="Build v2rayN rules from Shadowrocket General.")
    parser.add_argument("--geo-dir", type=Path, default=GEO_DIR)
    parser.add_argument("--out", type=Path, default=ROOT / "v2rayn/generated")
    parser.add_argument("--bindings", type=Path, help="JSON object of per-policy outbound overrides")
    args = parser.parse_args()
    overrides = json.loads(args.bindings.read_text(encoding="utf-8")) if args.bindings else {}
    generate(args.geo_dir, args.out, {key.casefold(): value for key, value in overrides.items()})


if __name__ == "__main__":
    main()
