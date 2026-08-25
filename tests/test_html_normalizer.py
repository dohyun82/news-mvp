"""발행 에디터 HTML 정규화 테스트.

Quill 2.0이 실제로 뱉는 마크업을 입력으로 삼는다(PoC에서 브라우저로 확보한 형태):
불릿인데 <ol>, 각 <li> 앞의 <span class="ql-ui">, 평면화된 ql-indent-N.
"""

import unittest

import lxml.html

from core.categories import CLIPBOARD_FOOTER
from core.groupware_style import (
    BODY_SPAN_STYLE,
    DIVIDER_STYLE,
    FOOTER_SPAN_STYLE,
    HIGHLIGHT_PRIMARY,
)
from shared.integrations.html_normalizer import normalize_editor_html

QL_UI = '<span class="ql-ui" contenteditable="false"></span>'
# 본문 글자 크기 span 여는 태그 — 기대값을 읽기 쉽게 하려고 이름을 붙였다
BODY = f'<span style="{BODY_SPAN_STYLE}">'


def parse(html):
    return lxml.html.fragment_fromstring(html, create_parent="div")


def invalid_nesting_count(html):
    """목록의 직계 자식이 li가 아닌 경우(<ul><ul> 등)의 개수.

    cssselect 패키지를 끌어들이지 않도록 XPath 를 쓴다.
    """
    root = parse(html)
    return len(root.xpath(".//ul/ul | .//ul/ol | .//ol/ul | .//ol/ol"))


class TestEditorArtifactRemoval(unittest.TestCase):
    def test_ql_ui_marker_removed(self):
        html = f'<ol><li data-list="bullet">{QL_UI}항목</li></ol>'
        out = normalize_editor_html(html)
        self.assertNotIn("ql-ui", out)
        self.assertIn("항목", out)

    def test_all_ql_classes_removed(self):
        html = '<ol><li data-list="bullet" class="ql-indent-1">항목</li></ol>'
        out = normalize_editor_html(html)
        self.assertNotIn("ql-", out)
        self.assertNotIn("data-list", out)


class TestListRebuild(unittest.TestCase):
    def test_bullet_ol_becomes_ul(self):
        """Quill 2.0은 불릿도 <ol>로 내보낸다 — 그대로 두면 번호 목록으로 보인다."""
        html = '<ol><li data-list="bullet">항목</li></ol>'
        out = normalize_editor_html(html, footer="")
        self.assertIn("<ul>", out)
        self.assertNotIn("<ol>", out)

    def test_ordered_list_stays_ordered(self):
        html = '<ol><li data-list="ordered">1번</li></ol>'
        out = normalize_editor_html(html, footer="")
        self.assertIn("<ol>", out)

    def test_indent_becomes_real_nesting(self):
        """제목(레벨0) 아래 요약(레벨1) — 실제 클리핑 문서의 표준 구조."""
        html = (
            '<ol><li data-list="bullet">제목</li>'
            '<li data-list="bullet" class="ql-indent-1">요약</li></ol>'
        )
        out = normalize_editor_html(html, footer="")
        self.assertIn(
            f"<ul><li>{BODY}제목</span><ul><li>{BODY}요약</span></li></ul></li></ul>",
            out,
        )

    def test_returning_to_root_level(self):
        html = (
            '<ol><li data-list="bullet">A</li>'
            '<li data-list="bullet" class="ql-indent-1">A-1</li>'
            '<li data-list="bullet">B</li></ol>'
        )
        out = normalize_editor_html(html, footer="")
        self.assertIn(
            f"<ul><li>{BODY}A</span><ul><li>{BODY}A-1</span></li></ul></li>"
            f"<li>{BODY}B</span></li></ul>",
            out,
        )

    def test_skipped_indent_level_produces_valid_html(self):
        """들여쓰기 버튼을 연속으로 눌러 레벨을 건너뛰어도 <ul><ul>이 나오면 안 된다."""
        html = (
            '<ol><li data-list="bullet">A</li>'
            '<li data-list="bullet" class="ql-indent-2">깊은 들여쓰기</li></ol>'
        )
        out = normalize_editor_html(html, footer="")
        self.assertEqual(0, invalid_nesting_count(out))
        self.assertIn("깊은 들여쓰기", out)

    def test_list_item_style_survives_rebuild(self):
        """목록 재구성 과정에서 항목에 걸린 서식(줄간격 등)이 사라지면 안 된다."""
        html = (
            '<ol><li data-list="bullet" style="line-height: 160%;">항목</li></ol>'
        )
        out = normalize_editor_html(html, footer="")
        self.assertIn("line-height: 160%", out)
        self.assertIn("항목", out)

    def test_nested_list_item_style_survives_rebuild(self):
        html = (
            '<ol><li data-list="bullet">제목</li>'
            '<li data-list="bullet" class="ql-indent-1" style="line-height: 160%;">요약</li></ol>'
        )
        out = normalize_editor_html(html, footer="")
        self.assertIn("line-height: 160%", out)

    def test_already_nested_list_preserved(self):
        """에디터를 거치지 않은 서버 생성 HTML(이미 중첩)도 그대로 유지된다."""
        html = "<ul><li>제목<ul><li>요약</li></ul></li></ul>"
        out = normalize_editor_html(html, footer="")
        self.assertIn(
            f"<ul><li>{BODY}제목</span><ul><li>{BODY}요약</span></li></ul></li></ul>",
            out,
        )
        self.assertEqual(0, invalid_nesting_count(out))


