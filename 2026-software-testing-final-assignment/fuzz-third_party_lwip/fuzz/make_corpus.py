"""Generate and verify deterministic raw Ethernet seeds for the lwIP target."""
from __future__ import annotations

import argparse
import hashlib
import ipaddress
import json
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LOCAL_MAC = bytes.fromhex("020000000001")
PEER_MAC = bytes.fromhex("020000000002")
LOCAL4 = ipaddress.ip_address("192.0.2.1").packed
PEER4 = ipaddress.ip_address("192.0.2.2").packed
LOCAL6 = ipaddress.ip_address("fe80::ff:fe00:1").packed
PEER6 = ipaddress.ip_address("fe80::ff:fe00:2").packed


def checksum(data: bytes) -> int:
    if len(data) % 2:
        data += b"\0"
    value = sum(struct.unpack("!" + "H" * (len(data) // 2), data))
    while value >> 16:
        value = (value & 0xFFFF) + (value >> 16)
    return (~value) & 0xFFFF


def eth(kind: int, data: bytes, dest: bytes = LOCAL_MAC) -> bytes:
    return dest + PEER_MAC + struct.pack("!H", kind) + data


def ip4(
    proto: int,
    body: bytes,
    dest: bytes = LOCAL4,
    ttl: int = 64,
    options: bytes = b"",
    fragment: int = 0,
    src: bytes = PEER4,
) -> bytes:
    if len(options) % 4:
        raise ValueError("IPv4 options must be padded to a multiple of four bytes")
    ihl = 5 + len(options) // 4
    header = struct.pack(
        "!BBHHHBBH4s4s",
        (4 << 4) | ihl,
        0,
        20 + len(options) + len(body),
        1,
        fragment,
        ttl,
        proto,
        0,
        src,
        dest,
    ) + options
    header = header[:10] + struct.pack("!H", checksum(header)) + header[12:]
    return header + body


def ip6(
    proto: int,
    body: bytes,
    dest: bytes = LOCAL6,
    hop: int = 64,
    src: bytes = PEER6,
) -> bytes:
    return struct.pack("!IHBB16s16s", 0x60000000, len(body), proto, hop, src, dest) + body


def transport4(proto: int, body: bytes, dest: bytes = LOCAL4, src: bytes = PEER4) -> bytes:
    pseudo = src + dest + struct.pack("!BBH", 0, proto, len(body))
    offset = 6 if proto == 17 else 16
    return body[:offset] + struct.pack("!H", checksum(pseudo + body)) + body[offset + 2 :]


def transport6(proto: int, body: bytes, dest: bytes = LOCAL6, src: bytes = PEER6) -> bytes:
    pseudo = src + dest + struct.pack("!I3xB", len(body), proto)
    offset = 6 if proto == 17 else 2
    return body[:offset] + struct.pack("!H", checksum(pseudo + body)) + body[offset + 2 :]


def udp(src_port: int, dst_port: int, payload: bytes, with_checksum: bool = False) -> bytes:
    packet = struct.pack("!HHHH", src_port, dst_port, 8 + len(payload), 0) + payload
    return transport4(17, packet) if with_checksum else packet


def tcp(flags: int, payload: bytes = b"", options: bytes = b"", seq: int = 1, ack: int = 0) -> bytes:
    if len(options) % 4:
        raise ValueError("TCP options must be padded to a multiple of four bytes")
    data_offset = (20 + len(options)) // 4
    header = struct.pack("!HHIIBBHHH", 54321, 12345, seq, ack, data_offset << 4, flags, 4096, 0, 0)
    return transport4(6, header + options + payload)


def icmp4(kind: int, code: int, payload: bytes, dest: bytes = LOCAL4, ttl: int = 64) -> bytes:
    message = struct.pack("!BBH", kind, code, 0) + payload
    message = message[:2] + struct.pack("!H", checksum(message)) + message[4:]
    return eth(0x0800, ip4(1, message, dest=dest, ttl=ttl))


def icmp6(kind: int, payload: bytes, dest: bytes = LOCAL6, hop: int = 64, src: bytes = PEER6) -> bytes:
    message = transport6(58, bytes([kind, 0, 0, 0]) + payload, dest=dest, src=src)
    return eth(0x86DD, ip6(58, message, dest=dest, hop=hop, src=src))


def ipv6_extension(header_kind: int, next_header: int, fields: bytes = b"") -> bytes:
    """Build one eight-byte IPv6 extension header used by directed seeds."""
    if header_kind == 44:  # Fragment header has a fixed layout.
        if len(fields) != 6:
            raise ValueError("IPv6 fragment fields must be six bytes")
        return bytes([next_header, 0]) + fields
    data = bytes([next_header, 0]) + fields
    if len(data) > 8:
        raise ValueError("This seed helper emits one eight-byte extension header")
    return data.ljust(8, b"\0")


def generate() -> dict[str, bytes]:
    udp_packet = udp(54321, 12345, b"fuzz")
    udp_dynamic_port = udp(54321, 49153, b"dynamic")
    tcp_syn = tcp(flags=0x02)
    echo4 = struct.pack("!HH", 1, 1) + b"hello"
    arp_request = struct.pack("!HHBBH", 1, 0x0800, 6, 4, 1) + PEER_MAC + PEER4 + b"\0" * 6 + LOCAL4

    echo6 = transport6(58, struct.pack("!BBHHH", 128, 0, 0, 1, 1) + b"hello")
    ns_dest = ipaddress.ip_address("ff02::1:ff00:1").packed
    ns_payload = LOCAL6 + bytes([1, 1]) + PEER_MAC
    ns = transport6(58, bytes.fromhex("8700000000000000") + ns_payload, ns_dest)

    alert_options = bytes.fromhex("94040000")  # IPv4 Router Alert option.
    record_route = bytes.fromhex("0707040000000000")
    tcp_options = bytes.fromhex("020405b4010303070101080a0000000100000001")
    quoted_udp = ip4(17, udp(54321, 12345, b"quote"))[:28]

    udp6 = transport6(17, struct.pack("!HHHH", 54321, 12345, 12, 0) + b"fuzz")
    hbh = ipv6_extension(0, 17, bytes.fromhex("010400000000"))  # PadN option.
    destopts = ipv6_extension(60, 17, bytes.fromhex("010400000000"))
    routing = ipv6_extension(43, 17, bytes.fromhex("000000000000"))
    fragment = ipv6_extension(44, 17, bytes.fromhex("000000010000"))
    udp6_body = struct.pack("!HHHH", 54321, 12345, 12, 0) + b"fuzz"

    ns_frame = eth(0x86DD, ip6(58, ns, dest=ns_dest, hop=255), bytes.fromhex("3333ff000001"))
    na_payload = bytes.fromhex("6000000000000000") + LOCAL6 + bytes([2, 1]) + PEER_MAC
    na_frame = icmp6(136, na_payload, hop=255, src=LOCAL6)
    rs_frame = icmp6(133, bytes.fromhex("00000000") + bytes([1, 1]) + PEER_MAC, dest=ipaddress.ip_address("ff02::2").packed, hop=255)
    mld_group = ipaddress.ip_address("ff02::1").packed
    mld_query = bytes([130, 0, 0, 0]) + struct.pack("!HH", 10000, 0) + mld_group
    mld_dest = ipaddress.ip_address("ff02::1").packed
    mld_frame = eth(
        0x86DD,
        ip6(58, transport6(58, mld_query, dest=mld_dest), dest=mld_dest, hop=1),
        bytes.fromhex("333300000001"),
    )

    igmp = bytes.fromhex("1164000000000000")
    igmp = igmp[:2] + struct.pack("!H", checksum(igmp)) + igmp[4:]
    igmp_report = bytes.fromhex("1600000000000000")
    igmp_report = igmp_report[:2] + struct.pack("!H", checksum(igmp_report)) + igmp_report[4:]
    igmp_group = ipaddress.ip_address("224.0.0.1").packed
    igmp_mac = bytes.fromhex("01005e000001")
    mdns_group = ipaddress.ip_address("224.0.0.251").packed
    igmp_specific_query = bytes([0x11, 10, 0, 0]) + mdns_group
    igmp_specific_query = igmp_specific_query[:2] + struct.pack("!H", checksum(igmp_specific_query)) + igmp_specific_query[4:]
    igmp_specific_report = bytes([0x16, 0, 0, 0]) + mdns_group
    igmp_specific_report = igmp_specific_report[:2] + struct.pack("!H", checksum(igmp_specific_report)) + igmp_specific_report[4:]

    arp_reply = struct.pack("!HHBBH", 1, 0x0800, 6, 4, 2) + PEER_MAC + PEER4 + LOCAL_MAC + LOCAL4
    vlan = LOCAL_MAC + PEER_MAC + struct.pack("!HHH", 0x8100, 1, 0x0800) + ip4(17, udp_packet)

    seeds = {
        # Original course seeds retained as the comparison baseline.
        "arp-request.bin": eth(0x0806, arp_request, b"\xff" * 6),
        "ipv4-udp.bin": eth(0x0800, ip4(17, udp_packet)),
        "ipv4-tcp-syn.bin": eth(0x0800, ip4(6, tcp_syn)),
        "ipv4-icmp-echo.bin": icmp4(8, 0, echo4),
        "ipv4-igmp-query.bin": eth(0x0800, ip4(2, igmp, dest=igmp_group, ttl=1), igmp_mac),
        "ipv6-udp.bin": eth(0x86DD, ip6(17, udp6)),
        "ipv6-icmp-echo.bin": eth(0x86DD, ip6(58, echo6)),
        "ipv6-neighbor-solicit.bin": ns_frame,
        "truncated-ethernet.bin": LOCAL_MAC + b"\x02\x00",
        "unknown-ethertype.bin": eth(0x88B5, b"fuzz"),

        # Improvement: valid protocol boundaries and uncommon control paths.
        "arp-reply.bin": eth(0x0806, arp_reply),
        "arp-gratuitous.bin": eth(0x0806, struct.pack("!HHBBH", 1, 0x0800, 6, 4, 1) + PEER_MAC + LOCAL4 + b"\0" * 6 + LOCAL4, b"\xff" * 6),
        "ethernet-vlan-ipv4.bin": vlan,
        "ipv4-options-router-alert.bin": eth(0x0800, ip4(17, udp_packet, options=alert_options)),
        "ipv4-options-record-route.bin": eth(0x0800, ip4(17, udp_packet, options=record_route)),
        "ipv4-udp-empty.bin": eth(0x0800, ip4(17, udp(54321, 12345, b""))),
        "ipv4-udp-dynamic-port.bin": eth(0x0800, ip4(17, udp_dynamic_port)),
        "ipv4-udp-broadcast.bin": eth(0x0800, ip4(17, udp(54321, 12345, b"broadcast"), dest=bytes.fromhex("ffffffff")), b"\xff" * 6),
        "ipv4-udp-multicast.bin": eth(0x0800, ip4(17, udp(54321, 5353, b"mdns"), dest=bytes.fromhex("e00000fb")), bytes.fromhex("01005e0000fb")),
        "ipv4-udp-fragment-first.bin": eth(0x0800, ip4(17, udp_packet, fragment=0x2000)),
        "ipv4-udp-fragment-later.bin": eth(0x0800, ip4(17, b"fragment-tail-data", fragment=1)),
        "ipv4-tcp-syn-options.bin": eth(0x0800, ip4(6, tcp(0x02, options=tcp_options))),
        "ipv4-tcp-fin-ack.bin": eth(0x0800, ip4(6, tcp(0x11, payload=b"end", seq=2, ack=1))),
        "ipv4-tcp-reset.bin": eth(0x0800, ip4(6, tcp(0x14, seq=0xFFFFFFFF, ack=0xFFFFFFFF))),
        "ipv4-icmp-destination-unreachable.bin": icmp4(3, 3, bytes(4) + quoted_udp),
        "ipv4-icmp-time-exceeded.bin": icmp4(11, 0, bytes(4) + quoted_udp),
        "ipv4-igmp-report.bin": eth(0x0800, ip4(2, igmp_report, dest=igmp_group, ttl=1), igmp_mac),
        "ipv4-igmp-specific-query.bin": eth(0x0800, ip4(2, igmp_specific_query, dest=mdns_group, ttl=1), bytes.fromhex("01005e0000fb")),
        "ipv4-igmp-specific-report.bin": eth(0x0800, ip4(2, igmp_specific_report, dest=mdns_group, ttl=1), bytes.fromhex("01005e0000fb")),
        "ipv6-udp-hopopts.bin": eth(0x86DD, ip6(0, hbh + udp6_body)),
        "ipv6-udp-destopts.bin": eth(0x86DD, ip6(60, destopts + udp6_body)),
        "ipv6-udp-routing.bin": eth(0x86DD, ip6(43, routing + udp6_body)),
        "ipv6-udp-fragment.bin": eth(0x86DD, ip6(44, fragment + udp6_body)),
        "ipv6-neighbor-advert.bin": na_frame,
        "ipv6-router-solicit.bin": rs_frame,
        "ipv6-mld-query.bin": mld_frame,
    }
    return seeds


def manifest_for(seeds: dict[str, bytes]) -> list[dict[str, object]]:
    return [
        {"file": name, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
        for name, data in sorted(seeds.items())
    ]


def verify(seeds: dict[str, bytes]) -> bool:
    corpus = ROOT / "corpus"
    expected_names = set(seeds)
    actual_names = {path.name for path in corpus.iterdir() if path.is_file()} if corpus.exists() else set()
    if expected_names != actual_names:
        print(f"Corpus file set mismatch: missing={sorted(expected_names - actual_names)}, extra={sorted(actual_names - expected_names)}", file=sys.stderr)
        return False
    for name, data in seeds.items():
        if (corpus / name).read_bytes() != data:
            print(f"Corpus content differs: {name}", file=sys.stderr)
            return False
    expected_manifest = json.dumps(manifest_for(seeds), indent=2) + "\n"
    actual_manifest = (ROOT / "corpus-manifest.json").read_text(encoding="utf-8")
    if actual_manifest != expected_manifest:
        print("corpus-manifest.json differs from generated seeds", file=sys.stderr)
        return False
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="verify seed bytes and manifest without writing files")
    args = parser.parse_args()
    seeds = generate()
    corpus = ROOT / "corpus"
    manifest_path = ROOT / "corpus-manifest.json"
    if args.check:
        if not verify(seeds):
            return 1
        print(f"Verified {len(seeds)} deterministic raw Ethernet seeds")
        return 0

    corpus.mkdir(exist_ok=True)
    for name, data in seeds.items():
        (corpus / name).write_bytes(data)
    manifest_path.write_text(json.dumps(manifest_for(seeds), indent=2) + "\n", encoding="utf-8")
    print(f"Generated {len(seeds)} raw Ethernet seeds; run this script with --check to verify them")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
