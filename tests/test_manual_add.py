"""수동 뉴스 추가 기능 테스트."""

import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import app
from apps.news.models import SOURCE_MANUAL, SOURCE_NAVER, InMemoryStore, store
from core.categories import UNCATEGORIZED
from shared.news.article_content_extractor import ArticlePreview, _strip_sitename


class TestStripSitename(unittest.TestCase):
    """많은 매체가 <title>에 '제목 - 언론사'처럼 매체명을 덧붙인다."""

    def test_strips_trailing_sitename(self):
        self.assertEqual(
            "GS25, B2B 식음 솔루션 사업 4년새 20배 성장",
            _strip_sitename("GS25, B2B 식음 솔루션 사업 4년새 20배 성장 - 라이센스뉴스", "라이센스뉴스"),
        )

    def test_handles_various_separators(self):
        for sep in (" - ", " | ", " :: ", " — ", " · "):
            self.assertEqual("제목", _strip_sitename(f"제목{sep}매체", "매체"))

    def test_keeps_title_without_sitename(self):
        self.assertEqual("제목", _strip_sitename("제목", "매체"))

    def test_keeps_title_when_sitename_missing(self):
        self.assertEqual("제목 - 매체", _strip_sitename("제목 - 매체", ""))

    def test_does_not_strip_from_middle(self):
        self.assertEqual("A - 매체 후속", _strip_sitename("A - 매체 후속", "매체"))


class TestAddArticle(unittest.TestCase):
    def setUp(self):
        self._tmpdir = tempfile.mkdtemp()
        self.store = InMemoryStore(persist_path=os.path.join(self._tmpdir, "articles.json"))

    def tearDown(self):
        shutil.rmtree(self._tmpdir, ignore_errors=True)

    def test_adds_with_manual_source(self):
        ok = self.store.add_article({"url": "https://example.com/a", "title": "기사"})
        self.assertTrue(ok)
        article = self.store.get_article_by_url("https://example.com/a")
        self.assertEqual(SOURCE_MANUAL, article.source)
        self.assertEqual("기사", article.title)

    def test_added_article_goes_first(self):
        self.store.set_articles([{"title": "수집", "url": "https://example.com/n", "category": UNCATEGORIZED}])
        self.store.add_article({"url": "https://example.com/a", "title": "직접"})
        self.assertEqual("직접", self.store.list_articles()[0]["title"])

    def test_category_marks_article_selected(self):
        """분류를 골랐다는 건 발행 대상으로 넣겠다는 뜻이다."""
        self.store.add_article(
            {"url": "https://example.com/a", "title": "기사", "category": "그룹사"}
        )
        article = self.store.get_article_by_url("https://example.com/a")
        self.assertTrue(article.selected)
        self.assertEqual("그룹사", article.category)
        # 선택 해제하면 미분류로 돌아가야 한다
        self.assertEqual(UNCATEGORIZED, article.original_category)

    def test_without_category_is_unselected(self):
        self.store.add_article({"url": "https://example.com/a", "title": "기사"})
        article = self.store.get_article_by_url("https://example.com/a")
        self.assertFalse(article.selected)
        self.assertEqual(UNCATEGORIZED, article.category)

    def test_rejects_duplicate_url(self):
        self.store.add_article({"url": "https://example.com/a", "title": "기사"})
        self.assertFalse(self.store.add_article({"url": "https://example.com/a", "title": "같은 기사"}))
        self.assertEqual(1, len(self.store.list_articles()))

    def test_rejects_duplicate_after_url_normalization(self):
        """추적 파라미터가 붙은 같은 기사도 중복으로 본다."""
        self.store.set_articles(
            [{"title": "수집분", "url": "https://example.com/a", "category": UNCATEGORIZED}]
        )
        added = self.store.add_article(
            {"url": "https://example.com/a?utm_source=naver", "title": "같은 기사"}
        )
        self.assertFalse(added)

    def test_rejects_missing_title_or_url(self):
        self.assertFalse(self.store.add_article({"url": "https://example.com/a", "title": ""}))
        self.assertFalse(self.store.add_article({"url": "", "title": "기사"}))

    def test_survives_restart(self):
        self.store.add_article({"url": "https://example.com/a", "title": "기사"})
        reopened = InMemoryStore(persist_path=str(self.store._persist_path))
        self.assertEqual(SOURCE_MANUAL, reopened.get_article_by_url("https://example.com/a").source)


