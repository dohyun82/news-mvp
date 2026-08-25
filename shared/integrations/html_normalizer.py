"""
Purpose: 발행 에디터(Quill) 편집 결과를 그룹웨어 게시판이 소화하는 HTML로 정규화.

Why: Quill은 자체 문서 모델(Delta)을 써서 출력 HTML에 편집기 전용 마크업이 섞인다.
2.0부터 불릿 목록도 <ol>로 내보내고, 각 <li> 앞에 마커 렌더링용
<span class="ql-ui">를 끼우며, 중첩 목록을 평면 목록 + ql-indent-N 클래스로 표현한다.
그룹웨어에는 Quill CSS가 없으므로 이대로 붙여넣으면 글머리 기호가 번호로 바뀌고
요약 들여쓰기가 통째로 사라진다.

How: lxml로 파싱해 (1) 편집기 전용 요소 제거 (2) 평면 목록을 실제 중첩 목록으로
재구성 (3) 클래스를 inline style로 옮기고 나머지 속성/태그를 화이트리스트로 거른다.

그다음 그룹웨어 게시물과 톤을 맞추는 서식을 입힌다 — 본문 글자 크기, 카테고리
구분선, 안내 푸터. 셋 다 담당자가 편집할 대상이 아니고 Quill 이 다루지도 못하는
서식이라(divider 포맷 없음, size 포맷은 값이 제한적) 에디터가 아닌 이 단계에서
붙인다. 실제 값은 core.groupware_style 에 모아 두었다.
"""

from __future__ import annotations

import copy
import re
from typing import Dict, FrozenSet, List, Optional, Tuple

import lxml.html
from lxml.html import HtmlElement

from core.categories import CLIPBOARD_FOOTER
from core.groupware_style import (
    BODY_SPAN_STYLE,
    DIVIDER_STYLE,
    FOOTER_PARAGRAPH_STYLE,
    FOOTER_SPAN_STYLE,
)

# 그룹웨어로 내보낼 수 있는 태그. 예상 못 한 태그가 게시판에서 깨지는 것을 막는다.
ALLOWED_TAGS: FrozenSet[str] = frozenset(
    {"p", "br", "strong", "b", "em", "i", "u", "s", "a", "ul", "ol", "li", "h3", "hr", "span"}
)

# 태그별 허용 속성. 여기 없는 속성은 전부 제거된다(ql-* 클래스 포함).
ALLOWED_ATTRS: Dict[str, FrozenSet[str]] = {
    "a": frozenset({"href", "target", "rel"}),
    "span": frozenset({"style"}),
    "li": frozenset({"style"}),
    "p": frozenset({"style"}),
    "h3": frozenset({"style"}),  # 카테고리 헤더에도 크기·줄간격을 줄 수 있다
    "hr": frozenset({"style"}),
}

# 인라인 내용을 감쌀 때 건너뛸 블록 자식(중첩 목록)
_BLOCK_CHILD_TAGS = ("ul", "ol")

_INDENT_RE = re.compile(r"(?:^|\s)ql-indent-(\d+)(?:\s|$)")
_ALIGN_RE = re.compile(r"(?:^|\s)ql-align-(left|center|right|justify)(?:\s|$)")


def _indent_level(li: HtmlElement) -> int:
    """ql-indent-N 클래스에서 들여쓰기 레벨을 읽는다. 없으면 0."""
    match = _INDENT_RE.search(li.get("class") or "")
    return int(match.group(1)) if match else 0


def _list_tag(li: HtmlElement) -> str:
    """Quill은 불릿/번호를 li의 data-list 속성으로 구분한다."""
    return "ol" if li.get("data-list") == "ordered" else "ul"


def _rebuild_list(src: HtmlElement) -> Optional[HtmlElement]:
    """평면 목록(ql-indent-N)을 실제 중첩 목록으로 재구성한다.

    Quill 2.0은 불릿도 <ol>로 출력하므로 data-list를 보고 ul/ol을 다시 정한다.
    """
    items = [li for li in src if li.tag == "li"]
    if not items:
        return None

    new_root = src.makeelement(_list_tag(items[0]), {})
    stack: List[Tuple[int, HtmlElement]] = [(0, new_root)]

    for li in items:
        level = _indent_level(li)

        # 레벨이 낮아지면 스택을 되감는다
        while len(stack) > 1 and stack[-1][0] > level:
            stack.pop()

        # 레벨이 높아지면 직전 li 안에 중첩 목록을 만든다
        while stack[-1][0] < level:
            parent_level, parent_el = stack[-1]
            anchor = parent_el[-1] if len(parent_el) else None
            if anchor is None or anchor.tag != "li":
                # 레벨을 건너뛴 경우(0 → 2). ul의 자식은 li여야 하므로 빈 li로 감싼다.
                # 그러지 않으면 <ul><ul>이라는 무효 HTML이 만들어진다.
                anchor = parent_el.makeelement("li", {})
                parent_el.append(anchor)
            nested = parent_el.makeelement(_list_tag(li), {})
            anchor.append(nested)
            stack.append((parent_level + 1, nested))

        new_li = new_root.makeelement("li", {})
        # 항목에 걸린 inline style(줄간격 등)을 새 li 로 옮긴다.
        # 옮기지 않으면 목록을 재구성하는 과정에서 서식이 조용히 사라진다.
        li_style = li.get("style")
        if li_style:
            new_li.set("style", li_style)
        new_li.text = li.text
        for child in li:
            new_li.append(copy.deepcopy(child))
        stack[-1][1].append(new_li)

    return new_root


