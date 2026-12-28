# 3R 추세 매매 보드 v3.3 · 추세전략

깡토 × 올투 288회 백테스트로 확정한 **"깡토 × 올투 3R 추세 돌파"** 규칙을 계산·신호·추적·점검·기록하는 단독 실행 웹앱(PWA)입니다. **2026-12-28 17년 5관문 절제 백테스트**를 반영해 **데이터 검증 심플판 v3.3**(SPY·QQQ 200일선 3단계 시장 판정 · 진입 후보/돌파 대기/패스 3상태 라벨 · 5관문은 참고 지표 칩)으로 정리했습니다. **오늘 신호 탭(GitHub Actions 매일 07:45 KST 자동 갱신)**, **천 단위 쉼표 입력**, **가족 암호 잠금 + Supabase 클라우드 동기화**를 포함합니다.

배포 주소: **https://jiwayeon.github.io/trend-3r-board/**

## 확정 규칙 (깡토 × 올투 3R 추세 돌파 · v3.3)

1. **시장 판정 3단계 (SPY · QQQ 200일선)** — 🟢 정상 진입 = SPY > 200일선 AND QQQ > 200일선 → 최대 5유닛(노출 80~100%) / 🟡 혼조 · 관망 = SPY만 200일선 위 → 0~1유닛 · 현금 우선 (17년 혼조장 승률 14.3% · 평균 −0.51R) / 🔴 현금 휴식 = SPY ≤ 200일선 → 0유닛 · 현금 100%. 분산일 25거래일 카운트와 5관문(정배열·거래량·수축·추격X·RS)은 **참고 온도계·참고 지표로만 표시**하며 진입·등급·비중을 막지 않습니다(17년 절제 백테스트: A급 5/5 0.26R < Base 0.41R).
2. **Stage 2 정배열 + 직전 20일 고가 돌파** — `Close > SMA50 > SMA200`, SMA200 우상향, `Close > max(High, 직전 20거래일)`.
3. **1R = 계좌 1% (Max 2%) · 손절 −8% 또는 ATR14×1.5 (5~10% 클램프)**.
4. **+3R 절반 익절 · 본전 스톱** — 낙폭을 줄이는 장치.
5. **잔량은 +6R 목표 또는 50일선 종가 이탈 청산** — 10일선 2일 연속 청산은 2026-10-01 합동 대담·단기 예시(참고용, 2010~2026 백테스트 최하위).

## 주요 기능

1. **신호 (v3.3)** — `signals.json`을 열자마자 표시. 상단 히어로 칩(진입 후보 / 돌파 대기 / 패스 — 클릭하면 필터), 3단계 시장 판정 배너(정상 진입 5유닛 / 혼조·관망 0~1유닛 / 현금 휴식 0유닛 + 현재 장 근거 + 분산일 참고 온도계), 지수 200일선 체크 카드(SPY·QQQ·KODEX 200), 필터 칩(전체 / 미국 ETF / 미국 대형주 / 한국 ETF / 진입 후보만), 종목별 신호 카드(3상태 큰 배지, 60일 미니 캔들 차트, 작은 회색 참고 지표 칩 5관문, 현재가, 20일 고가 돌파까지 %, 50일선·200일선 거리, 추천 손절가 −8% / ATR×1.5, +3R / +6R 목표가, TradingView 링크, **계산기로 보내기**). 오프라인/실패 시 안내.
2. **계산기** — 자금·리스크 설정(0.5~2% 리스크, 5유닛 사다리, 장세 필터), 진입가·손절폭(−5~−10% 프리셋 및 경고), 권장 수량·투입금·1R~6R 목표가, ATR14×1.5 손절(5~10% 클램프), 불타기 50→25→10%, 수익률별 시나리오·본전 스톱 계산, 보유 포지션으로 추가, 매매일지로 초안 보내기. 모든 금액 입력칸은 천 단위 쉼표(`,`) 자동 포맷.
3. **포지션** — 보유 종목 카드 관리(진입가·수량·손절폭·현재가). 잔량 청산 기준선 `50일선 / +6R (확정)` 카드, 평가손익·수익률·R배수 자동 계산, 상태 배지, −1R~+6R 게이지, `본전 스톱 완료`·`절반 익절 완료` 체크, `청산 → 일지로 이동`.
4. **체크** — 매수 전 12항목 체크리스트 + 진행률 바 + 주간 운영 루틴 + Finviz 무료 스크리너 바로가기.
5. **일지** — 승률·기대값·규칙 준수율·누적 R, 터틀 드로다운 사다리, 승률·손익비 기대값·연패 확률 시뮬레이터, CSV 내보내기.
6. **원칙** — 확정 5규칙(메인), 10일선 2일 연속 참고 강등 안내, ETF vs 대형주 비교, 관심 바스켓(KODEX 200·레버리지·반도체·TIGER 반도체TOP10·SOL 조선TOP3플러스·PLUS K방산 포함), 핵심 수학표, JSON 백업/복원.
7. **가족 암호 잠금 + Supabase 클라우드 동기화** — 첫 진입 시 가족 암호 입력(`t3r_pull`) → `t3r_cloud_pass` 저장. 로컬 데이터(`t3r_*`, `c_*`) 변경 시 1초 디바운스 후 `t3r_push`. `t3r_cloud_pass`·`t3r_theme`는 클라우드 제외.

## 오늘 신호 자동 갱신 (GitHub Actions)

- 스크립트: `scripts/update_signals.py` (Python 3.11, `yfinance`, `pandas`, `auto_adjust=True`, 최소 260거래일)
- 워크플로: `.github/workflows/update-signals.yml`
  - 스케줄 `cron: '45 22 * * 0-4'` = **KST 07:45 월~금** (미국 장 마감 직후)
  - `workflow_dispatch` 수동 실행 버튼
  - `permissions: contents: write` · 변경 시 `signals.json`만 자동 커밋·푸시
- 대상 37종목: 미국 ETF 26(SPY·SPYM·QQQ·QQQM, 11개 섹터, SMH·IGV·CIBR·ITA·PAVE·URA·COPX·XBI·GLD·GDX·IBIT), 미국 대형주 5(NVDA·AAPL·MSFT·AVGO·META), 한국 ETF 6(069500.KS KODEX 200, 122630.KS, 091160.KS, 396500.KS, 466920.KS, 449450.KS)
- 로컬 실행: `python3 scripts/update_signals.py` → `signals.json` 생성

## 클라우드 백엔드 (Supabase RPC)

- 프로젝트 URL: `https://rulrahfpmeqczzvdxmqh.supabase.co` (publishable key는 `index.html`의 `CLOUD` 상수)
- `POST /rest/v1/rpc/t3r_pull` — body `{"p_pass":"<가족암호>"}` → `{"state":{...},"updated_at":"..."}`
- `POST /rest/v1/rpc/t3r_push` — body `{"p_pass":"<가족암호>","p_state":{...}}` → `{"ok":true,"updated_at":"..."}`

## 파일

- `index.html` — 앱 전체(단일 파일, 외부 CDN/라이브러리 없음)
- `signals.json` — 매일 아침 자동 갱신되는 오늘의 신호 데이터
- `scripts/update_signals.py` — 신호 계산 스크립트
- `.github/workflows/update-signals.yml` — 매일 07:45 KST 자동 갱신 워크플로
- `manifest.json` — PWA 매니페스트 (홈 화면 이름 `추세전략`)
- `icon-192.png`, `icon-512.png`, `apple-touch-icon.png`, `icon.svg` — 블랙&골드 C-1 앱 아이콘
- `.nojekyll` — GitHub Pages Jekyll 비활성화
