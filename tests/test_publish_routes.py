"""발행본 편집 화면과 API 테스트."""

import json
import os
import re
import shutil
import tempfile
import unittest
from pathlib import Path

from app import app
from apps.news.draft_store import DraftStore, draft_store
from apps.news.models import store
from core.categories import CLIPBOARD_FOOTER
from core.groupware_style import (
    BODY_FONT_STACK,
    FONT_SIZE_DEFAULT,
    HIGHLIGHT_PRIMARY,
)


class TestDraftStore(unittest.TestCase):
    """편집본 저장소 단위 검증."""

    def setUp(self):
        self._tmpdir = tempfile.mkdtemp()
        self.draft = DraftStore(persist_path=os.path.join(self._tmpdir, "draft.json"))

    def tearDown(self):
        shutil.rmtree(self._tmpdir, ignore_errors=True)

    def test_empty_by_default(self):
        self.assertIsNone(self.draft.get())
        self.assertEqual("", self.draft.get_saved_at())

    def test_save_and_get(self):
        self.draft.save("<p>편집본</p>")
        self.assertEqual("<p>편집본</p>", self.draft.get())
        self.assertTrue(self.draft.get_saved_at())

    def test_save_survives_restart(self):
        self.draft.save("<p>편집본</p>")
        reopened = DraftStore(persist_path=str(self.draft._persist_path))
        self.assertEqual("<p>편집본</p>", reopened.get())

    def test_clear_removes_file(self):
        self.draft.save("<p>편집본</p>")
        self.draft.clear()
        self.assertIsNone(self.draft.get())
        self.assertFalse(Path(self.draft._persist_path).exists())

    def test_saving_blank_clears_instead(self):
        self.draft.save("<p>편집본</p>")
        self.draft.save("   ")
        self.assertIsNone(self.draft.get())

    def test_corrupted_file_starts_empty(self):
        path = Path(self._tmpdir) / "broken.json"
        path.write_text("{ not json", encoding="utf-8")
        self.assertIsNone(DraftStore(persist_path=str(path)).get())