def _rebuild_all_lists(root: HtmlElement) -> None:
    """최상위 목록만 재구성한다. 중첩 목록은 부모를 복사할 때 함께 따라온다."""
    top_lists = [
        el
        for el in root.iter("ul", "ol")
        if el.getparent() is not None and el.getparent().tag != "li"
    ]
    for src in top_lists:
        rebuilt = _rebuild_list(src)
        if rebuilt is None:
            continue
        rebuilt.tail = src.tail
        src.getparent().replace(src, rebuilt)


def _clean_tree(root: HtmlElement) -> None:
    """화이트리스트 밖 태그를 벗기고, 클래스를 inline style로 옮긴 뒤 속성을 거른다."""
    for el in list(root.iter()):
        if el is root:
            continue
        if not isinstance(el.tag, str):  # 주석·처리 지시자
            el.drop_tree()
            continue

        tag = el.tag.lower()
        if tag not in ALLOWED_TAGS:
            el.drop_tag()  # 내용은 남기고 껍데기만 벗긴다
            continue

        allowed = ALLOWED_ATTRS.get(tag, frozenset())
        kept = {k: v for k, v in el.attrib.items() if k in allowed and k != "style"}

        style = (el.get("style") or "").strip().rstrip(";").strip()
        align = _ALIGN_RE.search(el.get("class") or "")
        if align and "style" in allowed:
            style = f"{style}; text-align: {align.group(1)}".strip("; ").strip()

        el.attrib.clear()
        for name, value in kept.items():
            el.set(name, value)
        if style and "style" in allowed:
            el.set("style", style)


def _wrap_inline_content(el: HtmlElement) -> None:
    """요소의 인라인 내용을 본문 글자 크기 span으로 감싼다(중첩 목록은 제외).

    그룹웨어 게시물은 제목·요약이 모두 같은 크기의 span 안에 들어 있다.
    이 서식이 없으면 붙여넣었을 때 기존 게시물과 글자 크기가 어긋난다.
    """
    inline_children = [child for child in el if child.tag not in _BLOCK_CHILD_TAGS]
    has_text = bool((el.text or "").strip())
    if not has_text and not inline_children:
        return
    # 이미 감싸져 있으면 이중으로 감싸지 않는다
    if (
        not has_text
        and len(inline_children) == 1
        and inline_children[0].tag == "span"
        and inline_children[0].get("style") == BODY_SPAN_STYLE
    ):
        return

    span = el.makeelement("span", {"style": BODY_SPAN_STYLE})
    span.text = el.text
    el.text = None
    for child in inline_children:
        el.remove(child)  # child.tail 은 child 에 붙어 함께 이동한다
        span.append(child)
    el.insert(0, span)


def _apply_body_font(root: HtmlElement) -> None:
    """목록 항목과 문단에 본문 글자 크기를 입힌다(카테고리 헤더 h3 는 제외)."""
    for el in list(root.iter("li", "p")):
        _wrap_inline_content(el)


def _insert_dividers(root: HtmlElement) -> None:
    """카테고리 헤더 앞에 구분선을 넣는다(문서 맨 위를 피해 첫 헤더는 건너뛴다).

    스타일 없는 <hr> 은 브라우저 기본 테두리로 보이므로 게시물에서 확보한
    스타일을 그대로 붙인다.
    """
    headers = list(root.iter("h3"))
    for header in headers[1:]:
        parent = header.getparent()
        if parent is None:
            continue
        divider = parent.makeelement("hr", {"style": DIVIDER_STYLE})
        parent.insert(parent.index(header), divider)


def _append_footer(root: HtmlElement, footer: str) -> None:
    """안내 푸터를 맨 끝에 붙인다."""
    if not footer:
        return
    para = root.makeelement("p", {"style": FOOTER_PARAGRAPH_STYLE})
    span = root.makeelement("span", {"style": FOOTER_SPAN_STYLE})
    span.text = footer
    para.append(span)
    root.append(para)


def _inner_html(root: HtmlElement) -> str:
    """감싸개(root) 자신은 빼고 내부만 직렬화한다."""
    parts = [root.text or ""]
    for child in root:
        parts.append(lxml.html.tostring(child, encoding="unicode"))
    return "".join(parts)


def normalize_editor_html(html: str, *, footer: str = CLIPBOARD_FOOTER) -> str:
    """에디터 편집 결과를 그룹웨어 붙여넣기용 HTML로 정규화한다.

    Args:
        html: Quill의 편집 영역 innerHTML
        footer: 맨 끝에 붙일 안내 문구. 빈 문자열이면 붙이지 않는다.

    Returns:
        정규화된 HTML 조각. 입력이 비어 있어도 예외 없이 푸터만 반환한다.
    """
    source = (html or "").strip()
    if source:
        root = lxml.html.fragment_fromstring(source, create_parent="div")
    else:
        root = lxml.html.fromstring("<div></div>")

    # 목록 마커용 내부 요소 제거. 목록 재구성보다 반드시 먼저 실행해야
    # 재구성 과정에서 <li> 안으로 복사되지 않는다.
    for marker in root.find_class("ql-ui"):
        marker.drop_tree()

    _rebuild_all_lists(root)
    _clean_tree(root)
    # 그룹웨어 서식 입히기 — 푸터는 자체 크기를 쓰므로 본문 폰트 적용 뒤에 붙인다.
    _apply_body_font(root)
    _insert_dividers(root)
    _append_footer(root, footer)
    return _inner_html(root)


__all__ = ["normalize_editor_html", "ALLOWED_TAGS", "ALLOWED_ATTRS"]
