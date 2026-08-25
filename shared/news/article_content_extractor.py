"""
Article content extraction helper for news summarization.

This module fetches article HTML by URL and extracts readable text for AI
summarization. It prefers trafilatura and falls back to a lightweight parser
to keep the flow resilient.
"""

from __future__ import annotations

import html
import logging
import re
import socket
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Optional, Tuple

try:
    import trafilatura  # type: ignore
except Exception:  # pragma: no cover - handled at runtime
    trafilatura = None

from core.config import ArticleFetchConfig


_SCRIPT_STYLE_RE = re.compile(r"<(script|style)\b[^>]*>.*?</\1>", re.IGNORECASE | re.DOTALL)
_TAG_RE = re.compile(r"<[^>]+>")
_SPACE_RE = re.compile(r"[ \t]+")
_BLANK_LINES_RE = re.compile(r"\n{3,}")
_BLOCKED_HTTP_CODES = {401, 403, 404, 410, 451}


@dataclass(frozen=True)
class ExtractResult:
    text: str
    status: str
    source: str
    error: str = ""


@dataclass(frozen=True)
class ArticlePreview:
    """수동 추가 화면에 채워 넣을 기사 정보."""

    url: str
    title: str = ""
    pub_date: str = ""
    sitename: str = ""
    text: str = ""
    status: str = "ok"
    error: str = ""


def _normalize_text(text: str, max_chars: int) -> str:
    cleaned = html.unescape(text or "")
    cleaned = cleaned.replace("\r", "\n")
    cleaned = _SPACE_RE.sub(" ", cleaned)
    cleaned = "\n".join(line.strip() for line in cleaned.split("\n"))
    cleaned = _BLANK_LINES_RE.sub("\n\n", cleaned)
    cleaned = cleaned.strip()
    if max_chars > 0 and len(cleaned) > max_chars:
        cleaned = cleaned[:max_chars].rstrip()
    return cleaned


def _fallback_extract_text(html_text: str, max_chars: int) -> str:
    stripped = _SCRIPT_STYLE_RE.sub(" ", html_text)
    stripped = _TAG_RE.sub(" ", stripped)
    return _normalize_text(stripped, max_chars)


def _is_timeout_error(exc: Exception) -> bool:
    if isinstance(exc, (TimeoutError, socket.timeout)):
        return True
    msg = str(exc).lower()
    return "timed out" in msg or "timeout" in msg


def _fetch_html(url: str, cfg) -> Tuple[str, Optional[ExtractResult]]:
    """URL에서 HTML을 받는다.

    성공하면 (html, None), 실패하면 ("", 실패 사유가 담긴 ExtractResult)를 준다.
    본문 추출과 미리보기가 같은 요청·에러 처리를 쓰도록 분리해 두었다.
    """
    try:
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": "news-mvp-bot/1.0",
                "Accept": "text/html,application/xhtml+xml",
            },
        )
        with urllib.request.urlopen(req, timeout=cfg.timeout_seconds) as resp:
            raw = resp.read()
            charset = "utf-8"
            if hasattr(resp, "headers") and resp.headers is not None:
                try:
                    charset = resp.headers.get_content_charset() or "utf-8"
                except Exception:
                    charset = "utf-8"
        return raw.decode(charset, errors="ignore"), None
    except urllib.error.HTTPError as exc:
        status = "blocked" if exc.code in _BLOCKED_HTTP_CODES else "parse_failed"
        return "", ExtractResult(text="", status=status, source="fallback", error=f"HTTPError {exc.code}")
    except urllib.error.URLError as exc:
        reason = str(exc.reason) if getattr(exc, "reason", None) is not None else str(exc)
        if _is_timeout_error(exc):
            return "", ExtractResult(text="", status="timeout", source="fallback", error=reason[:200])
        return "", ExtractResult(text="", status="parse_failed", source="fallback", error=reason[:200])
    except Exception as exc:
        status = "timeout" if _is_timeout_error(exc) else "parse_failed"
        return "", ExtractResult(
            text="",
            status=status,
            source="fallback",
            error=f"{type(exc).__name__}: {str(exc)[:200]}",
        )


