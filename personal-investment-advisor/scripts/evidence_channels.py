"""Primary-source evidence channels with explicit empty-result vs broken-channel classification.

Why this exists: a disclosure channel that answers HTTP 200 with a structurally
impossible payload (``announcements: null``) or with an error envelope is not
evidence that an issuer published nothing.  Treating the two as the same is the
most dangerous failure mode for a Thesis red team, so every fetch here returns a
health verdict and the caller must fail closed on ``broken``.
"""

from __future__ import annotations

import base64
import binascii
import datetime
import hashlib
import json
import math
import os

from artifact_io import atomic_text
from secure_transport import ANONYMOUS_POLICY, anonymous_policy, request as secure_request
from process_budget import remaining_seconds
import re
from pathlib import Path
from typing import Any, Callable
from urllib.parse import quote

SCHEMA_VERSION = "pia_evidence_channels_v1"

HEALTH_OK = "ok"
HEALTH_EMPTY = "empty"
HEALTH_BROKEN = "broken"

CN_TZ = datetime.timezone(datetime.timedelta(hours=8))
HK_TZ = datetime.timezone(datetime.timedelta(hours=8))

DEFAULT_USER_AGENT = (
    os.environ.get("PIA_SEC_USER_AGENT")
    or "PersonalInvestmentAdvisor/1.0 (+https://www.sec.gov/os/accessing-edgar-data; configure PIA_SEC_USER_AGENT)"
)

# Channels that were observed answering HTTP 200 without usable data.  They stay
# listed so a caller never reads "no data" out of a channel that is simply down.
KNOWN_BROKEN_CHANNELS: dict[str, str] = {
    "sse_bulletin_query": (
        "上交所 queryCompanyBulletinNew.do 对 2026-09-01..29 及全年窗口均返回 total=0，"
        "commonSoaQuery.do 返回 ExceptionInterceptor）。通道故障，不等于无公告。"
    ),
    "cninfo_announcement_query": (
        "巨潮 hisAnnouncement/query 对所有测试标的返回 announcements=null / totalAnnouncement=0"
        "（含 2025 对照窗口）。通道故障，不等于无公告。"
    ),
    "szse_attachment_pdf": (
        "深交所公告 PDF 直链（/disc/disk03/finalpage/...）返回 403 WAF 页面；"
        "应以公告列表记录为证据或改用巨潮 static 镜像。"
    ),
}

CNINFO_FULLTEXT_URL = "https://www.cninfo.com.cn/new/fulltextSearch/full"
CNINFO_STATIC_BASE = "https://static.cninfo.com.cn/"
SZSE_ANNLIST_URL = "https://www.szse.cn/api/disc/announcement/annList"
HKEX_PREFIX_URL = "https://www1.hkexnews.hk/search/prefix.do"
HKEX_SEARCH_URL = "https://www1.hkexnews.hk/search/titleSearchServlet.do"
SEC_TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
SEC_SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik}.json"
SEC_ARCHIVE_URL = "https://www.sec.gov/Archives/edgar/data/{cik_int}/{accession}/{document}"


def iso(epoch: float) -> str:
    return datetime.datetime.fromtimestamp(epoch, datetime.timezone.utc).isoformat().replace(
        "+00:00", "Z"
    )


def sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _cn_iso(epoch_seconds: float) -> str:
    return datetime.datetime.fromtimestamp(epoch_seconds, CN_TZ).isoformat()


def _parse_cn_datetime(value: str) -> str | None:
    text = (value or "").strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            parsed = datetime.datetime.strptime(text, fmt)
        except ValueError:
            continue
        return parsed.replace(tzinfo=CN_TZ).isoformat()
    return None


