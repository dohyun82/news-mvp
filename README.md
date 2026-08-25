# vendys-ai-automation-platform

사내 AI 자동화 기능을 제공하는 플랫폼입니다. 뉴스 클리핑 기능을 모듈화된 구조로 제공합니다.

## 목차

1. 기술 스택
2. 폴더 구조
3. 빠른 시작
4. 환경 변수(.env)
5. 제공 라우트(데모)
6. 개발 메모
7. 참고 문서
8. 요구사항 요약 (1단계 MVP)
9. 참고 링크 (Confluence)
10. 설계 기준 요약 (초안)
11. 변경 이력

## 1. 기술 스택

- Python 3.13
- Flask
- python-dotenv
- lxml (발행본 HTML 정규화)

## 2. 폴더 구조

```
./
  app.py                          # Flask 앱 초기화 및 Blueprint 등록
  apps/                           # 기능별 앱 모듈
    news/                         # 뉴스 클리핑 앱
      routes.py
      services.py
      models.py                   # Article + 파일 영속 InMemoryStore
      draft_store.py              # 발행본 편집 내용 보존
      templates/
  core/                           # 공통 기반
    config.py                     # 설정(Slack/OpenAI/ArticleFetch/RealData)
    common.py                     # 로깅·에러 핸들러
    categories.py                 # 카테고리 SSOT
    groupware_style.py            # 그룹웨어 게시판 마크업 실측값 SSOT
  shared/                         # 재사용 모듈
    ai/                           # AI 클라이언트
      openai_client.py
    integrations/                 # 외부 연동
      clipboard.py                # 카테고리별 정리 텍스트/HTML 생성
      html_normalizer.py          # 에디터 HTML → 그룹웨어 HTML 정규화
    news/                         # 기사 본문 추출
      article_content_extractor.py
  modules/                        # 레거시 (점진 정리 중)
    crawler.py
    curation.py
    keyword_store.py
  templates/                      # 공통 템플릿
    base.html
    index.html
    review.html
    publish.html                  # 발행본 편집(Quill 에디터)
    settings.html
  static/
    css/
    vendor/quill/                 # Quill 2.0.3 (BSD-3-Clause, self-host)
  data/
    keywords.json                 # 키워드/카테고리 설정
    articles.json                 # 수집/검토 상태 (런타임, git 제외)
    publish_draft.json            # 발행본 편집 내용 (런타임, git 제외)
  .env.sample
  .gitignore
  requirements.txt
  README.md
  venv/
```

## 3. 빠른 시작

### macOS / Linux 환경

아래 순서대로 실행합니다.

```bash
# 1) 가상환경 생성 및 활성화 (반드시 3.13 — lxml/trafilatura가 3.13 기준으로 설치됨)
python3.13 -m venv venv
source venv/bin/activate

# 2) 의존성 설치
pip install -r requirements.txt

# 3) 환경변수 파일 생성 (샘플 복사)
cp .env.sample .env

# 4) 서버 실행 (포트 5001)
flask --app app run --host=0.0.0.0 --port 5001
# 참고: 백그라운드 실행/서버 종료/venv 비활성화는 아래 '개발 메모 > 개발 명령어 치트시트' 참조
```

### Windows 환경

**PowerShell 사용 시:**

```powershell
# 1) 가상환경 생성 및 활성화
python -m venv venv
.\venv\Scripts\Activate.ps1

# 2) 의존성 설치
pip install -r requirements.txt

# 3) 환경변수 파일 생성 (샘플 복사)
Copy-Item .env.sample .env

# 4) 서버 실행 (포트 5001)
flask --app app run --host=0.0.0.0 --port 5001
```

**명령 프롬프트(CMD) 사용 시:**

```cmd
# 1) 가상환경 생성 및 활성화
python -m venv venv
venv\Scripts\activate.bat

# 2) 의존성 설치
pip install -r requirements.txt

# 3) 환경변수 파일 생성 (샘플 복사)
copy .env.sample .env

# 4) 서버 실행 (포트 5001)
flask --app app run --host=0.0.0.0 --port 5001
```