class TestFormatPreservation(unittest.TestCase):
    def test_highlight_background_preserved(self):
        html = '<p><span style="background-color: rgb(255, 255, 0);">형광펜</span></p>'
        out = normalize_editor_html(html, footer="")
        self.assertIn("background-color: rgb(255, 255, 0)", out)

    def test_link_attributes_preserved(self):
        html = '<p><a href="http://x" rel="noopener noreferrer" target="_blank">링크</a></p>'
        out = normalize_editor_html(html, footer="")
        self.assertIn('href="http://x"', out)
        self.assertIn('target="_blank"', out)
        self.assertIn('rel="noopener noreferrer"', out)

    def test_bold_and_header_preserved(self):
        html = "<h3>💚 그룹사</h3><p><strong>굵게</strong></p>"
        out = normalize_editor_html(html, footer="")
        self.assertIn("<h3>💚 그룹사</h3>", out)
        self.assertIn("<strong>굵게</strong>", out)

    def test_underline_italic_strike_preserved(self):
        """툴바에 추가한 강조 서식들이 그룹웨어까지 전달돼야 한다."""
        html = "<p><u>밑줄</u><em>기울임</em><s>취소선</s></p>"
        out = normalize_editor_html(html, footer="")
        self.assertIn("<u>밑줄</u>", out)
        self.assertIn("<em>기울임</em>", out)
        self.assertIn("<s>취소선</s>", out)

    def test_font_size_family_and_line_height_preserved(self):
        """편집 화면의 글자 크기·글꼴·줄간격은 inline style 로 나가야 살아남는다.

        Quill 기본 size/font 포맷은 클래스 기반이라 정규화가 클래스를 지우면
        사라진다. 발행 화면에서 style attributor 로 바꿔 등록한 이유다.
        """
        html = (
            '<p style="line-height: 160%;">'
            '<span style="font-size: 14pt; font-family: Noto Sans;">본문</span></p>'
        )
        out = normalize_editor_html(html, footer="")
        self.assertIn("font-size: 14pt", out)
        self.assertIn("font-family", out)
        self.assertIn("line-height: 160%", out)

    def test_header_style_preserved(self):
        out = normalize_editor_html('<h3 style="line-height: 160%;">헤더</h3>', footer="")
        self.assertIn("line-height: 160%", out)

    def test_text_color_preserved(self):
        html = '<p><span style="color: rgb(192, 0, 0);">빨강</span></p>'
        out = normalize_editor_html(html, footer="")
        self.assertIn("color: rgb(192, 0, 0)", out)
        self.assertIn("빨강", out)

    def test_align_class_becomes_inline_style(self):
        html = '<p class="ql-align-center">가운데</p>'
        out = normalize_editor_html(html, footer="")
        self.assertIn("text-align: center", out)
        self.assertNotIn("ql-align", out)


