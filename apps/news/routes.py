"""
Purpose: Routes for news clipping application.

Why: Centralize all news-related routes in the news Blueprint.

How: Define routes with /news prefix and handle all news clipping operations.
"""

from __future__ import annotations

import logging
from flask import jsonify, render_template, request

from . import news_bp
from core.categories import (
    is_valid_category,
    categories_with_meta,
    NEWS_CATEGORIES,
    UNCATEGORIZED,
)
from core.groupware_style import (
    BODY_FONT_STACK,
    BODY_LINE_HEIGHT,
    FONT_FAMILIES,
    FONT_FAMILY_DEFAULT,
    FONT_SIZE_DEFAULT,
    FONT_SIZES,
    HIGHLIGHT_COLORS,
    LINE_HEIGHTS,
    TEXT_COLORS,
)
from .draft_store import draft_store
from .models import store
from .services import collect_news, get_keyword_settings, save_keyword_settings
from shared.ai.openai_client import get_summary_from_openai
from shared.integrations.clipboard import format_clipboard_text, format_clipboard_html
from shared.integrations.html_normalizer import normalize_editor_html
from shared.news.article_content_extractor import (
    extract_article_content,
    extract_article_preview,
)


# News collection API
@news_bp.route('/api/collect', methods=['POST'])
def collect_news_route():
    """뉴스 수집 API.
    
    keyword_store에서 키워드 설정을 읽어와 뉴스를 수집합니다.
    """
    articles = collect_news()
    store.set_articles(articles)
    return jsonify({"count": len(articles)})


@news_bp.route('/api/summarize', methods=['POST'])
def summarize_news_route():
    """뉴스 요약 API."""
    data = request.get_json(silent=True) or {}
    url = data.get("url")
    if not url:
        return jsonify({"error": "url is required"}), 400
    
    # store에서 기사 정보 가져오기 (제목을 함께 전달하기 위해)
    article = store.get_article_by_url(url)
    title = article.title if article else None
    description = (article.description or "").strip() if article else ""

    extract_result = extract_article_content(url)
    article_text = extract_result.text if extract_result.status == "ok" else ""
    input_source = "article_text" if article_text else ("description" if description else "title")
    
    # OpenAI API 호출 (본문 우선, 실패 시 description으로 fallback)
    summary = get_summary_from_openai(
        url,
        title=title,
        description=description or None,
        article_text=article_text or None,
    )

    summary_error = ""
    if "요약 실패 (" in summary:
        summary_error = summary
        if description:
            summary = description
            input_source = "description"
        else:
            summary = ""
            input_source = "none" if not title else "title"

    store.set_summary(url, summary)
    return jsonify(
        {
            "url": url,
            "summary": summary,
            "input_source": input_source,
            "extract_status": extract_result.status,
            "extract_source": extract_result.source,
            "summary_error": summary_error,
        }
    )


@news_bp.route('/api/clipboard', methods=['GET'])
def clipboard_route():
    """선택된 뉴스를 그룹웨어 게시판 복붙용 텍스트/HTML로 반환.

    발행 화면(/news/publish)을 거치지 않는 기존 복사 경로를 위해 유지한다.
    """
    selected = store.get_selected()
    return jsonify({
        "plain": format_clipboard_text(selected),
        "html": format_clipboard_html(selected),
        "count": len(selected),
    })


# 발행본 편집 APIs
def _build_publish_html() -> str:
    """발행 화면에 채울 HTML.

    저장된 편집본이 있으면 그것을 우선한다. 검토 화면에서 기사를 더 선택하거나
    요약을 다시 돌려도 편집본은 자동 갱신되지 않는다 — 담당자의 편집 내용을
    말없이 덮어쓰지 않기 위해서다. 갱신하려면 '원본으로 초기화'를 눌러야 한다.

    푸터는 여기서 빼고 normalize 단계에서 붙인다. 담당자가 편집 중 실수로
    지우는 것을 막기 위해서다.
    """
    draft = draft_store.get()
    if draft:
        return draft
    return format_clipboard_html(store.get_selected(), include_footer=False)


@news_bp.route('/api/publish/normalize', methods=['POST'])
def publish_normalize_route():
    """편집 결과를 그룹웨어 붙여넣기용 HTML로 정규화한다.

    text/plain은 반환하지 않는다. 복사는 화면에서 출력 영역을 선택하고 사용자가
    Ctrl+C를 누르는 방식이라 브라우저가 plain을 함께 만들어 준다. 서버가 따로
    만들면 실제 복사되는 내용과 어긋날 수 있다.
    """
    data = request.get_json(silent=True) or {}
    html = data.get("html")
    if not isinstance(html, str):
        return jsonify({"error": "html is required"}), 400
    return jsonify({"html": normalize_editor_html(html)})