**Windows 주의사항:**

- PowerShell에서 스크립트 실행이 차단된 경우:
  ```powershell
  Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
  ```
- Python이 설치되어 있지 않은 경우: [Python 공식 사이트](https://www.python.org/downloads/)에서 Python 3.13을 다운로드하여 설치하세요.
- `python` 명령어가 인식되지 않는 경우: 설치 시 "Add Python to PATH" 옵션을 선택했는지 확인하거나, 전체 경로를 사용하세요 (예: `C:\Python313\python.exe`).

브라우저에서 `http://127.0.0.1:5001` 접속 후 초기 페이지가 보이면 성공입니다.

## 4. 환경 변수(.env)

`.env.sample`을 참고하여 `.env`를 생성합니다.

| 키                        | 설명                                                 |
| ------------------------- | ---------------------------------------------------- | ----- |
| `OPENAI_API_KEY`          | 요약용 외부 모델(예: OpenAI) 호출 시 사용하는 API 키 |
| `SLACK_BOT_TOKEN`         | 슬랙 봇 토큰                                         |
| `SLACK_CHANNEL_ID`        | 메시지를 보낼 기본 채널 ID                           |
| `REALDATA_ENABLED`        | 실데이터(네이버 뉴스 API) 사용 여부(true/false)      |
| `NAVER_API_CLIENT_ID`     | 네이버 검색 API 클라이언트 ID                        |
| `NAVER_API_CLIENT_SECRET` | 네이버 검색 API 클라이언트 시크릿                    |
| `NAVER_TIMEOUT_MS`        | 네이버 API 호출 타임아웃(ms)                         |
| `NAVER_SORT`              | 정렬(sim                                             | date) |
| `NAVER_DELAY_MS`          | 키워드 호출 간 대기(ms)                              |

초기 실행 단계에서는 실제 키가 없어도 서버 기동과 라우트 연결 확인에는 문제가 없습니다.

## 5. 제공 라우트

### 뉴스 클리핑 (`/news/*`)

- `GET /news/review` 뉴스 클리핑 검토 페이지
- `GET /news/publish` 발행본 편집 페이지(에디터)
- `GET /news/settings` 뉴스 클리핑 설정 페이지
- `POST /news/api/collect` 뉴스 수집
- `POST /news/api/manual/preview` 수동 추가용 URL 미리보기(제목·발행일 자동 추출)
- `POST /news/api/manual/add` 뉴스 수동 추가
- `POST /news/api/summarize` 기사 요약
- `POST /news/api/publish/normalize` 편집 결과를 그룹웨어 붙여넣기용 HTML로 정규화
- `POST /news/api/publish/save` 발행본 편집 내용 저장
- `POST /news/api/publish/reset` 편집 내용을 버리고 원본으로 초기화
- `GET /news/api/clipboard` 그룹웨어 게시판 복붙용 정리 텍스트(plain/html)
- `GET /news/api/review/list` 뉴스 목록 조회
- `POST /news/api/review/select` 뉴스 선택/해제
- `POST /news/api/review/category` 뉴스 카테고리 변경
- `POST /news/api/review/delete` 뉴스 삭제
- `GET /news/api/settings/get` 설정 조회
- `POST /news/api/settings/save` 설정 저장

### 하위 호환성

기존 라우트(`/api/*`, `/review`, `/settings`)는 새로운 Blueprint 경로로 리다이렉트됩니다.

예시 요청:

```bash
curl -X POST http://127.0.0.1:5001/news/api/collect
curl -X POST http://127.0.0.1:5001/news/api/summarize
```

## 6. 개발 메모

- 서버 로그: 백그라운드 실행 시 `.flask.log`를 확인해 문제를 진단할 수 있습니다.
- 포트 충돌 시 `--port` 값을 변경해 실행합니다.

### 개발 명령어 치트시트

#### macOS / Linux

```bash
# 가상환경 생성/활성화/비활성화
python3.13 -m venv venv
source venv/bin/activate
deactivate

# 의존성 설치
pip install -r requirements.txt

# 테스트 실행 (tests/__init__.py 가 있어야 discover 가 동작한다)
python -m unittest discover -s tests -t .

# 서버 실행 (포그라운드/백그라운드)
flask --app app run --host=0.0.0.0 --port 5001
flask --app app run --host=0.0.0.0 --port 5001 > .flask.log 2>&1 & echo $! > .flask.pid

# 서버 종료 (백그라운드)
if [ -f .flask.pid ]; then kill $(cat .flask.pid); fi

# 서버 재기동 (백그라운드)
if [ -f .flask.pid ]; then kill $(cat .flask.pid); fi \
  && flask --app app run --host=0.0.0.0 --port 5001 > .flask.log 2>&1 & echo $! > .flask.pid
```

#### Windows (PowerShell)

```powershell
# 가상환경 생성/활성화/비활성화
python -m venv venv
.\venv\Scripts\Activate.ps1
deactivate

# 의존성 설치
pip install -r requirements.txt

# 서버 실행 (포그라운드)
flask --app app run --host=0.0.0.0 --port 5001

# 서버 실행 (백그라운드 - 새 PowerShell 창에서)
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$PWD'; .\venv\Scripts\Activate.ps1; flask --app app run --host=0.0.0.0 --port 5001"

# 서버 종료 (포트 5001 사용 프로세스 종료)
Get-Process | Where-Object {$_.Path -like "*python*"} | Stop-Process -Force
# 또는 특정 포트 사용 프로세스 종료
netstat -ano | findstr :5001
taskkill /PID <PID번호> /F
```

#### Windows (CMD)

```cmd
# 가상환경 생성/활성화/비활성화
python -m venv venv
venv\Scripts\activate.bat
deactivate

# 의존성 설치
pip install -r requirements.txt

# 서버 실행 (포그라운드)
flask --app app run --host=0.0.0.0 --port 5001

# 서버 실행 (백그라운드 - 새 CMD 창에서)
start cmd /k "cd /d %CD% && venv\Scripts\activate.bat && flask --app app run --host=0.0.0.0 --port 5001"

# 서버 종료 (포트 5001 사용 프로세스 종료)
netstat -ano | findstr :5001
taskkill /PID <PID번호> /F
```

## 7. 참고 문서

- 프로젝트 설정 및 실행 가이드: `https://vendysdev.atlassian.net/wiki/spaces/PROD/pages/4318003228`

---

## 8. 요구사항 요약 (1단계 MVP)

- **목표**: 수동 뉴스 클리핑 시간을 1시간 30분 → 30분 이내로 단축
- **주요 사용자**: 세일즈 팀원(정보 소비), 뉴스 담당자(관리/발행)
- **소스**: 네이버 뉴스 (고정 키워드 기반 수집)
- **발송**: `#new_biz` 채널, 1일 1회, 현재 포맷 유지(이모지/볼드 등)
- **운영 목표**: 매일 9시~10시 사이 발행 완료

### 8.1 카테고리 및 키워드

- **그룹사 뉴스**: 현대이지웰, 현대백화점(그룹), 현대그린푸드, 식권대장, 복지대장, vendys, 조정호, 현대벤디스
- **업계 뉴스**: 모바일/전자 식권, 식권 앱/플랫폼, 식대 정산/지원, 기업 복지/포인트/복지몰, 배달 앱/플랫폼, 이커머스, 간편식/밀키트, 푸드테크
- **참고 뉴스**: MRO, 기업 문화, 사무실/업무 공간, 워크플레이스, 오피스
- **읽을 거리**: 위 키워드 외 주요 IT/경제/문화 뉴스(키워드 없음)

### 8.2 사용자 플로우 (1단계)

1. [수동] 검토 페이지에서 `뉴스 수집` 클릭 → 키워드 기반 수집 및 자동 분류/1차 중복 제거
2. [수동] 목록 검토 및 불필요 기사 제거, 발행 대상 확정
3. [수동] `뉴스 요약하기` 클릭 → OpenAI API 3~5줄 요약 생성
4. [수동] `슬랙으로 발송` 클릭 → `#new_biz`로 즉시 발송 (1일 1회)

### 8.3 운영 정책

- 발송 전 담당자 검토/승인 (100% 자동 발송은 1단계 범위 외)
- 중복/광고성 기사는 1차 자동 필터 + 담당자 최종 확인

### 8.4 향후 고려사항 (2단계)

- 키워드/소스/발송 시간 관리 UI 제공
- 예약 수집/발송(스케줄러)
- 이메일 뉴스레터 확장 검토

---

## 9. 참고 링크 (Confluence)

- 요구사항 분석 질문 목록: `https://vendysdev.atlassian.net/wiki/spaces/PROD/pages/4313645058`
- 카테고리별 뉴스 검색 키워드 정의: `https://vendysdev.atlassian.net/wiki/spaces/PROD/pages/4320657410`
- 제품 요구사항 정의서(PRD): `https://vendysdev.atlassian.net/wiki/spaces/PROD/pages/4315283476/PRD`
- 검토 페이지 와이어프레임: `https://vendysdev.atlassian.net/wiki/spaces/PROD/pages/4315185158`

### 9.1 설계 문서 (추가 링크)

- UI/UX: `https://vendysdev.atlassian.net/wiki/spaces/PROD/pages/4318855194/UI+UX`
- 설계 문서 A: `https://vendysdev.atlassian.net/wiki/spaces/PROD/pages/4318298121`
- 설계 문서 B: `https://vendysdev.atlassian.net/wiki/spaces/PROD/pages/4319674386`
- 설계 문서 C: `https://vendysdev.atlassian.net/wiki/spaces/PROD/pages/4320952321`

---

## 10. 설계 기준 요약 (초안)

해당 섹션은 Confluence 설계 문서를 바탕으로 개발·디자인 공통 기준을 요약해 유지합니다. 현재 일부 설계 문서는 접근 권한/세션 이슈로 본문 동기화가 보류되어 있으며, 아래 링크를 우선 참조합니다. 권한 복구 시 상세 규칙을 본 섹션에 반영합니다.

### 10.1 UI/UX 가이드 (자세한 내용은 9장 링크 참조)

- 참고: 9.1 UI/UX 설계 문서 링크
- 반영 위치: 컴포넌트 스타일 토큰(색/타이포/간격), 상태/피드백 패턴, 접근성(키보드 포커스, 대비), 반응형 기준

### 10.2 검토 페이지 레이아웃/플로우 (자세한 내용은 9장 링크 참조)

- 참고: 9장 '검토 페이지 와이어프레임'
- 반영 위치: 카테고리 필터, 기사 카드(제목 링크/출처/날짜/요약), 액션 버튼(뉴스 수집/요약/복사하기), 삭제/선택 동작

### 10.3 도메인 카테고리·키워드 매핑 (자세한 내용은 9장 링크 참조)

- 참고: 9장 '카테고리별 뉴스 검색 키워드 정의'
- 반영 위치: 그룹사 / 유통·F&B·급식 / 플랫폼·테크 / 경쟁사·복지·HR 트렌드 / 시장·소비 트렌드 / 읽을거리 카테고리. 분류는 검토 화면에서 수동 지정(중복/광고성은 1차 자동 필터)

### 10.4 게시 정책·포맷 (자세한 내용은 9장 링크 참조)

- 참고: 9장 '제품 요구사항 정의서(PRD)'
- 반영 위치: 게시 주기(1일 1회), 시간대(9~10시 목표), 그룹웨어 게시판 복붙, 포맷(카테고리별 이모지 + 제목/링크/요약)

## 11. 변경 이력

- 2025-10-16: 목차/치트시트 추가, 요구/설계 문서 인용 및 설계 기준 요약 섹션 정리
- 2026-06-18: 카테고리 5개 개편·수동 분류 전환, 슬랙 발송 제거 및 그룹웨어 복붙으로 대체
- 2026-08-25: 발행본 편집 화면(`/news/publish`) 도입 — Quill 에디터 self-host, 그룹웨어용 HTML 정규화, 편집본 저장. Python 3.13 통일
- 2026-08-25: 뉴스 수동 추가 기능 — URL 붙여넣기로 제목·발행일 자동 추출, 재수집 시 보존

---

## 12. 운영 체크리스트 (일일)

- [ ] 09:00 수집 실행(`/news/review` → "뉴스 수집")
- [ ] 자동 분류/중복 제거 결과 확인
- [ ] 자동 수집이 놓친 기사는 "+ 직접 추가"로 보완
- [ ] 불필요 기사 삭제 및 발행 대상 선택
- [ ] 필요한 기사 요약 실행("뉴스 요약")
- [ ] "발행본 만들기"로 편집 화면 이동 → 형광펜·문구 다듬기
- [ ] "복사용으로 변환 후 선택" → Ctrl/Cmd+C
- [ ] 그룹웨어 게시판 붙여넣기·게시 완료 확인(9~10시 목표)

## 13. 2단계 백로그 (요약)

- [ ] 예약 수집/발송(스케줄러)
- [ ] 키워드/소스/발송 시간 관리 UI
- [ ] 이메일 뉴스레터 확장
- [ ] DB 도입(SQLite→향후 확장) 및 마이그레이션 레이어

---

## 14. 뉴스 수동 추가

자동 수집이 놓친 기사(슬랙·메일로 공유받은 링크, 직접 검색한 기사)를 검토 화면에서 직접 넣습니다.

1. `/news/review`에서 **"+ 직접 추가"** 를 누릅니다.
2. URL을 붙여넣고 `Enter` 또는 **"가져오기"** → 제목·발행일이 자동으로 채워집니다.
3. 필요하면 제목을 다듬고, 분류를 고른 뒤 **"추가"** 를 누릅니다.

### 동작 규칙

- **제목 자동 추출**: `trafilatura`의 메타데이터로 제목·발행일·언론사를 뽑습니다. 제목 끝에 붙는 언론사명(`... - 라이센스뉴스`)은 잘라냅니다. 로그인이 필요하거나 차단된 사이트는 자동 추출이 실패할 수 있으며, 이때는 **제목을 직접 입력하면 그대로 추가**됩니다.
- **분류는 선택사항**: 고르면 발행 대상(선택됨)으로 바로 들어가고, 비우면 미분류로 전체 목록에 들어가 기존처럼 드래그해 분류합니다.
- **재수집해도 유지**: 자동 수집은 목록을 통째로 교체하지만 수동 추가분은 선택·요약 상태까지 보존합니다(`Article.source == "manual"`). 수집 결과에 같은 기사가 섞여 와도 수동 추가분이 남습니다. 다만 **"초기화"는 수동 추가분도 지웁니다** — 정말 처음부터 다시 시작하는 동작이기 때문입니다.
- **중복 차단**: `normalize_url`로 정규화해 비교하므로 `?utm_source=naver` 같은 추적 파라미터가 붙어도 같은 기사로 봅니다.
- **광고성 필터 미적용**: `is_advertorial`은 자동 수집의 노이즈를 걸러내는 장치입니다. 직접 넣는 기사는 담당자가 이미 판단한 것이므로 거르지 않습니다.
- **요약**: 추가 시점에 자동 실행하지 않습니다. 기존 "뉴스 요약" 버튼이 URL 기준으로 동작해 수동 추가분도 함께 처리합니다.

## 15. 그룹웨어 게시판 발행

1. `/news/review`에서 뉴스를 수집하고, 6개 카테고리(그룹사 / 유통·F&B·급식 / 플랫폼·테크 / 경쟁사·복지·HR 트렌드 / 시장·소비 트렌드 / 읽을거리)로 드래그해 분류한 뒤 요약합니다.
2. **"발행본 만들기"** 를 누르면 `/news/publish`에 카테고리별로 정리된 내용이 **에디터에 채워진 상태**로 열립니다.
3. 형광펜(2색)·굵게·문구 수정으로 발행본을 다듬습니다.
4. **"복사용으로 변환 후 선택"** 을 누르면 우측에 그룹웨어용으로 정규화된 결과가 나오고 자동 선택됩니다. `Ctrl/Cmd+C`로 복사하세요.
5. 그룹웨어 게시판 작성 화면에 붙여넣습니다(`편집` 탭 = 미리보기 복사, `HTML` 탭 = HTML 소스 복사).

### 설계 메모

- **복사 방식**: 브라우저 클립보드 API는 HTTPS 또는 localhost에서만 동작해 사내망 HTTP 접속에서는 쓸 수 없다. 그래서 "출력 영역 선택 → 사용자가 Ctrl+C"를 정상 경로로 삼는다. Selection API는 Secure Context를 요구하지 않아 어느 환경에서도 동작하고, deprecated된 `execCommand`에 의존하지 않는다.
- **정규화가 필요한 이유**: Quill은 불릿 목록도 `<ol>`로 내보내고, `<li>`마다 `<span class="ql-ui">`를 끼우며, 중첩 목록을 `ql-indent-N` 클래스로 평면화한다. 그대로 붙여넣으면 글머리 기호가 번호로 바뀌고 들여쓰기가 사라진다. `shared/integrations/html_normalizer.py`가 이를 되돌린다.
- **구분선·푸터·본문 글자 크기**: 담당자가 편집할 대상이 아니고 Quill이 다루지도 못하는 서식이라(divider 포맷 없음, size 포맷은 값이 제한적) 에디터가 아닌 정규화 단계에서 붙인다.
- **그룹웨어 마크업 실측값**: 형광펜 색·구분선 스타일·글자 크기는 추측하지 않고, 담당자가 그룹웨어 에디터로 만든 게시물의 HTML 소스에서 확보해 `core/groupware_style.py`에 모아 두었다. 그룹웨어 서식이 바뀌면 게시물 소스를 다시 떠서 이 파일만 고치면 된다.
- **편집 옵션**: 형광펜(8색 팔레트, 첫 색이 실측값)·글자색·굵게/기울임/밑줄/취소선·링크·글머리/번호 목록·들여쓰기·서식 지우기·실행취소/다시실행. 글꼴·글자 크기·정렬·표·이미지는 **의도적으로 제외**한다 — 앱에서 만들 수 있는 서식이 많을수록 그룹웨어에서 깨지는 조합이 나올 확률도 올라간다. 특히 글자 크기는 정규화가 본문에 11pt를 자동으로 입히므로 개별 지정과 충돌한다.
- **편집 화면 글꼴**: 그룹웨어 에디터 기본값(Noto Sans / 11pt / 줄간격 140%)에 맞춰, 화면에서 본 분량·줄바꿈이 실제 게시물과 비슷하도록 했다. 글꼴은 화면 표시용일 뿐 생성하는 HTML에는 넣지 않는다(게시판 기본값이라 실제 게시물에도 인라인 스타일이 없다).
- **편집본 저장**: `저장`을 누르면 `data/publish_draft.json`에 남아 새로고침·재시작 후에도 이어서 작업할 수 있다. 검토 화면에서 기사를 더 선택해도 편집본은 자동 갱신되지 않으며(편집 내용 보호), 갱신하려면 `원본으로 초기화`를 눌러야 한다.
- 카테고리 정의·이모지는 `core/categories.py` 한 곳에서 관리합니다.