class TestDividers(unittest.TestCase):
    def test_divider_before_each_header_except_first(self):
        html = "<h3>A</h3><p>a</p><h3>B</h3><p>b</p><h3>C</h3>"
        out = normalize_editor_html(html, footer="")
        self.assertEqual(2, out.count("<hr "))
        # 문서 맨 위에는 구분선이 오지 않는다
        self.assertTrue(out.startswith("<h3>A</h3>"))

    def test_divider_uses_groupware_style(self):
        """스타일 없는 <hr> 은 브라우저 기본 테두리로 보인다 — 실측값을 붙여야 한다."""
        out = normalize_editor_html("<h3>A</h3><h3>B</h3>", footer="")
        self.assertIn(f'<hr style="{DIVIDER_STYLE}">', out)

    def test_no_divider_for_single_header(self):
        out = normalize_editor_html("<h3>A</h3>", footer="")
        self.assertNotIn("<hr", out)


class TestSanitization(unittest.TestCase):
    def test_unknown_tag_is_unwrapped_keeping_text(self):
        html = "<div><table><tr><td>표 안 텍스트</td></tr></table></div>"
        out = normalize_editor_html(html, footer="")
        self.assertIn("표 안 텍스트", out)
        self.assertNotIn("<table", out)
        self.assertNotIn("<div", out)

    def test_script_content_is_not_executable_markup(self):
        html = '<p>본문</p><script>alert(1)</script>'
        out = normalize_editor_html(html, footer="")
        self.assertNotIn("<script", out)
        self.assertIn("본문", out)

    def test_disallowed_attributes_removed(self):
        html = '<p onclick="evil()" id="x" class="y">본문</p>'
        out = normalize_editor_html(html, footer="")
        self.assertNotIn("onclick", out)
        self.assertNotIn('id="x"', out)
        self.assertNotIn('class="y"', out)


class TestFooter(unittest.TestCase):
    def test_footer_appended_once(self):
        out = normalize_editor_html("<p>본문</p>")
        self.assertEqual(1, out.count(CLIPBOARD_FOOTER))

    def test_footer_uses_groupware_style(self):
        out = normalize_editor_html("<p>본문</p>")
        self.assertIn(f'<span style="{FOOTER_SPAN_STYLE}">', out)
        self.assertIn('<p style="line-height: 140%;">', out)

    def test_footer_can_be_disabled(self):
        out = normalize_editor_html("<p>본문</p>", footer="")
        self.assertNotIn(CLIPBOARD_FOOTER, out)