# --------------------------------------------------------------------- classifiers
def classify_cninfo_fulltext(payload: Any) -> tuple[str, list[dict[str, Any]]]:
    """Classify a cninfo full-text search response.

    The broken shape observed in the wild keeps every field at ``null``/0 with
    ``announcements: null``; a genuine empty window returns ``[]`` with an integer
    total, so the two are distinguishable and must not be merged.
    """
    if not isinstance(payload, dict):
        return HEALTH_BROKEN, []
    rows = payload.get("announcements")
    total = payload.get("totalAnnouncement")
    if rows is None:
        return HEALTH_BROKEN, []
    if not isinstance(rows, list) or not isinstance(total, int):
        return HEALTH_BROKEN, []
    records = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        stamp = row.get("announcementTime")
        adjunct = row.get("adjunctUrl")
        if not isinstance(stamp, (int, float)) or not isinstance(adjunct, str) or not adjunct:
            continue
        title = re.sub(r"<[^>]+>", "", str(row.get("announcementTitle") or "")).strip()
        records.append({
            "title": title,
            "published_at": _cn_iso(float(stamp) / 1000.0),
            "document_url": CNINFO_STATIC_BASE + adjunct.lstrip("/"),
            "sec_code": row.get("secCode"),
            "channel": "cninfo_fulltext",
        })
    return (HEALTH_OK if records else HEALTH_EMPTY), records


def classify_szse_announcements(payload: Any) -> tuple[str, list[dict[str, Any]]]:
    if not isinstance(payload, dict):
        return HEALTH_BROKEN, []
    count = payload.get("announceCount")
    rows = payload.get("data")
    if not isinstance(count, int) or not isinstance(rows, list):
        return HEALTH_BROKEN, []
    records = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        published = _parse_cn_datetime(str(row.get("publishTime") or ""))
        attach = row.get("attachPath")
        if published is None or not isinstance(attach, str) or not attach:
            continue
        records.append({
            "title": str(row.get("title") or "").strip(),
            "published_at": published,
            "document_url": attach if attach.startswith("http") else None,
            "attachment_path": attach,
            "sec_code": (row.get("secCode") or [None])[0],
            "channel": "szse_announcements",
            "document_blocked_reason": "szse_attachment_pdf",
        })
    if records:
        return HEALTH_OK, records
    return (HEALTH_EMPTY if count == 0 else HEALTH_BROKEN), records


def _unwrap_jsonp(text: str) -> Any | None:
    match = re.search(r"^\s*[A-Za-z_$][\w$]*\s*\((.*)\)\s*;?\s*$", text, re.S)
    body = match.group(1) if match else text
    try:
        return json.loads(body)
    except ValueError:
        return None


def classify_hkex_prefix(payload_text: str) -> tuple[str, list[dict[str, Any]]]:
    parsed = _unwrap_jsonp(payload_text)
    if not isinstance(parsed, dict):
        return HEALTH_BROKEN, []
    stocks = parsed.get("stockInfo")
    if stocks is None:
        return HEALTH_BROKEN, []
    if not isinstance(stocks, list):
        return HEALTH_BROKEN, []
    return (HEALTH_OK if stocks else HEALTH_EMPTY), [s for s in stocks if isinstance(s, dict)]


def classify_hkex_news(payload_text: str) -> tuple[str, list[dict[str, Any]]]:
    parsed = _unwrap_jsonp(payload_text)
    if not isinstance(parsed, dict) or "result" not in parsed:
        return HEALTH_BROKEN, []
    raw = parsed.get("result")
    if isinstance(raw, str):
        if not raw.strip():
            return HEALTH_EMPTY, []
        try:
            raw = json.loads(raw)
        except ValueError:
            return HEALTH_BROKEN, []
    if not isinstance(raw, list):
        return HEALTH_BROKEN, []
    records = []
    for row in raw:
        if not isinstance(row, dict):
            continue
        published = _parse_hkex_datetime(str(row.get("DATE_TIME") or ""))
        if published is None:
            continue
        records.append({
            "title": re.sub(r"<[^>]+>", " ", str(row.get("TITLE") or "")).strip(),
            "published_at": published,
            "document_url": row.get("FILE_LINK") or row.get("fileLink"),
            "channel": "hkex_news",
        })
    return (HEALTH_OK if records else HEALTH_EMPTY), records


