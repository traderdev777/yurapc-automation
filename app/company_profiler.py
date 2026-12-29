"""Automated Business DNA profiler that analyzes an OEM website URL or pasted copy."""

from __future__ import annotations

import ipaddress
import re
import socket
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from typing import Any

from app.models import CompanyProfile
from app.rfp_parser import CERT_PATTERNS, SPEC_TOKENS

PRODUCT_PATTERNS: dict[str, list[str]] = {
    "Desktops": [r"\bdesktops?\b", r"\bpc(?:s)?\b", r"tower\s+pc", r"mini\s+pc", r"sff\s+pc"],
    "Laptops": [r"\blaptops?\b", r"\bnotebooks?\b", r"\bultrabooks?\b", r"chromebooks?"],
    "All-in-One PCs": [r"all[\s-]*in[\s-]*one", r"\baio\s+pcs?\b", r"\baio\b"],
    "Servers": [r"\bservers?\b", r"\brackmount\b", r"\bxeon\b", r"blade\s+server", r"\b2u\b"],
    "Workstations": [r"\bworkstations?\b", r"threadripper", r"cad\s+system", r"gpu\s+station"],
    "Thin Clients": [r"thin\s+clients?", r"zero\s+clients?", r"\bvdi\b", r"fanless\s+terminal"],
    "Rugged Devices": [r"\brugged", r"tactical\s+laptop", r"mil[\s-]*std", r"\bip65\b"],
    "Tablets": [r"\btablets?\b", r"edu\s*tab", r"slate\s+pc"],
    "Monitors": [r"\bmonitors?\b", r"ips\s+panel", r"ym100"],
}

REGION_HINTS: dict[str, list[str]] = {
    "North": ["delhi", "noida", "gurugram", "gurgaon", "chandigarh", "lucknow", "jaipur", "haryana", "uttar pradesh", "punjab"],
    "West": ["mumbai", "pune", "ahmedabad", "surat", "maharashtra", "gujarat", "goa"],
    "South": ["bengaluru", "bangalore", "hyderabad", "chennai", "kochi", "karnataka", "tamil nadu", "telangana", "kerala"],
    "East": ["kolkata", "bhubaneswar", "patna", "guwahati", "west bengal", "odisha", "assam"],
    "Central": ["indore", "bhopal", "nagpur", "raipur", "madhya pradesh", "chhattisgarh"],
}

MAX_RESPONSE_BYTES = 1_500_000


class _TextExtractor(HTMLParser):
    """Strip scripts/styles and capture title, meta description, h1, and body text."""

    def __init__(self) -> None:
        super().__init__()
        self._skip_depth = 0
        self._in_title = False
        self._in_h1 = False
        self.title_parts: list[str] = []
        self.h1_parts: list[str] = []
        self.meta_site_name: str = ""
        self.meta_desc: str = ""
        self.body_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t in ("script", "style", "noscript", "svg"):
            self._skip_depth += 1
        elif t == "title":
            self._in_title = True
        elif t == "h1":
            self._in_h1 = True
        elif t == "meta":
            attr_map = {k.lower(): (v or "") for k, v in attrs}
            prop = attr_map.get("property", "").lower()
            name = attr_map.get("name", "").lower()
            content = attr_map.get("content", "").strip()
            if prop == "og:site_name" and content:
                self.meta_site_name = content
            elif (name == "description" or prop == "og:description") and content and not self.meta_desc:
                self.meta_desc = content

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in ("script", "style", "noscript", "svg") and self._skip_depth > 0:
            self._skip_depth -= 1
        elif t == "title":
            self._in_title = False
        elif t == "h1":
            self._in_h1 = False

    def handle_data(self, data: str) -> None:
        if self._skip_depth > 0:
            return
        cleaned = " ".join(data.split())
        if not cleaned:
            return
        if self._in_title:
            self.title_parts.append(cleaned)
        if self._in_h1 and not self.h1_parts:
            self.h1_parts.append(cleaned)
        self.body_parts.append(cleaned)


def validate_public_url(url: str) -> str:
    """Validate URL scheme and block loopback, private, and link-local addresses (SSRF guard)."""
    parsed = urllib.parse.urlparse(url.strip())
    if parsed.scheme not in ("http", "https"):
        raise ValueError("Only http:// and https:// URLs are allowed")
    host = (parsed.hostname or "").strip().lower()
    if not host or host in ("localhost", "metadata.google.internal"):
        raise ValueError("Private or loopback hostnames are not permitted")

    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved:
            raise ValueError("Target IP range is not permitted")
    except ValueError as exc:
        if "not permitted" in str(exc):
            raise
        # Hostname is a domain name; resolve and verify non-private IPs when DNS is available.
        try:
            infos = socket.getaddrinfo(host, None)
            for info in infos:
                addr = ipaddress.ip_address(info[4][0])
                if addr.is_private or addr.is_loopback or addr.is_link_local or addr.is_reserved:
                    raise ValueError("Domain resolves to a non-public IP address")
        except socket.gaierror:
            # Caller may handle unreachable host separately.
            pass
    return url.strip()