@news_bp.route('/api/publish/save', methods=['POST'])
def publish_save_route():
    """편집본을 저장해 새로고침·재시작 후에도 이어서 작업할 수 있게 한다."""
    data = request.get_json(silent=True) or {}
    html = data.get("html")
    if not isinstance(html, str):
        return jsonify({"error": "html is required"}), 400
    draft_store.save(html)
    return jsonify({"saved": True, "saved_at": draft_store.get_saved_at()})


@news_bp.route('/api/publish/reset', methods=['POST'])
def publish_reset_route():
    """편집본을 버리고 서버 생성본으로 되돌린다(편집을 망쳤을 때의 복구 경로)."""
    draft_store.clear()
    return jsonify({"html": _build_publish_html()})


# 수동 추가 APIs
_MANUAL_DESCRIPTION_MAX = 200


def _validate_manual_url(url: str):
    """수동 추가 URL 검증. 문제가 없으면 None, 있으면 (응답, 상태코드)."""
    if not url:
        return jsonify({"error": "url is required"}), 400
    if not url.startswith(("http://", "https://")):
        return jsonify({"error": "http/https 주소만 추가할 수 있습니다."}), 400
    return None


@news_bp.route('/api/manual/preview', methods=['POST'])
def manual_preview_route():
    """URL에서 제목·발행일을 미리 뽑아 추가 폼에 채워준다.

    담당자가 손에 쥔 것은 대개 URL 하나뿐이다. 제목을 직접 옮겨 적게 하면
    오타가 나고 원문 표기와 어긋난다. 추출에 실패해도 오류로 보지 않고
    제목을 직접 입력할 수 있게 status만 알려준다.
    """
    data = request.get_json(silent=True) or {}
    url = (data.get("url") or "").strip()
    invalid = _validate_manual_url(url)
    if invalid:
        return invalid

    existing = store.find_by_normalized_url(url)
    if existing is not None:
        return jsonify({
            "duplicate": True,
            "status": "duplicate",
            "title": existing.title,
            "url": existing.url,
            "pub_date": existing.pub_date,
            "sitename": "",
            "description": "",
        })

    preview = extract_article_preview(url)
    return jsonify({
        "duplicate": False,
        "status": preview.status,
        "title": preview.title,
        "url": url,
        "pub_date": preview.pub_date,
        "sitename": preview.sitename,
        # 요약 실행 전까지 목록에 보여줄 임시 설명
        "description": preview.text[:_MANUAL_DESCRIPTION_MAX],
        "error": preview.error,
    })


@news_bp.route('/api/manual/add', methods=['POST'])
def manual_add_route():
    """기사를 수동으로 추가한다.

    카테고리를 지정하면 발행 대상(선택됨)으로, 비우면 미분류로 들어간다.
    """
    data = request.get_json(silent=True) or {}
    url = (data.get("url") or "").strip()
    title = (data.get("title") or "").strip()
    category = (data.get("category") or "").strip() or UNCATEGORIZED

    invalid = _validate_manual_url(url)
    if invalid:
        return invalid
    if not title:
        return jsonify({"error": "제목을 입력해주세요."}), 400
    if not is_valid_category(category):
        return jsonify({"error": f"invalid category: {category}"}), 400

    added = store.add_article({
        "url": url,
        "title": title,
        "category": category,
        "description": (data.get("description") or "")[:_MANUAL_DESCRIPTION_MAX],
        "pub_date": (data.get("pub_date") or "").strip(),
    })
    if not added:
        return jsonify({"added": False, "reason": "duplicate"}), 409
    return jsonify({"added": True})


# Review workflow APIs
@news_bp.route('/api/review/list', methods=['GET'])
def review_list_route():
    """뉴스 목록 조회 API."""
    return jsonify(store.list_articles())


@news_bp.route('/api/review/delete', methods=['POST'])
def review_delete_route():
    """뉴스 삭제 API."""
    data = request.get_json(silent=True) or {}
    url = data.get("url")
    if not url:
        return jsonify({"error": "url is required"}), 400
    ok = store.delete_by_url(url)
    return jsonify({"deleted": ok})


@news_bp.route('/api/review/select', methods=['POST'])
def review_select_route():
    """뉴스 선택/해제 API."""
    data = request.get_json(silent=True) or {}
    url = data.get("url")
    selected = bool(data.get("selected", True))
    if not url:
        return jsonify({"error": "url is required"}), 400
    ok = store.set_selected(url, selected)
    return jsonify({"updated": ok})


