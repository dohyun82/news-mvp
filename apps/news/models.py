"""
Purpose: Data models and file-backed storage for the news clipping application.

Why: Define the Article data structure and persist the review workflow state so
that collected articles, selections, and summaries survive a server restart.

How: Keep state in memory for fast access and write changes to a JSON file
(best-effort). The persistence path can be overridden via ARTICLES_STORE_PATH
(useful for tests).
"""

from __future__ import annotations

import json
import logging
import os
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Dict, List, Optional

from core.categories import UNCATEGORIZED
from modules.curation import normalize_url

logger = logging.getLogger("news.store")

# 기사 출처. 자동 수집분은 재수집 때 통째로 교체되지만 수동 추가분은 살아남는다.
SOURCE_NAVER = "naver"
SOURCE_MANUAL = "manual"

# 수집/검토 상태를 보존할 JSON 파일 경로 (환경변수로 재정의 가능)
_DEFAULT_STORE_PATH = Path(__file__).resolve().parent.parent.parent / "data" / "articles.json"


@dataclass
class Article:
    """News article data model.

    Attributes:
        title: Article title
        url: Article URL (unique identifier)
        category: Category (core.categories.NEWS_CATEGORIES 중 하나 또는 미분류)
        selected: Whether the article is selected for Slack delivery
        summary: AI-generated summary
        description: Article description from Naver API
        pub_date: Publication date from Naver API
        original_category: Original category (for restoration when deselected)
        source: 수집 경로(naver/manual). 기본값이 있어 기존 저장 파일도 그대로 읽힌다.
    """
    title: str
    url: str
    category: str
    selected: bool = False
    summary: str = ""
    description: str = ""  # 네이버 API에서 제공하는 기사 요약 정보
    pub_date: str = ""  # 네이버 API에서 제공하는 발행일
    original_category: str = ""  # 원본 카테고리 (선택 해제 시 복원용)
    source: str = SOURCE_NAVER  # 수동 추가분은 재수집 때 보존한다


