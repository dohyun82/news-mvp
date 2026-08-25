"""
Purpose: 발행본 편집 내용(draft)을 파일에 보존한다.

Why: 담당자가 발행 화면에서 형광펜을 칠하고 문구를 다듬은 결과가 새로고침이나
서버 재시작으로 날아가면 처음부터 다시 해야 한다. 기사 단위가 아니라 문서 단위
데이터라 Article dataclass(models.py)에 넣을 수 없어 별도 저장소로 둔다.

How: models.InMemoryStore 와 같은 방식 — 메모리에 들고 변경 시 JSON 파일에
best-effort 로 쓴다. 저장에 실패해도 화면 동작은 막지 않는다.
경로는 PUBLISH_DRAFT_STORE_PATH 로 재정의할 수 있다(테스트용).
"""

from __future__ import annotations

import json
import logging
import os
from datetime import datetime
from pathlib import Path
from typing import Optional

logger = logging.getLogger("news.draft")

_DEFAULT_DRAFT_PATH = (
    Path(__file__).resolve().parent.parent.parent / "data" / "publish_draft.json"
)


class DraftStore:
    """발행본 편집 내용을 보존하는 단일 문서 저장소."""

    def __init__(self, persist_path: Optional[str] = None) -> None:
        self._persist_path = Path(
            persist_path or os.getenv("PUBLISH_DRAFT_STORE_PATH", str(_DEFAULT_DRAFT_PATH))
        )
        self._html: Optional[str] = None
        self._saved_at: str = ""
        self._load_from_disk()

    def _load_from_disk(self) -> None:
        """저장된 편집본을 로드한다. 파일이 없거나 손상되면 빈 상태로 시작."""
        if not self._persist_path.exists():
            return
        try:
            with open(self._persist_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            html = data.get("html")
            self._html = html if isinstance(html, str) and html.strip() else None
            self._saved_at = data.get("saved_at", "") or ""
            if self._html:
                logger.info("발행본 편집 내용 로드: %s", self._persist_path)
        except (json.JSONDecodeError, IOError, AttributeError) as e:
            logger.warning("발행본 저장 파일 로드 실패(%s) — 빈 상태로 시작", e)
            self._html = None
            self._saved_at = ""

    def _save_to_disk(self) -> None:
        """현재 편집본을 JSON 파일에 저장한다(best-effort)."""
        try:
            self._persist_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self._persist_path, "w", encoding="utf-8") as f:
                json.dump(
                    {"html": self._html or "", "saved_at": self._saved_at},
                    f,
                    ensure_ascii=False,
                    indent=2,
                )
        except IOError as e:
            logger.warning("발행본 저장 실패(%s)", e)

    def get(self) -> Optional[str]:
        """저장된 편집본을 반환한다. 없으면 None."""
        return self._html

    def get_saved_at(self) -> str:
        """마지막 저장 시각(ISO 8601). 저장된 적 없으면 빈 문자열."""
        return self._saved_at

    def save(self, html: str) -> None:
        """편집본을 저장한다. 빈 내용이면 저장 대신 삭제로 처리한다."""
        content = (html or "").strip()
        if not content:
            self.clear()
            return
        self._html = content
        self._saved_at = datetime.now().isoformat(timespec="seconds")
        self._save_to_disk()

    def clear(self) -> None:
        """편집본을 버리고 서버 생성본으로 되돌릴 수 있게 한다."""
        self._html = None
        self._saved_at = ""
        try:
            if self._persist_path.exists():
                self._persist_path.unlink()
        except IOError as e:
            logger.warning("발행본 삭제 실패(%s)", e)


# Global draft store instance
draft_store = DraftStore()

__all__ = ["DraftStore", "draft_store"]
