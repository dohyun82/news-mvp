"""
Purpose: 그룹웨어 게시판이 실제로 쓰는 마크업 상수(SSOT).

Why: 앱이 만든 HTML이 기존 게시물과 톤이 어긋나면 담당자가 붙여넣은 뒤 다시
손봐야 한다. 그러면 발행 화면을 만든 의미가 없다. 그룹웨어는 본사 IT가 자체
개발해 코드를 볼 수 없으므로, 값을 추측하지 않고 담당자가 그룹웨어 에디터로
직접 만든 게시물의 HTML 소스에서 그대로 가져왔다(2026-08-25 확보).

How: clipboard(생성)와 html_normalizer(정규화) 두 모듈이 이 상수만 참조한다.
그룹웨어 서식이 바뀌면 게시물 HTML 소스를 다시 떠서 이 파일만 고치면 된다.

확보한 원본 형태:
  <span style="font-size: 11pt;">본문</span>
  <span style="background-color: rgb(255, 242, 204);">강조</span>
  <hr style="width: 100%; border: 0px; height: 1px; background-color: rgb(204, 204, 204);" />
  <p style="line-height: 140%;"><span style="font-size: 10pt; color: rgb(153, 153, 153);">★ ...</span></p>
"""

from __future__ import annotations

from typing import List

# 본문 글자 크기. 그룹웨어 게시물의 모든 제목·요약이 이 크기로 감싸여 있다.
# Quill 이 다루지 않는 서식이므로 에디터가 아니라 정규화 단계에서 입힌다.
BODY_SPAN_STYLE = "font-size: 11pt;"

# 그룹웨어 에디터 툴바에 표시되는 기본 글꼴/줄간격.
# 편집·미리보기 화면을 실제 게시물과 비슷하게 보이게 하는 용도로만 쓴다.
# 게시판 기본값이라 게시물 HTML 에는 인라인 스타일이 붙지 않으므로,
# 우리가 만드는 HTML 에도 넣지 않는다.
BODY_FONT_STACK = '"Noto Sans KR", "Noto Sans", "Malgun Gothic", system-ui, sans-serif'
BODY_LINE_HEIGHT = "140%"

# ── 편집 화면 텍스트 옵션 ──────────────────────────────────────────────
# Quill 기본 size/font 포맷은 클래스 기반(ql-size-large 등)이라 정규화가
# 클래스를 지우면 서식이 사라진다. 발행 화면에서 style attributor 로 바꿔
# 등록하므로 값은 CSS 에 그대로 들어갈 수 있는 형태여야 한다.

# 글자 크기. 그룹웨어 기본은 10pt 이고 담당자는 본문을 11pt 로 쓴다.
FONT_SIZES: List[str] = ["9pt", "10pt", "11pt", "12pt", "14pt", "16pt", "18pt"]
FONT_SIZE_DEFAULT = "11pt"

# 글꼴. 그룹웨어 에디터 기본값이 Noto Sans 다.
FONT_FAMILIES: List[str] = ["Noto Sans", "맑은 고딕", "돋움", "굴림", "바탕", "Arial"]
FONT_FAMILY_DEFAULT = "Noto Sans"

# 줄간격. 그룹웨어 기본값은 140%(BODY_LINE_HEIGHT).
LINE_HEIGHTS: List[str] = ["100%", "115%", "140%", "160%", "200%"]

# 형광펜(강조) 배경색. 확보한 게시물에는 이 한 가지 색만 쓰였다.
HIGHLIGHT_PRIMARY = "#FFF2CC"  # rgb(255, 242, 204)

# 발행 화면 형광펜 팔레트. 첫 번째가 실측색이자 기본값이다.
# 글자가 비쳐 보여야 하므로 밝은 계열만 넣는다(어두운 색은 가독성을 해친다).
HIGHLIGHT_COLORS: List[str] = [
    HIGHLIGHT_PRIMARY,  # 크림 (실측)
    "#FFE699",  # 진한 노랑
    "#FFFF00",  # 형광 노랑
    "#C6E0B4",  # 연두
    "#BDD7EE",  # 하늘
    "#F8CBAD",  # 살구
    "#E4DFEC",  # 연보라
    "#FFC7CE",  # 분홍
]

# 글자색 팔레트. 두 번째 값은 안내 푸터에 실제로 쓰인 회색이다.
TEXT_COLORS: List[str] = [
    "#000000",  # 기본
    "#999999",  # 안내문 회색 (실측: rgb(153, 153, 153))
    "#C00000",  # 강조 빨강
    "#0070C0",  # 강조 파랑
    "#548235",  # 강조 녹색
]

# 카테고리 사이 구분선. 스타일 없는 <hr> 은 브라우저 기본 테두리로 보이므로
# 게시물에서 확보한 스타일을 그대로 쓴다.
DIVIDER_STYLE = (
    "width: 100%; border: 0px; height: 1px; background-color: rgb(204, 204, 204);"
)

# 안내 푸터
FOOTER_PARAGRAPH_STYLE = "line-height: 140%;"
FOOTER_SPAN_STYLE = "font-size: 10pt; color: rgb(153, 153, 153);"


__all__ = [
    "BODY_SPAN_STYLE",
    "BODY_FONT_STACK",
    "BODY_LINE_HEIGHT",
    "FONT_SIZES",
    "FONT_SIZE_DEFAULT",
    "FONT_FAMILIES",
    "FONT_FAMILY_DEFAULT",
    "LINE_HEIGHTS",
    "HIGHLIGHT_PRIMARY",
    "HIGHLIGHT_COLORS",
    "TEXT_COLORS",
    "DIVIDER_STYLE",
    "FOOTER_PARAGRAPH_STYLE",
    "FOOTER_SPAN_STYLE",
]