def _parse_hkex_datetime(value: str) -> str | None:
    text = value.strip()
    for fmt in ("%d/%m/%Y %H:%M", "%d/%m/%Y"):
        try:
            parsed = datetime.datetime.strptime(text, fmt)
        except ValueError:
            continue
        return parsed.replace(tzinfo=HK_TZ).isoformat()
    return None


def classify_sec_submissions(payload: Any) -> tuple[str, list[dict[str, Any]]]:
    if not isinstance(payload, dict):
        return HEALTH_BROKEN, []
    filings = payload.get("filings")
    if not isinstance(filings, dict):
        return HEALTH_BROKEN, []
    recent = filings.get("recent")
    if not isinstance(recent, dict):
        return HEALTH_BROKEN, []
    columns = ("accessionNumber", "form", "filingDate", "acceptanceDateTime", "primaryDocument")
    if any(not isinstance(recent.get(name), list) for name in columns):
        return HEALTH_BROKEN, []
    cik = str(payload.get("cik") or "").strip()
    records = []
    length = len(recent["form"])
    for index in range(length):
        form = recent["form"][index]
        accepted = str(recent["acceptanceDateTime"][index] or "").strip()
        document = str(recent["primaryDocument"][index] or "").strip()
        accession = str(recent["accessionNumber"][index] or "").strip()
        if not form or not accepted or not document or not accession:
            continue
        published = accepted
        try:
            parsed = datetime.datetime.fromisoformat(published.replace("Z", "+00:00"))
        except ValueError:
            continue
        if parsed.tzinfo is None:
            continue
        records.append({
            "title": f"{form} ({recent['filingDate'][index]})",
            "published_at": published,
            "document_url": SEC_ARCHIVE_URL.format(
                cik_int=str(int(cik)) if cik.isdigit() else cik.lstrip("0"),
                accession=accession.replace("-", ""),
                document=document,
            ),
            "form": form,
            "channel": "sec_edgar",
        })
    return (HEALTH_OK if records else HEALTH_EMPTY), records