class TestManualSurvivesRecollect(unittest.TestCase):
    """재수집은 자동 수집분을 새로 받는 동작이지 수동 추가분을 지우는 동작이 아니다."""

    def setUp(self):
        self._tmpdir = tempfile.mkdtemp()
        self.store = InMemoryStore(persist_path=os.path.join(self._tmpdir, "articles.json"))
        self.store.set_articles(
            [{"title": "수집A", "url": "https://example.com/n1", "category": UNCATEGORIZED}]
        )
        self.store.add_article(
            {"url": "https://example.com/m1", "title": "직접추가", "category": "그룹사"}
        )
        self.store.set_summary("https://example.com/m1", "직접 추가한 기사 요약")

    def tearDown(self):
        shutil.rmtree(self._tmpdir, ignore_errors=True)

    def test_manual_article_kept_after_recollect(self):
        self.store.set_articles(
            [{"title": "수집B", "url": "https://example.com/n2", "category": UNCATEGORIZED}]
        )
        urls = [a["url"] for a in self.store.list_articles()]
        self.assertIn("https://example.com/m1", urls)
        self.assertIn("https://example.com/n2", urls)

    def test_collected_articles_are_replaced(self):
        self.store.set_articles(
            [{"title": "수집B", "url": "https://example.com/n2", "category": UNCATEGORIZED}]
        )
        urls = [a["url"] for a in self.store.list_articles()]
        self.assertNotIn("https://example.com/n1", urls)

    def test_clear_removes_manual_articles_too(self):
        """'초기화'는 정말 처음부터 다시 시작하는 동작이라 수동 추가분도 지운다."""
        self.store.clear()
        self.assertEqual([], self.store.list_articles())

    def test_selection_and_summary_are_kept(self):
        self.store.set_articles([])
        article = self.store.get_article_by_url("https://example.com/m1")
        self.assertTrue(article.selected)
        self.assertEqual("그룹사", article.category)
        self.assertEqual("직접 추가한 기사 요약", article.summary)

    def test_collected_duplicate_does_not_shadow_manual(self):
        """수집 결과에 같은 기사가 섞여 와도 수동 추가분(요약·선택 포함)이 남는다."""
        self.store.set_articles(
            [{"title": "같은 기사", "url": "https://example.com/m1", "category": UNCATEGORIZED}]
        )
        matches = [a for a in self.store.list_articles() if a["url"] == "https://example.com/m1"]
        self.assertEqual(1, len(matches))
        self.assertEqual(SOURCE_MANUAL, matches[0]["source"])
        self.assertEqual("직접 추가한 기사 요약", matches[0]["summary"])