class TestBodyFont(unittest.TestCase):
    """그룹웨어 게시물은 제목·요약이 모두 같은 크기 span 안에 있다."""

    def test_list_item_gets_body_font(self):
        out = normalize_editor_html('<ol><li data-list="bullet">항목</li></ol>', footer="")
        self.assertIn(f"{BODY}항목</span>", out)

    def test_paragraph_gets_body_font(self):
        out = normalize_editor_html("<p>문단</p>", footer="")
        self.assertIn(f"{BODY}문단</span>", out)

    def test_header_is_not_wrapped(self):
        """카테고리 헤더는 게시물에서도 span 없이 h3 그대로다."""
        out = normalize_editor_html("<h3>💚 그룹사</h3>", footer="")
        self.assertIn("<h3>💚 그룹사</h3>", out)

    def test_highlight_survives_inside_body_font(self):
        html = (
            '<ol><li data-list="bullet">앞부분'
            f'<span style="background-color: {HIGHLIGHT_PRIMARY};">강조</span>뒷부분</li></ol>'
        )
        out = normalize_editor_html(html, footer="")
        self.assertIn(BODY, out)
        self.assertIn("background-color", out)
        self.assertIn("강조", out)
        self.assertIn("뒷부분", out)  # 강조 뒤 꼬리 텍스트가 사라지면 안 된다

    def test_not_wrapped_twice(self):
        out = normalize_editor_html("<p>문단</p>", footer="")
        self.assertEqual(1, out.count(BODY_SPAN_STYLE))

    def test_empty_item_is_not_wrapped(self):
        out = normalize_editor_html("<p></p>", footer="")
        self.assertNotIn(BODY_SPAN_STYLE, out)


class TestEdgeCases(unittest.TestCase):
    def test_empty_input_returns_footer_only(self):
        out = normalize_editor_html("")
        self.assertIn(CLIPBOARD_FOOTER, out)

    def test_none_input_does_not_raise(self):
        out = normalize_editor_html(None)
        self.assertIn(CLIPBOARD_FOOTER, out)

    def test_broken_html_is_repaired(self):
        out = normalize_editor_html('<ol><li data-list="bullet">닫히지 않음', footer="")
        self.assertIn("닫히지 않음", out)
        self.assertEqual(0, invalid_nesting_count(out))

    def test_plain_text_input(self):
        out = normalize_editor_html("그냥 텍스트", footer="")
        self.assertIn("그냥 텍스트", out)


class TestRealQuillOutput(unittest.TestCase):
    """PoC에서 브라우저로 확보한 실제 Quill 출력 형태 통합 검증."""

    QUILL_HTML = (
        "<h3>💚 그룹사</h3>"
        f'<ol><li data-list="bullet">{QL_UI}'
        '<strong><a href="http://a" rel="noopener noreferrer" target="_blank">'
        "현대백화점 기사 제목</a></strong></li>"
        f'<li data-list="bullet" class="ql-indent-1">{QL_UI}'
        '요약 앞부분<span style="background-color: rgb(255, 255, 0);">강조 구간</span>뒷부분'
        "</li></ol>"
        "<h3>🍿 유통·F&amp;B·급식</h3>"
        f'<ol><li data-list="bullet">{QL_UI}<strong>두 번째 카테고리</strong></li></ol>'
    )

    def test_full_pipeline(self):
        out = normalize_editor_html(self.QUILL_HTML)

        # 편집기 전용 마크업이 남지 않는다
        self.assertNotIn("ql-", out)
        self.assertNotIn("data-list", out)
        # 불릿이 번호 목록으로 바뀌지 않는다
        self.assertNotIn("<ol>", out)
        # 중첩 구조와 형광펜이 살아 있다
        self.assertEqual(0, invalid_nesting_count(out))
        self.assertIn("background-color: rgb(255, 255, 0)", out)
        # 카테고리 구분선은 두 번째 헤더 앞에만
        self.assertEqual(1, out.count("<hr "))
        # 본문 글자 크기가 입혀진다
        self.assertIn(BODY_SPAN_STYLE, out)
        # 링크와 푸터
        self.assertIn('href="http://a"', out)
        self.assertEqual(1, out.count(CLIPBOARD_FOOTER))

    def test_structure_matches_expected_shape(self):
        out = normalize_editor_html(self.QUILL_HTML, footer="")
        root = parse(out)
        # 제목 li 안에 요약 ul 이 중첩된다
        nested = root.xpath(".//ul/li/ul/li")
        self.assertTrue(nested, "제목 아래 요약이 중첩 목록으로 들어가야 한다")
        self.assertIn("강조 구간", nested[0].text_content())


if __name__ == "__main__":
    unittest.main()
