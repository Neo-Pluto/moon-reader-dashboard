"""Tiny WebDAV client built on urllib (PROPFIND + GET)."""
from __future__ import annotations

import base64
import ssl
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

NS = {"d": "DAV:"}

PROPFIND_BODY = (
    b'<?xml version="1.0" encoding="utf-8" ?>'
    b'<d:propfind xmlns:d="DAV:"><d:prop>'
    b"<d:displayname/><d:getcontentlength/><d:getlastmodified/><d:resourcetype/>"
    b"</d:prop></d:propfind>"
)


class WebDAVError(RuntimeError):
    pass


def _ssl_context(insecure: bool) -> ssl.SSLContext | None:
    if not insecure:
        return None
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


def normalize_url(url: str, remote_path: str = "") -> str:
    base = (url or "").strip()
    if base and not base.endswith("/"):
        base += "/"
    path = (remote_path or "").strip().lstrip("/")
    if not path:
        return base
    return urllib.parse.urljoin(base, urllib.parse.quote(path))


def _request(
    method: str,
    url: str,
    username: str = "",
    password: str = "",
    insecure: bool = True,
    data: bytes | None = None,
    timeout: int = 30,
) -> bytes:
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("User-Agent", "moon-reader-hub/1.0")
    if data is not None:
        req.add_header("Content-Type", 'application/xml; charset="utf-8"')
    if username or password:
        token = base64.b64encode(f"{username}:{password}".encode("utf-8")).decode("ascii")
        req.add_header("Authorization", "Basic " + token)
    try:
        with urllib.request.urlopen(
            req, timeout=timeout, context=_ssl_context(insecure)
        ) as resp:
            return resp.read()
    except urllib.error.HTTPError as exc:
        raise WebDAVError(f"HTTP {exc.code} {exc.reason} ({url})") from exc
    except urllib.error.URLError as exc:
        raise WebDAVError(f"连接失败: {exc.reason} ({url})") from exc
    except TimeoutError as exc:
        raise WebDAVError(f"连接超时 ({url})") from exc


def _text(node, tag: str) -> str:
    # Values live inside <propstat><prop>, but some servers flatten them; search
    # the whole subtree so both layouts work.
    child = node.find(f".//d:{tag}", NS)
    return (child.text or "").strip() if child is not None else ""


def list_dir(
    url: str,
    remote_path: str = "",
    username: str = "",
    password: str = "",
    insecure: bool = True,
) -> list[dict]:
    target = normalize_url(url, remote_path)
    if not target.endswith("/"):
        target += "/"  # collections are addressed with a trailing slash
    body = _request("PROPFIND", target, username, password, insecure, PROPFIND_BODY)
    try:
        root = ET.fromstring(body)
    except ET.ParseError as exc:
        raise WebDAVError(f"无法解析服务器返回的 XML: {exc}") from exc

    entries = []
    for response in root.findall("d:response", NS):
        href = _text(response, "href")
        if not href:
            continue
        href = urllib.parse.unquote(href)
        name = href.rstrip("/").split("/")[-1]
        is_dir = response.find(".//d:resourcetype/d:collection", NS) is not None
        size_text = _text(response, "getcontentlength")
        entries.append(
            {
                "name": name,
                "href": href,
                "is_dir": is_dir,
                "size": int(size_text) if size_text.isdigit() else 0,
                "modified": _text(response, "getlastmodified"),
            }
        )
    return entries


def list_mrpro(url: str, remote_path: str = "", username: str = "", password: str = "", insecure: bool = True) -> list[dict]:
    items = [
        e for e in list_dir(url, remote_path, username, password, insecure)
        if not e["is_dir"] and e["name"].lower().endswith(".mrpro")
    ]
    return sorted(items, key=lambda e: (e["modified"], e["name"]), reverse=True)


def download(
    url: str,
    dest_path: str,
    remote_path: str = "",
    username: str = "",
    password: str = "",
    insecure: bool = True,
) -> int:
    target = normalize_url(url, remote_path)
    raw = _request("GET", target, username, password, insecure, timeout=120)
    with open(dest_path, "wb") as fh:
        fh.write(raw)
    return len(raw)