def extract_article_content(url: str) -> ExtractResult:
    """Fetch and extract article text from URL.

    Returns ExtractResult with status:
    - ok
    - timeout
    - blocked
    - parse_failed
    - empty
    """
    cfg = ArticleFetchConfig()
    if not cfg.enabled:
        return ExtractResult(text="", status="parse_failed", source="fallback", error="article fetch disabled")

    logger = logging.getLogger("news.extractor")

    html_text, failure = _fetch_html(url, cfg)
    if failure is not None:
        return failure

    if not html_text.strip():
        return ExtractResult(text="", status="empty", source="fallback", error="empty html response")

    if trafilatura is not None:
        try:
            extracted = trafilatura.extract(
                html_text,
                include_comments=False,
                include_tables=False,
                favor_precision=True,
                deduplicate=True,
            )
            normalized = _normalize_text(extracted or "", cfg.text_max_chars)
            if normalized:
                return ExtractResult(text=normalized, status="ok", source="trafilatura")
        except Exception as exc:
            logger.warning("trafilatura extract failed for %s: %s", url, exc)

    fallback = _fallback_extract_text(html_text, cfg.text_max_chars)
    if fallback:
        return ExtractResult(text=fallback, status="ok", source="fallback")
    return ExtractResult(text="", status="empty", source="fallback", error="no readable text extracted")


_TITLE_SEPARATORS = (" - ", " | ", " :: ", " — ", " · ")


def _strip_sitename(title: str, sitename: str) -> str:
    """제목 끝에 붙는 언론사명을 떼어낸다.

    많은 매체가 <title>에 '기사 제목 - 언론사'처럼 매체명을 덧붙인다.
    그대로 두면 클리핑 목록에 언론사명이 반복해서 노출된다.
    """
    cleaned = (title or "").strip()
    site = (sitename or "").strip()
    if not cleaned or not site:
        return cleaned
    for separator in _TITLE_SEPARATORS:
        suffix = f"{separator}{site}"
        if cleaned.endswith(suffix):
            return cleaned[: -len(suffix)].strip()
    return cleaned


def extract_article_preview(url: str) -> ArticlePreview:
    """수동 추가용: 한 번의 요청으로 제목·발행일·본문을 함께 확보한다.

    제목을 못 얻어도 실패로 보지 않는다(status="no_title"). 담당자가 직접
    입력하면 되기 때문이다. 요청 자체가 막힌 경우에만 실패 상태를 돌려준다.
    """
    cfg = ArticleFetchConfig()
    if not cfg.enabled:
        return ArticlePreview(url=url, status="parse_failed", error="article fetch disabled")

    logger = logging.getLogger("news.extractor")

    html_text, failure = _fetch_html(url, cfg)
    if failure is not None:
        return ArticlePreview(url=url, status=failure.status, error=failure.error)
    if not html_text.strip():
        return ArticlePreview(url=url, status="empty", error="empty html response")

    title = ""
    pub_date = ""
    sitename = ""
    text = ""

    if trafilatura is not None:
        try:
            metadata = trafilatura.extract_metadata(html_text)
            if metadata is not None:
                sitename = (metadata.sitename or "").strip()
                title = _strip_sitename(metadata.title or "", sitename)
                pub_date = (metadata.date or "").strip()
        except Exception as exc:
            logger.warning("trafilatura metadata failed for %s: %s", url, exc)

        try:
            extracted = trafilatura.extract(
                html_text,
                include_comments=False,
                include_tables=False,
                favor_precision=True,
                deduplicate=True,
            )
            text = _normalize_text(extracted or "", cfg.text_max_chars)
        except Exception as exc:
            logger.warning("trafilatura extract failed for %s: %s", url, exc)

    if not text:
        text = _fallback_extract_text(html_text, cfg.text_max_chars)

    return ArticlePreview(
        url=url,
        title=title,
        pub_date=pub_date,
        sitename=sitename,
        text=text,
        status="ok" if title else "no_title",
    )
