# 스마트 항공권 최저가 트래커 — 배포 안내

## 파일 구성

| 파일 | 역할 |
|---|---|
| `index.html` | 대시보드 화면 (GitHub Pages로 공개) |
| `favorites.json` | 매일 자동 수집할 즐겨찾기 노선·날짜 목록 |
| `fetch_prices.py` | 즐겨찾기 노선 가격을 조회해 `data.json`에 저장하는 스크립트 |
| `.github/workflows/update_prices.yml` | 매일 1회 `fetch_prices.py`를 실행하고 `data.json`을 커밋하는 GitHub Actions |
| `data.json` | 첫 Actions 실행 후 자동 생성됨 (직접 만들 필요 없음) |

## 1. GitHub Pages 켜기
1. 저장소 → **Settings → Pages**
2. Source: **Deploy from a branch**, Branch: **main** / **/(root)** → Save
3. 1~2분 뒤 `https://<계정명>.github.io/<저장소명>/` 에서 접속

## 2. API 키를 Secrets에 등록
저장소 → **Settings → Secrets and variables → Actions → New repository secret**

| 이름 | 값 | 비고 |
|---|---|---|
| `SERPAPI_KEY` | SerpApi 키 (구글 플라이트 실데이터, 무료 월 250회) | **현재 사용 중.** 있으면 이 키가 우선 사용됨 |
| `GEMINI_API_KEY` | Google AI Studio에서 발급한 키 | 예비용. 무료 등급은 검색 연동 한도에 걸려 동작하지 않을 수 있음 |

조회에 실패한 회차는 기록하지 않습니다 (가짜 값이 쌓이지 않도록).

### 수집되는 가격
구글 플라이트에서 노선마다 3번 호출해 다음 4가지 **실제 가격**을 모읍니다.
- 구글 플라이트 최저가 (전체 항공편 중)
- 그 항공편의 트립닷컴 판매가
- 항공사 직접 판매가
- 그 밖의 여행사 중 최저가

스카이스캐너·네이버 항공권은 이용할 수 있는 API가 없어 직접 확인용 링크만 제공합니다.
노선을 늘리면 SerpApi 호출이 늘어납니다: 노선 수 × 3회 × 30일이 250회를 넘지 않게 해 주세요 (최대 2개).

## 3. Actions 쓰기 권한 확인
저장소 → **Settings → Actions → General → Workflow permissions** →
**Read and write permissions** 선택 → Save

## 4. 첫 실행
**Actions** 탭 → *Update Flight Prices Every 4 Hours* → **Run workflow**.
완료되면 `data.json`이 커밋되고, 대시보드 상단 배지가 "즐겨찾기 백엔드 동기화됨"으로 바뀝니다.
이후에는 매일 한국시간 오전 9시 무렵 자동 실행됩니다.

## 5. 즐겨찾기 바꾸기
1. 대시보드에서 노선·날짜를 고르고 **⭐ 즐겨찾기 추가**
2. **📋 GitHub 즐겨찾기 설정 복사** → JSON 복사
3. 저장소의 `favorites.json`을 열어 연필(✏️) 아이콘 → 붙여넣기 → Commit
4. 다음 자동 실행부터 새 목록으로 수집 (목록에서 빠진 노선의 기록은 `data.json`에서 삭제됨)

## 참고
- 스케줄 실행은 GitHub 사정으로 몇십 분 늦어질 수 있습니다.
- 저장소에 60일간 활동이 없으면 GitHub가 스케줄 실행을 자동 중지하니, 그때는 Actions 탭에서 다시 켜 주세요.
