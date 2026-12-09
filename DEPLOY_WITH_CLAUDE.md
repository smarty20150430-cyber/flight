# 스마트 항공권 최저가 트래커 — 배포 안내

## 파일 구성

| 파일 | 역할 |
|---|---|
| `index.html` | 대시보드 화면 (GitHub Pages로 공개) |
| `favorites.json` | 4시간마다 자동 수집할 즐겨찾기 노선·날짜 목록 |
| `fetch_prices.py` | 즐겨찾기 노선 가격을 조회해 `data.json`에 저장하는 스크립트 |
| `.github/workflows/update_prices.yml` | 4시간마다 `fetch_prices.py`를 실행하고 `data.json`을 커밋하는 GitHub Actions |
| `data.json` | 첫 Actions 실행 후 자동 생성됨 (직접 만들 필요 없음) |

## 1. GitHub Pages 켜기
1. 저장소 → **Settings → Pages**
2. Source: **Deploy from a branch**, Branch: **main** / **/(root)** → Save
3. 1~2분 뒤 `https://<계정명>.github.io/<저장소명>/` 에서 접속

## 2. API 키를 Secrets에 등록
저장소 → **Settings → Secrets and variables → Actions → New repository secret**

| 이름 | 값 | 비고 |
|---|---|---|
| `GEMINI_API_KEY` | Google AI Studio에서 발급한 키 | 둘 중 하나만 있어도 동작 |
| `SERPAPI_KEY` | SerpApi 키 (구글 플라이트 실데이터) | 있으면 이 키가 우선 사용됨 |

키가 하나도 없으면 `favorites.json`의 `defaultPrice` 값이 그대로 기록됩니다.

## 3. Actions 쓰기 권한 확인
저장소 → **Settings → Actions → General → Workflow permissions** →
**Read and write permissions** 선택 → Save

## 4. 첫 실행
**Actions** 탭 → *Update Flight Prices Every 4 Hours* → **Run workflow**.
완료되면 `data.json`이 커밋되고, 대시보드 상단 배지가 "즐겨찾기 백엔드 동기화됨"으로 바뀝니다.
이후에는 4시간마다(한국시간 01·05·09·13·17·21시 무렵) 자동 실행됩니다.

## 5. 즐겨찾기 바꾸기
1. 대시보드에서 노선·날짜를 고르고 **⭐ 즐겨찾기 추가**
2. **📋 GitHub 즐겨찾기 설정 복사** → JSON 복사
3. 저장소의 `favorites.json`을 열어 연필(✏️) 아이콘 → 붙여넣기 → Commit
4. 다음 자동 실행부터 새 목록으로 수집 (목록에서 빠진 노선의 기록은 `data.json`에서 삭제됨)

## 참고
- 스케줄 실행은 GitHub 사정으로 몇십 분 늦어질 수 있습니다.
- 저장소에 60일간 활동이 없으면 GitHub가 스케줄 실행을 자동 중지하니, 그때는 Actions 탭에서 다시 켜 주세요.