class TestManualRoutes(unittest.TestCase):
    def setUp(self):
        app.testing = True
        self.client = app.test_client()
        self._tmp = tempfile.NamedTemporaryFile(suffix=".json", delete=False)
        self._tmp.close()
        store._persist_path = Path(self._tmp.name)
        # set_articles([]) 는 수동 추가분을 남기므로 격리에 쓸 수 없다
        store.clear()

    def tearDown(self):
        store.clear()
        os.unlink(self._tmp.name)

    # 미리보기
    @patch("apps.news.routes.extract_article_preview")
    def test_preview_returns_extracted_title(self, mock_preview):
        mock_preview.return_value = ArticlePreview(
            url="https://example.com/a",
            title="추출된 제목",
            pub_date="2026-08-25",
            sitename="메트로신문",
            text="본문 " * 200,
            status="ok",
        )
        res = self.client.post("/news/api/manual/preview", json={"url": "https://example.com/a"})
        self.assertEqual(200, res.status_code)
        data = res.get_json()
        self.assertEqual("추출된 제목", data["title"])
        self.assertEqual("2026-08-25", data["pub_date"])
        self.assertFalse(data["duplicate"])
        self.assertLessEqual(len(data["description"]), 200)

    @patch("apps.news.routes.extract_article_preview")
    def test_preview_reports_extraction_failure_without_error_status(self, mock_preview):
        """제목을 못 읽어도 오류가 아니다 — 직접 입력하면 된다."""
        mock_preview.return_value = ArticlePreview(url="https://example.com/a", status="blocked")
        res = self.client.post("/news/api/manual/preview", json={"url": "https://example.com/a"})
        self.assertEqual(200, res.status_code)
        self.assertEqual("blocked", res.get_json()["status"])
        self.assertEqual("", res.get_json()["title"])

    def test_preview_detects_duplicate_before_fetching(self):
        store.add_article({"url": "https://example.com/a", "title": "이미 있음"})
        with patch("apps.news.routes.extract_article_preview") as mock_preview:
            res = self.client.post(
                "/news/api/manual/preview", json={"url": "https://example.com/a"}
            )
            mock_preview.assert_not_called()  # 중복이면 굳이 받아올 필요가 없다
        self.assertTrue(res.get_json()["duplicate"])

    def test_preview_rejects_non_http_url(self):
        for bad in ("javascript:alert(1)", "ftp://example.com/a", "example.com"):
            res = self.client.post("/news/api/manual/preview", json={"url": bad})
            self.assertEqual(400, res.status_code, bad)

    def test_preview_requires_url(self):
        self.assertEqual(400, self.client.post("/news/api/manual/preview", json={}).status_code)

    # 추가
    def test_add_creates_article(self):
        res = self.client.post(
            "/news/api/manual/add",
            json={"url": "https://example.com/a", "title": "직접 추가한 기사"},
        )
        self.assertEqual(200, res.status_code)
        self.assertTrue(res.get_json()["added"])
        listed = self.client.get("/news/api/review/list").get_json()
        self.assertEqual("직접 추가한 기사", listed[0]["title"])
        self.assertEqual(SOURCE_MANUAL, listed[0]["source"])

    def test_add_with_category_is_selected(self):
        self.client.post(
            "/news/api/manual/add",
            json={"url": "https://example.com/a", "title": "기사", "category": "그룹사"},
        )
        listed = self.client.get("/news/api/review/list").get_json()
        self.assertTrue(listed[0]["selected"])

    def test_add_rejects_duplicate(self):
        payload = {"url": "https://example.com/a", "title": "기사"}
        self.client.post("/news/api/manual/add", json=payload)
        res = self.client.post("/news/api/manual/add", json=payload)
        self.assertEqual(409, res.status_code)
        self.assertEqual("duplicate", res.get_json()["reason"])

    def test_add_requires_title(self):
        res = self.client.post(
            "/news/api/manual/add", json={"url": "https://example.com/a", "title": "  "}
        )
        self.assertEqual(400, res.status_code)

    def test_add_rejects_invalid_category(self):
        res = self.client.post(
            "/news/api/manual/add",
            json={"url": "https://example.com/a", "title": "기사", "category": "없는분류"},
        )
        self.assertEqual(400, res.status_code)

    def test_add_truncates_long_description(self):
        self.client.post(
            "/news/api/manual/add",
            json={
                "url": "https://example.com/a",
                "title": "기사",
                "description": "가" * 1000,
            },
        )
        listed = self.client.get("/news/api/review/list").get_json()
        self.assertLessEqual(len(listed[0]["description"]), 200)


class TestReviewPageManualForm(unittest.TestCase):
    def setUp(self):
        app.testing = True
        self.client = app.test_client()

    def test_page_has_manual_form(self):
        html = self.client.get("/news/review").get_data(as_text=True)
        self.assertIn("+ 직접 추가", html)
        self.assertIn('id="manual-url"', html)
        self.assertIn("/news/api/manual/preview", html)

    def test_manual_buttons_stay_enabled_during_loading(self):
        """showLoading 이 모든 버튼을 끄므로 수동 추가 버튼은 제외해야 한다."""
        html = self.client.get("/news/review").get_data(as_text=True)
        self.assertIn('button:not(.settings-button):not(.manual-btn)', html)


if __name__ == "__main__":
    unittest.main()
