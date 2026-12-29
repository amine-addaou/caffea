"""Zero-dependency ONVIF / WS-Discovery LAN camera scanner for CAFFÉA Bridge.

Uses UDP multicast (239.255.255.250:3702) to automatically detect IP cameras and NVRs
(Hikvision, Dahua, Uniview, Reolink, TP-Link Tapo) on the café's local network so
owners never have to hunt for IP addresses or memorize RTSP syntax.
"""

from __future__ import annotations

import logging
import re
import socket
import time
import uuid
from dataclasses import asdict, dataclass

logger = logging.getLogger("caffea.bridge.onvif")

WS_DISCOVERY_MULTICAST = "239.255.255.250"
WS_DISCOVERY_PORT = 3702

_PROBE_TEMPLATE = """<?xml version="1.0" encoding="UTF-8"?>
<e:Envelope xmlns:e="http://www.w3.org/2003/05/soap-envelope"
            xmlns:w="http://schemas.xmlsoap.org/ws/2004/08/addressing"
            xmlns:d="http://schemas.xmlsoap.org/ws/2005/04/discovery"
            xmlns:dn="http://www.onvif.org/ver10/network/wsdl">
  <e:Header>
    <w:MessageID>uuid:{msg_id}</w:MessageID>
    <w:To e:mustUnderstand="true">urn:schemas-xmlsoap-org:ws:2005:04:discovery</w:To>
    <w:Action a:mustUnderstand="true"
              xmlns:a="http://schemas.xmlsoap.org/ws/2004/08/addressing">
      http://schemas.xmlsoap.org/ws/2005/04/discovery/Probe
    </w:Action>
  </e:Header>
  <e:Body>
    <d:Probe>
      <d:Types>dn:NetworkVideoTransmitter</d:Types>
    </d:Probe>
  </e:Body>
</e:Envelope>"""


@dataclass(frozen=True)
class DiscoveredCameraInfo:
    ip: str
    port: int
    brand: str
    model: str | None
    hardware_id: str | None
    suggested_rtsp_path: str

    def to_payload(self) -> dict[str, object]:
        return asdict(self)


def _guess_brand_and_path(xml_text: str) -> tuple[str, str]:
    low = xml_text.lower()
    if "hikvision" in low or "ds-2cd" in low:
        return "Hikvision", "/Streaming/Channels/101"
    if "dahua" in low or "ipc-hd" in low:
        return "Dahua", "/cam/realmonitor?channel=1&subtype=0"
    if "uniview" in low or "unv" in low:
        return "Uniview", "/unicast/c1/s0/live"
    if "reolink" in low:
        return "Reolink", "/h264Preview_01_main"
    if "tapo" in low or "tp-link" in low:
        return "TP-Link Tapo", "/stream1"
    return "ONVIF", "/Streaming/Channels/101"


def _extract_hardware_id(xml_text: str) -> str | None:
    match = re.search(r"urn:uuid:([a-zA-Z0-9-]+)", xml_text)
    if match:
        return match.group(1)[:64]
    mac_match = re.search(r"([0-9a-fA-F]{2}(?:[:-][0-9a-fA-F]{2}){5})", xml_text)
    if mac_match:
        return mac_match.group(1).lower()
    return None


def _extract_model(xml_text: str) -> str | None:
    match = re.search(r"onvif://www\.onvif\.org/hardware/([^\s<]+)", xml_text)
    if match:
        return match.group(1)[:80]
    match2 = re.search(r"onvif://www\.onvif\.org/name/([^\s<]+)", xml_text)
    if match2:
        return match2.group(1)[:80]
    return None


def discover_onvif_cameras(*, timeout_seconds: float = 2.5) -> list[DiscoveredCameraInfo]:
    """Broadcast one WS-Discovery probe on LAN and return unique discovered IP cameras."""
    probe = _PROBE_TEMPLATE.format(msg_id=uuid.uuid4()).encode("utf-8")
    found: dict[str, DiscoveredCameraInfo] = {}

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
    try:
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2)
        sock.settimeout(0.4)
        sock.sendto(probe, (WS_DISCOVERY_MULTICAST, WS_DISCOVERY_PORT))

        deadline = time.monotonic() + max(0.5, timeout_seconds)
        while time.monotonic() < deadline:
            try:
                data, addr = sock.recvfrom(8192)
            except TimeoutError:
                continue
            except OSError:
                break
            ip = str(addr[0])
            if ip in found:
                continue
            xml_text = data.decode("utf-8", errors="ignore")
            brand, rtsp_path = _guess_brand_and_path(xml_text)
            found[ip] = DiscoveredCameraInfo(
                ip=ip,
                port=554,
                brand=brand,
                model=_extract_model(xml_text),
                hardware_id=_extract_hardware_id(xml_text),
                suggested_rtsp_path=rtsp_path,
            )
    except OSError as exc:
        logger.debug("ONVIF multicast discovery skipped: %s", exc)
    finally:
        sock.close()

    return list(found.values())