def fetch_public_html(url: str, timeout: float = 8.0) -> str:
    safe_url = validate_public_url(url)
    req = urllib.request.Request(
        safe_url,
        headers={"User-Agent": "TenderOS-DNA-Profiler/1.0 (+https://tenderos.local)"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = resp.read(MAX_RESPONSE_BYTES)
        charset = resp.headers.get_content_charset() or "utf-8"
        return data.decode(charset, errors="replace")


def analyze_business_html(html: str, source_label: str = "website") -> dict[str, Any]:
    """Extract OEM Business DNA (products, certs, regions, keywords, hints) from HTML/text."""
    parser = _TextExtractor()
    parser.feed(html)
    title_raw = " ".join(parser.title_parts).strip()
    h1_raw = " ".join(parser.h1_parts).strip()
    full_text = " ".join([title_raw, parser.meta_desc, h1_raw, " ".join(parser.body_parts)]).strip()
    if len(full_text) < 10:
        raise ValueError("Insufficient readable content to build a Business DNA profile")
    lower = full_text.lower()

    # Company name heuristic
    name_candidate = parser.meta_site_name or (re.split(r"\s[|\-–—:]\s", title_raw)[0].strip() if title_raw else h1_raw)
    company_name = (name_candidate or "Extracted OEM Company")[:80]

    # Product lines
    products = [
        cat for cat, pats in PRODUCT_PATTERNS.items()
        if any(re.search(p, lower) for p in pats)
    ]
    if not products:
        products = ["Desktops", "Laptops"]

    # Certifications
    certs = [
        cid for cid, pats in CERT_PATTERNS.items()
        if any(re.search(p, lower) for p in pats)
    ]
    if "make in india" in lower or "mii" in lower:
        if "mii_class1" not in certs:
            certs.append("mii_class1")
    if "msme" in lower or "udyam" in lower:
        if "msme_udyam" not in certs:
            certs.append("msme_udyam")

    # Regions & HQ hint
    regions = [
        reg for reg, cities in REGION_HINTS.items()
        if any(c in lower for c in cities)
    ]
    if "pan-india" in lower or "pan india" in lower or "all india" in lower or len(regions) >= 3:
        regions = ["Pan-India", *regions]
    if not regions:
        regions = ["Pan-India"]

    hq_hint = ""
    for cities in REGION_HINTS.values():
        for city in cities:
            if re.search(rf"\b{re.escape(city)}\b", lower):
                hq_hint = city.title()
                break
        if hq_hint:
            break

    # Numeric hints (capacity, turnover, local content, service hubs)
    turnover_m = re.search(r"turnover[^\d]{0,24}(?:rs\.?|inr|₹)?\s*(\d+(?:\.\d+)?)\s*(?:cr|crore)", lower)
    cap_m = re.search(r"(\d{1,3}(?:,\d{3})+|\d{4,6})\s*(?:units|pcs|systems|computers)(?:\s*(?:/|per)\s*(?:year|annum|yr))?", lower)
    hubs_m = re.search(r"(\d{1,3})\+?\s*(?:service\s+cent(?:er|re)s|service\s+hubs|branch(?:es)?)", lower)
    mii_m = re.search(r"(\d{2})\s*%\s*(?:local\s+content|domestic|indigenou)", lower)

    keywords = sorted({tok for tok in SPEC_TOKENS if tok in lower} | {p.lower().split()[0] for p in products})

    profile_patch: dict[str, Any] = {
        "name": company_name,
        "products": products,
        "held_certs": certs,
        "target_regions": list(dict.fromkeys(regions)),
        "keywords": keywords,
    }
    if hq_hint:
        profile_patch["hq"] = f"{hq_hint}, India"
    if turnover_m:
        profile_patch["annual_turnover_cr"] = float(turnover_m.group(1))
    if cap_m:
        profile_patch["plant_capacity_units"] = int(cap_m.group(1).replace(",", ""))
    if hubs_m:
        profile_patch["service_centers"] = int(hubs_m.group(1))
    if mii_m:
        profile_patch["local_content_pct"] = float(mii_m.group(1))

    confidence = min(
        96,
        45
        + (12 if company_name != "Extracted OEM Company" else 0)
        + min(20, len(products) * 5)
        + min(16, len(certs) * 4)
        + (8 if hq_hint else 0),
    )

    return {
        "source": source_label,
        "confidence_pct": confidence,
        "detected_products": products,
        "detected_certs": certs,
        "detected_regions": list(dict.fromkeys(regions)),
        "detected_keywords": keywords,
        "profile_patch": profile_patch,
        "summary": (
            f"Detected {len(products)} hardware line(s), {len(certs)} certification(s), "
            f"and {len(keywords)} tender-matching keywords for {company_name}."
        ),
    }


def apply_patch_to_profile(base: CompanyProfile, patch: dict[str, Any]) -> CompanyProfile:
    merged = base.to_dict()
    for key, val in patch.items():
        if key in merged and val:
            merged[key] = val
    return CompanyProfile(**merged)


def profile_website_url(url: str) -> dict[str, Any]:
    html = fetch_public_html(url)
    return analyze_business_html(html, source_label=url.strip())