class InMemoryStore:
    """File-backed storage for news articles.

    상태를 메모리에 유지하되 변경 시 JSON 파일에 저장하여 서버 재시작 후에도
    수집/검토 상태가 보존되도록 한다. 저장/로드는 best-effort이며 실패해도
    메모리 동작에는 영향을 주지 않는다.
    """

    def __init__(self, persist_path: Optional[str] = None) -> None:
        self._persist_path = Path(
            persist_path or os.getenv("ARTICLES_STORE_PATH", str(_DEFAULT_STORE_PATH))
        )
        self._articles: List[Article] = []
        self._load_from_disk()

    # 영속성 헬퍼
    def _load_from_disk(self) -> None:
        """시작 시 저장된 기사 상태를 로드한다. 파일이 없거나 손상되면 빈 상태."""
        if not self._persist_path.exists():
            return
        try:
            with open(self._persist_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            self._articles = [Article(**item) for item in data]
            logger.info("기사 %d건 로드: %s", len(self._articles), self._persist_path)
        except (json.JSONDecodeError, IOError, TypeError) as e:
            logger.warning("기사 저장 파일 로드 실패(%s) — 빈 상태로 시작", e)
            self._articles = []

    def _save_to_disk(self) -> None:
        """현재 기사 상태를 JSON 파일에 저장한다(best-effort)."""
        try:
            self._persist_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self._persist_path, "w", encoding="utf-8") as f:
                json.dump([asdict(a) for a in self._articles], f, ensure_ascii=False, indent=2)
        except IOError as e:
            logger.warning("기사 저장 실패(%s)", e)

    # CRUD-ish operations
    def set_articles(self, articles: List[Dict[str, str]]) -> None:
        """자동 수집 결과로 목록을 교체한다. 수동 추가분은 보존한다.

        재수집은 자동 수집분을 새로 받아오는 동작이지, 담당자가 직접 넣은 기사를
        지우는 동작이 아니다. 수동 추가분은 선택·요약 상태까지 그대로 두고
        목록 앞쪽에 유지한다. 수집 결과에 같은 기사가 섞여 있으면 수동 추가분을
        남기고 수집분을 버린다(중복 방지).
        """
        manual = [a for a in self._articles if a.source == SOURCE_MANUAL]
        manual_urls = {normalize_url(a.url) for a in manual if a.url}

        collected = [
            Article(
                title=a.get("title", ""),
                url=a.get("url", ""),
                category=a.get("category", UNCATEGORIZED),
                description=a.get("description", ""),  # 네이버 API description 저장
                pub_date=a.get("pub_date", ""),  # 네이버 API 발행일 저장
                original_category=a.get("category", UNCATEGORIZED),  # 원본 카테고리 초기화
                source=SOURCE_NAVER,
            )
            for a in articles
            if normalize_url(a.get("url", "")) not in manual_urls
        ]
        self._articles = manual + collected
        self._save_to_disk()

    def add_article(self, article: Dict[str, str]) -> bool:
        """기사를 수동으로 추가한다. 이미 있는 URL이면 False.

        광고성 필터(is_advertorial)는 적용하지 않는다. 자동 수집의 노이즈를
        걸러내는 장치이고, 직접 넣는 기사는 담당자가 이미 판단한 것이다.
        """
        url = (article.get("url") or "").strip()
        title = (article.get("title") or "").strip()
        if not url or not title:
            return False
        if self.find_by_normalized_url(url) is not None:
            return False

        category = article.get("category") or UNCATEGORIZED
        self._articles.insert(
            0,
            Article(
                title=title,
                url=url,
                category=category,
                # 카테고리를 지정했다면 발행 대상으로 넣겠다는 뜻이다
                selected=category != UNCATEGORIZED,
                description=article.get("description", ""),
                pub_date=article.get("pub_date", ""),
                # 선택 해제 시 미분류로 되돌아가도록 자동 수집분과 동일하게 둔다
                original_category=UNCATEGORIZED,
                source=SOURCE_MANUAL,
            ),
        )
        self._save_to_disk()
        return True

    def clear(self) -> None:
        """모든 기사를 비운다(수동 추가분 포함).

        set_articles([]) 는 수동 추가분을 남기므로 '전부 지우기'에는 쓸 수 없다.
        검토 화면의 초기화처럼 정말 처음부터 다시 시작할 때 쓴다.
        """
        self._articles = []
        self._save_to_disk()

    def find_by_normalized_url(self, url: str) -> Optional[Article]:
        """정규화한 URL로 기사를 찾는다(중복 판정용).

        get_article_by_url 은 정확히 일치할 때만 찾는다. 사람이 붙여넣는 URL 은
        추적 파라미터나 www 유무가 달라지기 쉬워 정규화 비교가 필요하다.
        """
        target = normalize_url(url)
        if not target:
            return None
        for a in self._articles:
            if normalize_url(a.url) == target:
                return a
        return None

    def list_articles(self) -> List[Dict[str, str]]:
        """List all articles as dictionaries."""
        return [
            {
                "title": a.title,
                "url": a.url,
                "category": a.category,
                "selected": a.selected,
                "summary": a.summary,
                "description": a.description,
                "pub_date": a.pub_date,
                "original_category": a.original_category,
                "source": a.source,
            }
            for a in self._articles
        ]

    def delete_by_url(self, url: str) -> bool:
        """Delete an article by URL."""
        before = len(self._articles)
        self._articles = [a for a in self._articles if a.url != url]
        changed = len(self._articles) != before
        if changed:
            self._save_to_disk()
        return changed

    def set_selected(self, url: str, selected: bool) -> bool:
        """Set selection status for an article."""
        for a in self._articles:
            if a.url == url:
                a.selected = selected
                # 선택 해제 시 원본 카테고리로 복원하고 AI 요약을 리셋
                # (다시 선택하면 네이버 요약부터 시작하고 AI 요약은 재생성)
                if not selected:
                    a.category = a.original_category
                    a.summary = ""
                self._save_to_disk()
                return True
        return False

    def set_category(self, url: str, category: str) -> bool:
        """Update category for an article. original_category is preserved.

        분류한 기사를 목록 맨 앞으로 이동시켜, 검토 화면에서 가장 최근에
        분류한 기사가 해당 카테고리 영역의 맨 위에 표시되도록 한다.
        """
        for i, a in enumerate(self._articles):
            if a.url == url:
                a.category = category
                self._articles.insert(0, self._articles.pop(i))
                self._save_to_disk()
                return True
        return False

    def set_summary(self, url: str, summary: str) -> bool:
        """Set summary for an article."""
        for a in self._articles:
            if a.url == url:
                a.summary = summary
                self._save_to_disk()
                return True
        return False

    def get_selected(self) -> List[Dict[str, str]]:
        """Get all selected articles as dictionaries."""
        return [
            {
                "title": a.title,
                "url": a.url,
                "category": a.category,
                "summary": a.summary,
                "description": a.description,
                "pub_date": a.pub_date,
            }
            for a in self._articles
            if a.selected
        ]

    def get_article_by_url(self, url: str) -> Optional[Article]:
        """Get an article by URL. Returns None if not found."""
        for a in self._articles:
            if a.url == url:
                return a
        return None


# Global store instance
store = InMemoryStore()

__all__ = ["Article", "InMemoryStore", "store", "SOURCE_NAVER", "SOURCE_MANUAL"]
