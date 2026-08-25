import unittest

from app import app


class TestReviewPageButtonRule(unittest.TestCase):
    def setUp(self):
        app.testing = True
        self.client = app.test_client()

    def test_news_review_page_uses_summary_independent_send_rule(self):
        """발행본 버튼은 요약 여부와 무관하게 '선택된 뉴스 유무'로만 활성화된다.

        버튼 역할이 '복사하기'에서 '발행본 만들기'로 바뀌면서 식별자가
        copyBtn → publishBtn 으로 변경됐다. 검증하는 규칙 자체는 그대로다.
        """
        response = self.client.get("/news/review")
        self.assertEqual(response.status_code, 200)

        html = response.get_data(as_text=True)
        self.assertIn(
            "publishBtn.disabled = selectedNews.length === 0;",
            html,
        )
        self.assertNotIn(
            "publishBtn.disabled = !allSummarized || selectedNews.length === 0;",
            html,
        )
        self.assertNotIn("const allSummarized =", html)

    def test_review_page_links_to_publish(self):
        html = self.client.get("/news/review").get_data(as_text=True)
        self.assertIn("발행본 만들기", html)
        self.assertIn("/news/publish", html)

    def test_legacy_review_route_redirects_to_news_review(self):
        response = self.client.get("/review", follow_redirects=False)
        self.assertEqual(response.status_code, 301)
        self.assertEqual(response.headers.get("Location"), "/news/review")


if __name__ == "__main__":
    unittest.main()