class TestPublishRoutes(unittest.TestCase):
    def setUp(self):
        app.testing = True
        self.client = app.test_client()

        # 영속성 파일을 임시 경로로 격리 (실제 data/*.json 오염 방지)
        self._tmp_articles = tempfile.NamedTemporaryFile(suffix=".json", delete=False)
        self._tmp_articles.close()
        store._persist_path = Path(self._tmp_articles.name)
        store.set_articles(
            [
                {
                    "title": "기사 A",
                    "url": "https://example.com/a",
                    "category": "그룹사",
                    "description": "설명 A",
                }
            ]
        )
        store.set_selected("https://example.com/a", True)
        store.set_summary("https://example.com/a", "요약 첫 줄\n요약 둘째 줄")

        self._tmp_draft = tempfile.NamedTemporaryFile(suffix=".json", delete=False)
        self._tmp_draft.close()
        os.unlink(self._tmp_draft.name)  # 미존재 상태로 시작
        draft_store._persist_path = Path(self._tmp_draft.name)
        draft_store.clear()

    def tearDown(self):
        store.set_articles([])
        draft_store.clear()
        os.unlink(self._tmp_articles.name)

    def fetch_initial_html(self):
        """페이지에 주입된 INITIAL_HTML 값을 디코드해서 돌려준다.

        Jinja의 |tojson 은 한글을 \\uXXXX 로 이스케이프하므로(Flask 기본
        ensure_ascii=True) 페이지 원문에서 한글을 그대로 찾으면 안 된다.
        브라우저의 JS 파서와 같은 방식으로 디코드해서 실제 주입값을 검증한다.
        """
        page = self.client.get("/news/publish").get_data(as_text=True)
        match = re.search(r"const INITIAL_HTML = (.*);", page)
        self.assertIsNotNone(match, "INITIAL_HTML 주입을 찾을 수 없다")
        return json.loads(match.group(1))

    # 페이지
    def test_page_renders(self):
        res = self.client.get("/news/publish")
        self.assertEqual(200, res.status_code)
        html = res.get_data(as_text=True)
        self.assertIn('id="editor"', html)
        self.assertIn("/static/vendor/quill/quill.js", html)
        self.assertIn("기사 A", self.fetch_initial_html())

    def test_summary_stays_in_one_item(self):
        """요약이 여러 줄이어도 항목(불릿) 하나에 이어 담는다.

        그룹웨어 게시물이 그렇게 되어 있다 — 줄마다 불릿을 새로 만들면
        기존 게시물과 모양이 달라진다.
        """
        self.assertIn("<li>요약 첫 줄 요약 둘째 줄</li>", self.fetch_initial_html())

    def test_initial_html_has_no_footer(self):
        """푸터는 정규화 단계에서 붙는다 — 에디터에 넣으면 실수로 지울 수 있다."""
        self.assertNotIn(CLIPBOARD_FOOTER, self.fetch_initial_html())

    def test_page_injects_color_palettes(self):
        """형광펜 팔레트의 첫 색은 게시물에서 확보한 실측값이어야 한다."""
        html = self.client.get("/news/publish").get_data(as_text=True)
        self.assertIn(HIGHLIGHT_PRIMARY, html)
        self.assertIn("const HIGHLIGHT_COLORS", html)
        self.assertIn("const TEXT_COLORS", html)

    def test_page_injects_text_options(self):
        """글자 크기·글꼴·줄간격 옵션이 서버 상수에서 주입된다."""
        html = self.client.get("/news/publish").get_data(as_text=True)
        self.assertIn("const FONT_SIZES", html)
        self.assertIn("const FONT_FAMILIES", html)
        self.assertIn("const LINE_HEIGHTS", html)
        self.assertIn(FONT_SIZE_DEFAULT, html)

    def test_page_matches_groupware_font(self):
        """편집·미리보기를 그룹웨어 기본 글꼴/줄간격에 맞춘다(화면 표시용)."""
        html = self.client.get("/news/publish").get_data(as_text=True)
        self.assertIn(BODY_FONT_STACK, html)
        self.assertIn("line-height: 140%", html)

    def test_font_stack_is_not_html_escaped(self):
        """CSS 안의 따옴표가 &quot; 로 escape 되면 글꼴 지정이 깨진다."""
        html = self.client.get("/news/publish").get_data(as_text=True)
        self.assertNotIn("&quot;Noto Sans", html)

    def test_empty_notice_when_nothing_selected(self):
        store.set_selected("https://example.com/a", False)
        html = self.client.get("/news/publish").get_data(as_text=True)
        self.assertIn("선택된 뉴스가 없습니다", html)

    # 정규화
    def test_normalize_converts_quill_output(self):
        quill_html = (
            '<ol><li data-list="bullet">'
            '<span class="ql-ui" contenteditable="false"></span>항목</li></ol>'
        )
        res = self.client.post("/news/api/publish/normalize", json={"html": quill_html})
        self.assertEqual(200, res.status_code)
        out = res.get_json()["html"]
        self.assertNotIn("ql-", out)
        self.assertIn("<ul>", out)
        self.assertNotIn("<ol>", out)

    def test_normalize_appends_footer(self):
        res = self.client.post("/news/api/publish/normalize", json={"html": "<p>본문</p>"})
        self.assertIn(CLIPBOARD_FOOTER, res.get_json()["html"])

    def test_normalize_rejects_missing_html(self):
        res = self.client.post("/news/api/publish/normalize", json={})
        self.assertEqual(400, res.status_code)

    def test_normalize_accepts_empty_string(self):
        res = self.client.post("/news/api/publish/normalize", json={"html": ""})
        self.assertEqual(200, res.status_code)

    # 저장 / 초기화
    def test_save_then_page_shows_draft(self):
        res = self.client.post(
            "/news/api/publish/save", json={"html": "<p>손으로 고친 발행본</p>"}
        )
        self.assertEqual(200, res.status_code)
        self.assertTrue(res.get_json()["saved"])
        self.assertIn("손으로 고친 발행본", self.fetch_initial_html())

    def test_draft_is_not_overwritten_by_new_selection(self):
        """검토 화면에서 기사를 바꿔도 편집본은 그대로 유지된다."""
        self.client.post("/news/api/publish/save", json={"html": "<p>편집본 유지</p>"})
        store.set_selected("https://example.com/a", False)
        self.assertIn("편집본 유지", self.fetch_initial_html())

    def test_reset_discards_draft(self):
        self.client.post("/news/api/publish/save", json={"html": "<p>버려질 편집본</p>"})
        res = self.client.post("/news/api/publish/reset")
        self.assertEqual(200, res.status_code)
        self.assertNotIn("버려질 편집본", res.get_json()["html"])
        self.assertIn("기사 A", res.get_json()["html"])

        self.assertNotIn("버려질 편집본", self.fetch_initial_html())

    def test_save_rejects_missing_html(self):
        res = self.client.post("/news/api/publish/save", json={})
        self.assertEqual(400, res.status_code)


if __name__ == "__main__":
    unittest.main()