# ----------------------------------------------------------------------- fetching
class ChannelFetcher:
    """Session-backed fetcher with a bounded on-disk cache and honest reuse labels."""

    def __init__(
        self,
        *,
        session: Any,
        cache_dir: Path,
        max_cache_age_seconds: float = 3600.0,
        timeout: float = 30.0,
        user_agent: str | None = None,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self.session = session
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.max_cache_age_seconds = float(max_cache_age_seconds)
        self.timeout = float(timeout)
        if not math.isfinite(self.max_cache_age_seconds) or self.max_cache_age_seconds < 0:
            raise ValueError('cache TTL must be finite and non-negative')
        if not math.isfinite(self.timeout) or self.timeout <= 0:
            raise ValueError('request timeout must be finite and positive')
        self.user_agent = user_agent or os.environ.get("PIA_SEC_USER_AGENT") or DEFAULT_USER_AGENT
        self.bypass_cache = False
        self._clock = clock or (lambda: datetime.datetime.now(datetime.timezone.utc).timestamp())

    def now(self) -> float:
        """Current clock reading; overridable so cache age stays testable."""
        return self._clock()

    # -- cache ---------------------------------------------------------------
    def _cache_path(self, key: str) -> Path:
        return self.cache_dir / (sha256_bytes(key.encode('utf-8')) + '.cache.json')

    def _read_cache(self, key: str, identity: str) -> dict[str, Any] | None:
        try:
            stored = json.loads(self._cache_path(key).read_text(encoding='utf-8'))
            if not isinstance(stored, dict) or stored.get('version') != 3:
                return None
            meta = stored['meta']
            if (not isinstance(meta, dict) or meta.get('request_sha256') != identity
                    or meta.get('anonymous_policy') != ANONYMOUS_POLICY):
                return None
            encoded = json.dumps(meta, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()
            if sha256_bytes(encoded) != stored.get('meta_sha256'):
                return None
            fetched = meta.get('fetched_at')
            now = self._clock()
            if (type(fetched) not in (int, float) or not math.isfinite(fetched)
                    or not math.isfinite(now)):
                return None
            age = now - fetched
            if age < 0 or age > self.max_cache_age_seconds:
                return None
            body = base64.b64decode(stored['body_base64'], validate=True)
            if sha256_bytes(body) != meta.get('body_sha256'):
                return None
        except (FileNotFoundError, ValueError, TypeError, KeyError, UnicodeError, binascii.Error):
            return None
        # Permission/storage errors propagate; they are not an empty business result.
        return {**meta, 'body': body, 'reused': True, 'cache_age_seconds': round(age, 3)}

    def _write_cache(self, key: str, meta: dict[str, Any]) -> None:
        stored_meta = {k: v for k, v in meta.items() if k != 'body'}
        stored_meta['body_sha256'] = sha256_bytes(meta['body'])
        encoded = json.dumps(stored_meta, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()
        stored = {'version': 3, 'meta': stored_meta, 'meta_sha256': sha256_bytes(encoded),
                  'body_base64': base64.b64encode(meta['body']).decode('ascii')}
        atomic_text(self._cache_path(key), json.dumps(stored, ensure_ascii=False))

    # -- transport -----------------------------------------------------------
    def request(
        self,
        method: str,
        url: str,
        *,
        key: str,
        json_body: Any = None,
        referer: str | None = None,
        extra_headers: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        method = method.upper()
        if method not in {'GET', 'POST'}:
            raise ValueError('only GET and POST are supported')
        anonymous_policy(self.session, extra_headers)
        identity = sha256_bytes(json.dumps(
            [ANONYMOUS_POLICY, method, url, json_body, referer, extra_headers, self.user_agent],
            sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode())
        cached = None if self.bypass_cache else self._read_cache(key, identity)
        if cached is not None:
            return cached
        headers = {"User-Agent": self.user_agent}
        if referer:
            headers["Referer"] = referer
        if extra_headers:
            headers.update(extra_headers)
        allowance = remaining_seconds(self.timeout)
        if allowance <= 0:
            raise TimeoutError('evidence request deadline exhausted')
        meta: dict[str, Any] = {"url": url, "method": method, "request_sha256": identity,
                                "fetched_at": self._clock(),
                                "reused": False, "cache_age_seconds": 0.0,
                                "anonymous_policy": ANONYMOUS_POLICY}
        try:
            if method == "POST":
                headers.setdefault("Content-Type", "application/json")
                response = secure_request(self.session, 'POST', url, data=json_body, headers=headers,
                                          timeout=allowance)
            else:
                response = secure_request(self.session, 'GET', url, headers=headers, timeout=allowance)
        except Exception as exc:  # noqa: BLE001 - transport failure is reported, never hidden
            meta.update({"http_status": None, "body": b"", "transport_error":
                         f"{type(exc).__name__}: {exc}", "content_type": None})
            return meta
        body = bytes(response.content or b"")
        meta.update({
            "http_status": int(getattr(response, "status_code", 0) or 0),
            "content_type": str(getattr(response, "headers", {}).get("Content-Type", "") or ""),
            "body": body,
        })
        self._write_cache(key, meta)
        return meta

    def text(self, meta: dict[str, Any]) -> str:
        return meta.get("body", b"").decode("utf-8", "replace")

    def json_payload(self, meta: dict[str, Any]) -> Any:
        try:
            return json.loads(self.text(meta))
        except ValueError:
            return None


# ----------------------------------------------------------------------- adapters
def cninfo_fulltext(fetcher: ChannelFetcher, *, code: str, date_from: str, date_to: str
                    ) -> dict[str, Any]:
    params = (f"searchkey={quote(code)}&sdate={date_from}&edate={date_to}&isfulltext=false"
              "&sortName=nothing&sortType=desc&pageNum=1")
    url = f"{CNINFO_FULLTEXT_URL}?{params}"
    meta = fetcher.request("GET", url, key=f"cninfo_fulltext_{code}_{date_from}_{date_to}",
                           referer="https://www.cninfo.com.cn/")
    if meta.get("http_status") != 200:
        return {"channel": "cninfo_fulltext", "health": HEALTH_BROKEN, "records": [],
                "meta": meta, "error": meta.get("transport_error") or
                f"http_status={meta.get('http_status')}"}
    health, records = classify_cninfo_fulltext(fetcher.json_payload(meta))
    return {"channel": "cninfo_fulltext", "health": health, "records": records, "meta": meta}


def _split_monthly_windows(date_from: str, date_to: str) -> list[tuple[str, str]]:
    try:
        start = datetime.date.fromisoformat(date_from)
        end = datetime.date.fromisoformat(date_to)
    except ValueError:
        return [(date_from, date_to)]
    if end <= start or (end - start).days <= 28 and start.month == end.month:
        return [(date_from, date_to)]
    windows: list[tuple[str, str]] = []
    cursor = start
    while cursor <= end:
        if cursor.month == 12:
            month_end = datetime.date(cursor.year, 12, 31)
        else:
            month_end = datetime.date(cursor.year, cursor.month + 1, 1) - datetime.timedelta(days=1)
        chunk_end = min(end, month_end)
        windows.append((cursor.isoformat(), chunk_end.isoformat()))
        cursor = chunk_end + datetime.timedelta(days=1)
    return windows


def szse_announcements(fetcher: ChannelFetcher, *, code: str, date_from: str, date_to: str
                       ) -> dict[str, Any]:
    windows = _split_monthly_windows(date_from, date_to)
    merged: list[dict[str, Any]] = []
    seen_keys: set[str] = set()
    raw_records_seen = 0
    last_meta: dict[str, Any] = {}
    for w_from, w_to in windows:
        page_num = 1
        while page_num <= 10:
            body = json.dumps({"seDate": [w_from, w_to], "stock": [code],
                               "channelCode": ["listedNotice_disc"], "pageSize": 30, "pageNum": page_num})
            key_suffix = f"_p{page_num}" if page_num > 1 else ""
            meta = fetcher.request("POST", SZSE_ANNLIST_URL,
                                   key=f"szse_annlist_{code}_{w_from}_{w_to}{key_suffix}", json_body=body,
                                   referer="https://www.szse.cn/disclosure/listed/notice/index.html")
            last_meta = meta
            if meta.get("http_status") != 200:
                return {"channel": "szse_announcements", "health": HEALTH_BROKEN, "records": [],
                        "meta": meta, "error": meta.get("transport_error") or
                        f"http_status={meta.get('http_status')}"}
            payload = fetcher.json_payload(meta)
            health, records = classify_szse_announcements(payload)
            if health == HEALTH_BROKEN:
                return {"channel": "szse_announcements", "health": HEALTH_BROKEN, "records": [], "meta": meta}
            raw_records_seen += len(records)
            for row in records:
                dedup_key = str(
                    row.get("document_url")
                    or row.get("attachment_path")
                    or f"{row.get('sec_code')}|{row.get('published_at')}|{row.get('title')}"
                ).strip()
                if dedup_key and dedup_key not in seen_keys:
                    seen_keys.add(dedup_key)
                    merged.append(row)
            total_count = payload.get("announceCount") if isinstance(payload, dict) else 0
            if not records or not isinstance(total_count, int) or page_num * 30 >= total_count:
                break
            page_num += 1
    if raw_records_seen > 0 and not merged:
        return {"channel": "szse_announcements", "health": HEALTH_BROKEN, "records": [], "meta": last_meta}
    return {
        "channel": "szse_announcements",
        "health": HEALTH_OK if merged else HEALTH_EMPTY,
        "records": merged,
        "meta": last_meta,
    }


def hkex_stock_id(fetcher: ChannelFetcher, *, code: str) -> dict[str, Any]:
    url = f"{HKEX_PREFIX_URL}?callback=cb&lang=ZH&type=A&name={quote(code)}&market=SEHK"
    meta = fetcher.request("GET", url, key=f"hkex_prefix_{code}")
    if meta.get("http_status") != 200:
        return {"health": HEALTH_BROKEN, "stock_id": None, "meta": meta}
    health, stocks = classify_hkex_prefix(fetcher.text(meta))
    if health != HEALTH_OK:
        return {"health": health, "stock_id": None, "meta": meta}
    padded = f"{int(code):05d}" if code.isdigit() else code
    for stock in stocks:
        if str(stock.get("code")) == padded:
            return {"health": HEALTH_OK, "stock_id": stock.get("stockId"), "meta": meta}
    return {"health": HEALTH_EMPTY, "stock_id": None, "meta": meta}


def hkex_news(fetcher: ChannelFetcher, *, stock_id: Any, date_from: str, date_to: str
              ) -> dict[str, Any]:
    params = ("sortDir=0&sortByOptions=DateTime&category=0&market=SEHK"
              f"&stockId={stock_id}&documentType=-1&fromDate={date_from}&toDate={date_to}"
              "&title=&searchType=1&t1code=-2&t2Gcode=-2&t2code=-2&rowRange=100&lang=ZH")
    url = f"{HKEX_SEARCH_URL}?{params}"
    meta = fetcher.request("GET", url, key=f"hkex_news_{stock_id}_{date_from}_{date_to}",
                           referer="https://www1.hkexnews.hk/")
    if meta.get("http_status") != 200:
        return {"channel": "hkex_news", "health": HEALTH_BROKEN, "records": [], "meta": meta}
    health, records = classify_hkex_news(fetcher.text(meta))
    return {"channel": "hkex_news", "health": health, "records": records, "meta": meta}


def sec_ticker_cik(fetcher: ChannelFetcher, *, ticker: str) -> dict[str, Any]:
    meta = fetcher.request("GET", SEC_TICKERS_URL, key="sec_company_tickers")
    if meta.get("http_status") != 200:
        return {"health": HEALTH_BROKEN, "cik": None, "meta": meta}
    payload = fetcher.json_payload(meta)
    if not isinstance(payload, dict):
        return {"health": HEALTH_BROKEN, "cik": None, "meta": meta}
    wanted = ticker.upper()
    for row in payload.values():
        if isinstance(row, dict) and str(row.get("ticker", "")).upper() == wanted:
            return {"health": HEALTH_OK, "cik": f"{int(row['cik_str']):010d}", "meta": meta}
    return {"health": HEALTH_EMPTY, "cik": None, "meta": meta}


def sec_submissions(fetcher: ChannelFetcher, *, cik: str) -> dict[str, Any]:
    url = SEC_SUBMISSIONS_URL.format(cik=cik)
    meta = fetcher.request("GET", url, key=f"sec_submissions_{cik}")
    if meta.get("http_status") != 200:
        return {"channel": "sec_edgar", "health": HEALTH_BROKEN, "records": [], "meta": meta}
    health, records = classify_sec_submissions(fetcher.json_payload(meta))
    return {"channel": "sec_edgar", "health": health, "records": records, "meta": meta}


def fetch_document(fetcher: ChannelFetcher, *, url: str, key: str,
                   referer: str | None = None) -> dict[str, Any]:
    meta = fetcher.request("GET", url, key=key, referer=referer)
    status = meta.get("http_status")
    content_type = str(meta.get("content_type") or "")
    body = meta.get("body") or b""
    looks_like_document = bool(body) and (
        body[:5] == b"%PDF-" or "html" in content_type.lower() or "json" in content_type.lower()
        or "pdf" in content_type.lower() or "text" in content_type.lower()
    )
    health = HEALTH_OK if status == 200 and looks_like_document else HEALTH_BROKEN
    if health == HEALTH_OK and "html" in content_type.lower():
        text_head = body[:400].decode("utf-8", "replace").lower()
        if "waf" in text_head or "403 forbidden" in text_head or "request rate threshold" in text_head:
            health = HEALTH_BROKEN
    return {"health": health, "meta": meta,
            "content_sha256": sha256_bytes(body) if body else None,
            "bytes": len(body), "content_type": content_type}