@news_bp.route('/api/review/category', methods=['POST'])
def review_category_route():
    """뉴스 카테고리 변경 API."""
    try:
        data = request.get_json(silent=True) or {}
        url = data.get("url")
        category = data.get("category")
        
        if not url:
            return jsonify({"error": "url is required"}), 400
        if not category:
            return jsonify({"error": "category is required"}), 400
        
        # 유효한 카테고리인지 확인
        if not is_valid_category(category):
            return jsonify({"error": f"invalid category: {category}"}), 400
        
        # Article 존재 여부 확인
        article = store.get_article_by_url(url)
        if not article:
            return jsonify({"error": "article not found"}), 404
        
        ok = store.set_category(url, category)
        if not ok:
            return jsonify({"error": "failed to update category"}), 500
        
        return jsonify({"updated": ok})
    except Exception as e:
        logging.getLogger("errors").exception("Error in review_category: %s", e)
        return jsonify({"error": {"type": e.__class__.__name__, "message": str(e)}}), 500


# Settings APIs
@news_bp.route('/api/settings/initial-values', methods=['GET'])
def settings_initial_values_route():
    """keyword_store에서 초기값을 읽어서 반환합니다.
    
    로컬 스토리지에 값이 없을 때만 사용됩니다.
    """
    settings = get_keyword_settings()
    return jsonify({
        "keywords": settings["keywords"],
        "max_articles": settings["max_articles"],
        "max_age_hours": settings["max_age_hours"],
    })


@news_bp.route('/api/settings/save', methods=['POST'])
def settings_save_route():
    """사용자 설정을 keyword_store에 저장합니다.
    
    요청 본문:
    - keywords: 쉼표로 구분된 키워드 문자열
    - max_articles: 최대 수집 뉴스 개수 (정수)
    - max_age_hours: 최대 기사 나이 (시간, 정수, 0 이상)
    """
    try:
        data = request.get_json(silent=True) or {}
        keywords = data.get("keywords")
        max_articles = data.get("max_articles")
        max_age_hours = data.get("max_age_hours")
        
        # 검증
        if keywords is not None:
            if not isinstance(keywords, str):
                return jsonify({"error": "keywords must be a string"}), 400
        
        if max_articles is not None:
            try:
                max_articles = int(max_articles)
                if max_articles <= 0:
                    return jsonify({"error": "max_articles must be a positive integer"}), 400
            except (ValueError, TypeError):
                return jsonify({"error": "max_articles must be an integer"}), 400
        
        # 카테고리 분류는 검토 화면에서 수동으로 하므로 설정에서 관리하지 않는다.
        
        if max_age_hours is not None:
            try:
                max_age_hours = int(max_age_hours)
                if max_age_hours < 0:
                    return jsonify({"error": "max_age_hours must be 0 or greater"}), 400
            except (ValueError, TypeError):
                return jsonify({"error": "max_age_hours must be an integer"}), 400
        
        # 저장
        success = save_keyword_settings(
            keywords=keywords,
            max_articles=max_articles,
            max_age_hours=max_age_hours
        )
        
        if not success:
            return jsonify({"error": "failed to save settings"}), 500
        
        return jsonify({"saved": True})
    except Exception as e:
        logging.getLogger("errors").exception("Error in settings_save: %s", e)
        return jsonify({"error": {"type": e.__class__.__name__, "message": str(e)}}), 500


@news_bp.route('/api/settings/get', methods=['GET'])
def settings_get_route():
    """keyword_store에서 저장된 설정을 반환합니다.
    
    모든 설정은 keyword_store(JSON 파일)에서 읽어옵니다.
    """
    settings = get_keyword_settings()
    return jsonify({
        "keywords": settings["keywords"],
        "max_articles": settings["max_articles"],
        "max_age_hours": settings["max_age_hours"],
    })


# Page routes
@news_bp.route('/review')
def review_page():
    """뉴스 클리핑 검토 페이지."""
    return render_template(
        'review.html',
        current_page='review',
        categories=categories_with_meta(),
        category_names=NEWS_CATEGORIES,
    )


@news_bp.route('/publish')
def publish_page():
    """발행본 편집 페이지.

    검토 화면에서 확정한 뉴스가 에디터에 채워진 상태로 열린다. 담당자는 여기서
    형광펜·문구를 다듬은 뒤 정규화된 출력을 복사해 그룹웨어에 붙여넣는다.
    """
    return render_template(
        'publish.html',
        current_page='review',
        initial_html=_build_publish_html(),
        has_draft=draft_store.get() is not None,
        saved_at=draft_store.get_saved_at(),
        selected_count=len(store.get_selected()),
        highlight_colors=HIGHLIGHT_COLORS,
        text_colors=TEXT_COLORS,
        body_font_stack=BODY_FONT_STACK,
        body_line_height=BODY_LINE_HEIGHT,
        font_sizes=FONT_SIZES,
        font_size_default=FONT_SIZE_DEFAULT,
        font_families=FONT_FAMILIES,
        font_family_default=FONT_FAMILY_DEFAULT,
        line_heights=LINE_HEIGHTS,
    )


@news_bp.route('/settings')
def settings_page():
    """뉴스 클리핑 설정 페이지."""
    return render_template('settings.html')
