"""
Purpose: 선택된 뉴스를 그룹웨어 게시판에 복붙할 수 있는 텍스트/HTML로 포맷.

Why: 슬랙/팀즈 발송 대신, 검토 완료된 뉴스를 카테고리별로 정리해 복사한다.

How: core.categories의 순서대로 그룹화하고, 카테고리 헤더(이모지+이름) +
제목(HTML은 굵은 링크) + 요약(하위 들여쓰기)을 plain/HTML 두 형태로 생성한다.

푸터는 include_footer로 제어한다. 발행 에디터에 주입할 때는 제외하고
html_normalizer가 복사 직전에 다시 붙인다 — 담당자가 편집 중 실수로 지우는 것을
막기 위해서다. 카테고리 구분선(hr)과 본문 글자 크기도 같은 이유로 여기가 아닌
정규화 단계에서 넣는다(Quill이 두 서식을 다루지 못해 주입해도 버려진다).
"""

from __future__ import annotations

import html as html_lib
from typing import Dict, List

from core.categories import (
    NEWS_CATEGORIES,
    CATEGORY_ICONS,
    UNCATEGORIZED,
    CLIPBOARD_FOOTER,
)


def _group_by_category(articles: List[Dict[str, str]]) -> Dict[str, List[Dict[str, str]]]:
    grouped: Dict[str, List[Dict[str, str]]] = {}
    for a in articles:
        cat = a.get("category", UNCATEGORIZED)
        grouped.setdefault(cat, []).append(a)
    return grouped


def _ordered_categories(grouped: Dict[str, List]) -> List[str]:
    """정의된 카테고리 순서대로(비어있지 않은 것만). 미분류는 맨 끝."""
    cats = [c for c in NEWS_CATEGORIES if grouped.get(c)]
    if grouped.get(UNCATEGORIZED):
        cats.append(UNCATEGORIZED)
    return cats


def _summary_text(article: Dict[str, str]) -> str:
    """기사 요약을 한 문단으로 정리한다(줄바꿈은 공백으로).

    AI 요약이 여러 줄로 와도 그룹웨어 게시물은 요약 하나를 항목(불릿) 하나에
    이어서 담는다. 줄마다 불릿을 새로 만들면 기존 게시물과 모양이 달라진다.
    """
    detail = (article.get("summary") or article.get("description") or "").strip()
    if not detail:
        return ""
    return " ".join(line.strip() for line in detail.splitlines() if line.strip())


def format_clipboard_text(articles: List[Dict[str, str]]) -> str:
    """그룹웨어 게시판 복붙용 일반 텍스트 (이모지 헤더 + 제목/URL/요약)."""
    if not articles:
        return "선택된 기사가 없습니다."

    grouped = _group_by_category(articles)
    lines: List[str] = []
    for cat in _ordered_categories(grouped):
        icon = CATEGORY_ICONS.get(cat, "")
        lines.append(f"{icon} {cat}".strip())
        for art in grouped[cat]:
            title = (art.get("title") or "").strip()
            url = (art.get("url") or "").strip()
            lines.append(f"• {title}")
            if url:
                lines.append(f"  {url}")
            detail = _summary_text(art)
            if detail:
                lines.append(f"  ○ {detail}")
        lines.append("")
    lines.append(CLIPBOARD_FOOTER)
    return "\n".join(lines).strip()


def format_clipboard_html(
    articles: List[Dict[str, str]], *, include_footer: bool = True
) -> str:
    """리치텍스트 에디터(그룹웨어)용 HTML. 제목=굵은 링크, 요약=하위 목록.

    Args:
        articles: 선택된 기사 목록
        include_footer: 안내 푸터 포함 여부. 발행 에디터에 주입할 때는 False로
            두고 html_normalizer가 복사 직전에 붙인다(모듈 docstring 참고).
    """
    if not articles:
        return "<p>선택된 기사가 없습니다.</p>"

    grouped = _group_by_category(articles)
    parts: List[str] = []
    for cat in _ordered_categories(grouped):
        icon = CATEGORY_ICONS.get(cat, "")
        header = html_lib.escape(f"{icon} {cat}".strip())
        parts.append(f"<h3>{header}</h3>")
        parts.append("<ul>")
        for art in grouped[cat]:
            title = html_lib.escape((art.get("title") or "").strip())
            url = (art.get("url") or "").strip()
            if url and title:
                item = f'<a href="{html_lib.escape(url, quote=True)}"><strong>{title}</strong></a>'
            else:
                item = f"<strong>{title}</strong>" if title else html_lib.escape(url)
            detail = _summary_text(art)
            if detail:
                item += f"<ul><li>{html_lib.escape(detail)}</li></ul>"
            parts.append(f"<li>{item}</li>")
        parts.append("</ul>")
    if include_footer:
        parts.append(f'<p style="color: #888888;">{html_lib.escape(CLIPBOARD_FOOTER)}</p>')
    return "\n".join(parts)


__all__ = ["format_clipboard_text", "format_clipboard_html"]
