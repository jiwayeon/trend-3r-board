#!/usr/bin/env python3
"""오늘의 추세 신호(signals.json) 생성 스크립트 (v3.3 데이터 검증 심플판).

전략 이름: "추세전략 · 3R 돌파 신호 (v3.3)" (2026-12-28, 17년 5관문 절제 백테스트 반영)
  - 시장 판정 (실제 성과가 갈린 핵심 필터만, market_signals 3단계):
      green  = SPY > SMA200 AND QQQ > SMA200 → 최대 5유닛 · 노출 80~100%
      yellow = SPY > SMA200 AND QQQ <= SMA200 → 0~1유닛 · 현금 우선
               (2010~2026 혼조장 14트레이드 승률 14.3% · 평균 −0.51R)
      red    = SPY <= SMA200 → 0유닛 · 현금 100%
  - 진입: Close > SMA50 > SMA200, SMA200 우상향, Close > 직전 20거래일 고가
  - 손절: 고정 −8% 또는 ATR14 × 1.5 (5~10% 클램프)
  - 익절: +3R에서 절반 익절 + 본전 스톱, 잔량은 +6R 또는 50일선 종가 이탈
  - 분산일(25거래일 카운트)은 참고 온도계로만 표시 (차단 X)

v3.3 종목 라벨 (행동 3가지):
  - BUY_SIGNAL → 진입 후보 (시장이 yellow 혼조장이면 signal_note="혼조 · 관망 우선")
  - STAGE2_WAIT → 돌파 대기
  - CAUTION_MA50 / BEAR_SKIP → 패스
  - 5관문(정배열·거래량·수축·추격X·RS)은 진입·등급 차단에 쓰지 않고 a_checks/a_score 참고 지표로만 유지
    (17년 절제 백테스트: A급 5/5 평균 0.26R < Base 0.41R, 17년 중 12년 열위)

하위 호환 필드 유지: a_checks, a_score, grade(A/B/C/D 기계 버킷), counts, counts_by_grade,
ohlcv60, cluster, cluster_warning, minervini_stage2, data_verified 등.

데이터: Yahoo Finance (yfinance, auto_adjust=True), 최소 260거래일.
저장: <repo>/signals.json
"""
from __future__ import annotations

import json
import math
import os
import sys
import time
from datetime import datetime, timedelta, timezone

import pandas as pd
import yfinance as yf

KST = timezone(timedelta(hours=9))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_PATH = os.path.join(ROOT, "signals.json")

MIN_BARS = 260
SMA200_SLOPE_BARS = 20
BREAKOUT_LOOKBACK = 20
DD_WINDOW = 25
DD_EXPIRE_RALLY = 0.05
STOP_FIXED_PCT = 8.0
ATR_MULT = 1.5
ATR_CLAMP_LO = 5.0
ATR_CLAMP_HI = 10.0

# (ticker, 표시 이름, 그룹, 통화, 시장 필터 지수)
UNIVERSE = [
    # 미국 대표 지수 & 쌍둥이 ETF (시드 부담 없는 SPLG·QQQM 포함)
    ("SPY", "SPY · S&P500", "US_ETF", "USD", "SPY"),
    ("SPYM", "SPYM · S&P500(구 SPLG)", "US_ETF", "USD", "SPY"),
    ("QQQ", "QQQ · 나스닥100", "US_ETF", "USD", "SPY"),
    ("QQQM", "QQQM · 나스닥100(저가)", "US_ETF", "USD", "SPY"),
    # 미국 11대 공식 섹터 (GICS) — 인더스트리 액션 레이더
    ("XLK", "XLK · 기술", "US_ETF", "USD", "SPY"),
    ("XLF", "XLF · 금융", "US_ETF", "USD", "SPY"),
    ("XLE", "XLE · 에너지", "US_ETF", "USD", "SPY"),
    ("XLI", "XLI · 산업재", "US_ETF", "USD", "SPY"),
    ("XLV", "XLV · 헬스케어", "US_ETF", "USD", "SPY"),
    ("XLY", "XLY · 경기소비재", "US_ETF", "USD", "SPY"),
    ("XLP", "XLP · 필수소비재", "US_ETF", "USD", "SPY"),
    ("XLC", "XLC · 커뮤니케이션", "US_ETF", "USD", "SPY"),
    ("XLU", "XLU · 유틸리티", "US_ETF", "USD", "SPY"),
    ("XLB", "XLB · 소재", "US_ETF", "USD", "SPY"),
    ("XLRE", "XLRE · 리츠/부동산", "US_ETF", "USD", "SPY"),
    # 미국 핵심 산업/테마 ETF
    ("SMH", "SMH · 반도체", "US_ETF", "USD", "SPY"),
    ("IGV", "IGV · 소프트웨어", "US_ETF", "USD", "SPY"),
    ("CIBR", "CIBR · 사이버보안", "US_ETF", "USD", "SPY"),
    ("ITA", "ITA · 방산/항공", "US_ETF", "USD", "SPY"),
    ("PAVE", "PAVE · 인프라", "US_ETF", "USD", "SPY"),
    ("URA", "URA · 우라늄/원전", "US_ETF", "USD", "SPY"),
    ("COPX", "COPX · 구리", "US_ETF", "USD", "SPY"),
    ("XBI", "XBI · 바이오", "US_ETF", "USD", "SPY"),
    ("GLD", "GLD · 금", "US_ETF", "USD", "SPY"),
    ("GDX", "GDX · 금광", "US_ETF", "USD", "SPY"),
    ("IBIT", "IBIT · 비트코인", "US_ETF", "USD", "SPY"),
    # 미국 대형주 5종 (참고)
    ("NVDA", "NVDA · 엔비디아", "US_MEGA", "USD", "SPY"),
    ("AAPL", "AAPL · 애플", "US_MEGA", "USD", "SPY"),
    ("MSFT", "MSFT · 마이크로소프트", "US_MEGA", "USD", "SPY"),
    ("AVGO", "AVGO · 브로드컴", "US_MEGA", "USD", "SPY"),
    ("META", "META · 메타", "US_MEGA", "USD", "SPY"),
    # 한국 ETF 6종 (참고 레이더)
    ("069500.KS", "KODEX 200", "KR_ETF", "KRW", "069500.KS"),
    ("122630.KS", "KODEX 레버리지", "KR_ETF", "KRW", "069500.KS"),
    ("091160.KS", "KODEX 반도체", "KR_ETF", "KRW", "069500.KS"),
    ("396500.KS", "TIGER 반도체TOP10", "KR_ETF", "KRW", "069500.KS"),
    ("466920.KS", "SOL 조선TOP3플러스", "KR_ETF", "KRW", "069500.KS"),
    ("449450.KS", "PLUS K방산", "KR_ETF", "KRW", "069500.KS"),
]

MARKET_INDICES = [
    ("SPY", "SPY · S&P500"),
    ("QQQ", "QQQ · 나스닥100"),
    ("069500.KS", "KODEX 200"),
]

GROUP_LABELS = {
    "US_ETF": "미국 ETF",
    "US_MEGA": "미국 대형주",
    "KR_ETF": "한국 ETF",
}

# 보조 pill 라벨 (패스 종목의 '50일선 이탈' / '관망' 등)
STATUS_LABELS = {
    "BUY_SIGNAL": "20일 고가 돌파",
    "STAGE2_WAIT": "20일 고가 직하",
    "CAUTION_MA50": "50일선 이탈",
    "BEAR_SKIP": "관망",
}

# v3.3 최종 3상태 종목 라벨 (행동 3가지)
SIGNAL_LABELS = {
    "BUY_SIGNAL": "진입 후보",
    "STAGE2_WAIT": "돌파 대기",
    "CAUTION_MA50": "패스",
    "BEAR_SKIP": "패스",
}
SIGNAL_STATE = {
    "BUY_SIGNAL": "BUY",
    "STAGE2_WAIT": "WAIT",
    "CAUTION_MA50": "PASS",
    "BEAR_SKIP": "PASS",
}

# v3.2 5관문 체크 라벨 (UI 미니 체크 칩)
GATE_LABELS = {
    "stage2_minervini": "정배열",
    "vol_ok": "거래량",
    "vcp_tight": "수축",
    "no_chase": "추격X",
    "rs_beat_spy": "RS",
}

# 동일 테마 중복 쏠림(cluster) 정의
CLUSTERS = {
    "SPY": "INDEX_SP500", "SPYM": "INDEX_SP500",
    "QQQ": "INDEX_NASDAQ", "QQQM": "INDEX_NASDAQ",
    "SMH": "SEMI", "NVDA": "SEMI", "AVGO": "SEMI", "091160.KS": "SEMI", "396500.KS": "SEMI",
    "GLD": "GOLD", "GDX": "GOLD",
    "AAPL": "BIGTECH", "MSFT": "BIGTECH", "META": "BIGTECH",
}

OHLCV60_BARS = 60


def r2(value: float) -> float | None:
    if value is None or not math.isfinite(value):
        return None
    return round(float(value), 2)


def r4(value: float) -> float | None:
    if value is None or not math.isfinite(value):
        return None
    return round(float(value), 4)


def download_all(tickers: list[str], attempts: int = 3) -> dict[str, pd.DataFrame]:
    """tickers 전체를 내려받아 티커별 OHLCV DataFrame으로 돌려준다."""
    last_err: Exception | None = None
    for attempt in range(1, attempts + 1):
        try:
            raw = yf.download(
                tickers,
                period="2y",
                auto_adjust=True,
                progress=False,
                group_by="ticker",
                threads=True,
            )
            out: dict[str, pd.DataFrame] = {}
            if isinstance(raw.columns, pd.MultiIndex):
                for t in tickers:
                    if t not in raw.columns.get_level_values(0):
                        continue
                    sub = raw[t][["Open", "High", "Low", "Close", "Volume"]].dropna(how="all")
                    sub = sub.dropna(subset=["Close"])
                    if len(sub):
                        out[t] = sub
            elif len(tickers) == 1 and len(raw):
                out[tickers[0]] = raw[["Open", "High", "Low", "Close", "Volume"]].dropna(subset=["Close"])
            missing = [t for t in tickers if t not in out or len(out[t]) < MIN_BARS]
            if not missing:
                return out
            last_err = RuntimeError(f"데이터 부족/누락: {missing}")
        except Exception as exc:  # noqa: BLE001 - 네트워크 오류는 재시도
            last_err = exc
        if attempt < attempts:
            time.sleep(3 * attempt)
    raise SystemExit(f"[update_signals] Yahoo Finance 데이터 수집 실패: {last_err}")


def distribution_day_counts(df: pd.DataFrame) -> pd.Series:
    """IBD/올투식 분산일 25거래일 누적 카운트 (해당일 종가 기준).

    분산일: 지수 일간 수익률 <= -0.2% 이고 거래량 > 전일 거래량.
    만료: 25거래일 경과(오늘 포함 최근 25거래일만 유효) 또는 지수가 그 분산일 종가보다 +5% 이상 상승.
    """
    close = df["Close"].astype(float).to_numpy()
    volume = df["Volume"].astype(float).to_numpy()
    n = len(close)
    counts = [0] * n
    active: list[tuple[int, float]] = []  # (bar index, close of DD)
    for i in range(n):
        active = [
            (j, cj)
            for (j, cj) in active
            if (i - j) < DD_WINDOW and close[i] < cj * (1.0 + DD_EXPIRE_RALLY)
        ]
        if i > 0 and close[i - 1] > 0 and math.isfinite(close[i - 1]):
            ret = close[i] / close[i - 1] - 1.0
            vol_up = (
                math.isfinite(volume[i - 1])
                and math.isfinite(volume[i])
                and volume[i] > volume[i - 1]
            )
            if ret <= -0.002 and vol_up:
                active.append((i, close[i]))
        counts[i] = len(active)
    return pd.Series(counts, index=df.index, name="dist_days")


def dd_temperature(count: int) -> tuple[str, str, str]:
    """(등급 키, 라벨, 설명) — 참고 온도계일 뿐 진입·비중 결정에 쓰지 않는다.

    17년 검증에서 분산일 0~2회가 더 좋은 진입 환경이라는 근거가 없었으므로
    (건강 0.270R vs 과열주의 0.595R) 행동 지시 문구를 넣지 않는다.
    """
    if count >= 6:
        return "danger", "매우 높음", "참고 온도계 · 차단 X"
    if count >= 4:
        return "warning", "높음", "참고 온도계 · 차단 X"
    if count == 3:
        return "caution", "보통", "참고 온도계 · 차단 X"
    return "healthy", "낮음", "참고 온도계 · 차단 X"


def indicators(df: pd.DataFrame) -> dict:
    close = df["Close"].astype(float)
    high = df["High"].astype(float)
    low = df["Low"].astype(float)
    prev_close = close.shift(1)

    sma10 = close.rolling(10).mean()
    sma20 = close.rolling(20).mean()
    sma50 = close.rolling(50).mean()
    sma150 = close.rolling(150).mean()
    sma200 = close.rolling(200).mean()

    tr = pd.concat(
        [high - low, (high - prev_close).abs(), (low - prev_close).abs()], axis=1
    ).max(axis=1)
    atr14 = tr.ewm(alpha=1.0 / 14.0, adjust=False, min_periods=14).mean()

    high20_prev = high.shift(1).rolling(BREAKOUT_LOOKBACK).max()
    high52w_prev = high.shift(1).rolling(252, min_periods=200).max()
    vol = df["Volume"].astype(float)
    vol_avg20_prev = vol.shift(1).rolling(20, min_periods=10).mean()

    i = len(df) - 1
    j = i - SMA200_SLOPE_BARS

    v_raw = float(vol.iloc[i])
    v_cur = v_raw if (math.isfinite(v_raw) and v_raw > 0) else None
    v_avg_raw = float(vol_avg20_prev.iloc[i])
    v_avg = v_avg_raw if (math.isfinite(v_avg_raw) and v_avg_raw > 0) else None
    # 거래량 0·NaN·누락은 0.0x로 가짜 계산하지 않고 None(데이터 없음)으로 둔다.
    vol_ratio20 = (v_cur / v_avg) if (v_cur is not None and v_avg is not None and v_avg > 0) else None
    h52 = float(high52w_prev.iloc[i]) if math.isfinite(float(high52w_prev.iloc[i])) else None

    # 60거래일 수익률(%) — RS(상대강도) 비교용
    ret60 = None
    if i >= 60:
        base = float(close.iloc[i - 60])
        cur = float(close.iloc[i])
        if math.isfinite(base) and base > 0 and math.isfinite(cur):
            ret60 = (cur / base - 1.0) * 100.0

    # VCP 수축: 최근 10거래일 평균 (High-Low)/Close < 직전 20거래일([-30:-10]) 평균
    range_ratio = (high - low) / close.replace(0, float("nan"))
    if len(range_ratio) >= 30:
        recent10 = float(range_ratio.iloc[-10:].mean())
        prev20 = float(range_ratio.iloc[-30:-10].mean())
    else:
        recent10, prev20 = float("nan"), float("nan")
    vcp_tight = bool(math.isfinite(recent10) and math.isfinite(prev20) and prev20 > 0 and recent10 < prev20)

    out = {
        "bar_index": i,
        "bars": len(df),
        "as_of": df.index[i].strftime("%Y-%m-%d"),
        "close": float(close.iloc[i]),
        "prev_close": float(close.iloc[i - 1]) if i >= 1 else None,
        "sma10": float(sma10.iloc[i]),
        "sma20": float(sma20.iloc[i]),
        "sma50": float(sma50.iloc[i]),
        "sma150": float(sma150.iloc[i]),
        "sma200": float(sma200.iloc[i]),
        "sma200_prev20": float(sma200.iloc[j]) if j >= 0 and math.isfinite(sma200.iloc[j]) else None,
        "high20_prev": float(high20_prev.iloc[i]),
        "high52w_prev": h52,
        "vol_ratio20": vol_ratio20,
        "vol_surge": bool(vol_ratio20 is not None and vol_ratio20 >= 1.5),
        "breakout_52w": bool(h52 is not None and float(close.iloc[i]) > h52),
        "ret60": ret60,
        "range_ratio10": recent10 if math.isfinite(recent10) else None,
        "range_ratio_prev20": prev20 if math.isfinite(prev20) else None,
        "vcp_tight": vcp_tight,
        "atr14": float(atr14.iloc[i]),
    }
    out["sma200_rising"] = bool(
        out["sma200_prev20"] is not None and out["sma200"] > out["sma200_prev20"]
    )
    out["atr14_pct"] = out["atr14"] / out["close"] * 100.0
    out["stop_atr_pct"] = min(ATR_CLAMP_HI, max(ATR_CLAMP_LO, ATR_MULT * out["atr14_pct"]))
    return out


def _price_for_chart(value, currency: str):
    """차트용 가격 반올림 — USD는 소수점 2자리, KRW는 정수 반올림."""
    if value is None:
        return None
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(v):
        return None
    return int(round(v)) if currency == "KRW" else round(v, 2)


def build_ohlcv60(df: pd.DataFrame, currency: str, ticker: str = "", bars: int = OHLCV60_BARS) -> list:
    """최근 60거래일 컴팩트 시리즈: [date, o, h, l, c, v, sma50, sma150].

    미니 차트 렌더링용. 가격은 USD 소수점 2자리·KRW 정수 반올림, 거래량은 정수.
    각 캔들 h >= l > 0 및 NaN 없음 검증 — 하나라도 이상이면 저장 전 SystemExit.
    """
    close = df["Close"].astype(float)
    sma50 = close.rolling(50).mean()
    sma150 = close.rolling(150).mean()
    tail = df.iloc[-bars:]
    rows: list[list] = []
    for ts, row in tail.iterrows():
        vol = row["Volume"]
        try:
            vf = float(vol)
            vol_i = int(round(vf)) if (math.isfinite(vf) and vf > 0) else 0
        except (TypeError, ValueError):
            vol_i = 0
        o = _price_for_chart(row["Open"], currency)
        h = _price_for_chart(row["High"], currency)
        l = _price_for_chart(row["Low"], currency)
        c = _price_for_chart(row["Close"], currency)
        if not all(isinstance(x, (int, float)) and math.isfinite(x) for x in (o, h, l, c)):
            raise SystemExit(f"[update_signals] {ticker}: ohlcv60 {ts:%Y-%m-%d} OHLC NaN/누락 — 저장 중단")
        if not (h >= l > 0 and o > 0 and c > 0):
            raise SystemExit(f"[update_signals] {ticker}: ohlcv60 {ts:%Y-%m-%d} 이상치 o={o} h={h} l={l} c={c} — 저장 중단")
        rows.append([
            ts.strftime("%Y-%m-%d"),
            o, h, l, c, vol_i,
            _price_for_chart(sma50.loc[ts], currency),
            _price_for_chart(sma150.loc[ts], currency),
        ])
    return rows


def _stage2_fail_reason(close: float, sma50: float, sma150: float, sma200: float) -> str:
    """미너비니 Stage2 정배열(Close > SMA50 > SMA150 > SMA200) 미달 사유."""
    if not all(math.isfinite(v) for v in (close, sma50, sma150, sma200)):
        return "150일선 데이터 부족"
    if close <= sma50:
        return "50일선 미달"
    if sma50 <= sma150:
        return "150일선 미달"
    if sma150 <= sma200:
        return "150일선 < 200일선"
    return "정배열 미달"


def compute_a_checks(status: str, ind: dict, group: str, rs_60d_diff: float | None) -> tuple[dict, int, bool, bool, float, bool, bool]:
    """v3.2 5관문 체크 + 미너비니 Stage2.

    Returns: (a_checks, a_score, minervini_stage2, half_day_suspect, vol_threshold, aligned, near_52w)
      - stage2_minervini: Close > SMA50 > SMA150 > SMA200 AND SMA200 상승 AND (52주 고점 −25% 이내)
      - vol_ok: US_ETF/KR_ETF vol_ratio20 >= 1.2, US_MEGA >= 1.5 (데이터 없음이면 False)
      - vcp_tight: 최근 10거래일 평균 (H-L)/C < 직전 20거래일 평균 (H-L)/C
      - no_chase: (close / high20_prev - 1) <= 0.05
      - rs_beat_spy: ret60 - spy_ret60 >= 0
    """
    close = ind["close"]
    sma50, sma150, sma200 = ind["sma50"], ind["sma150"], ind["sma200"]
    h52 = ind["high52w_prev"]
    high20 = ind["high20_prev"]
    vol_ratio = ind["vol_ratio20"]

    finite_150 = all(math.isfinite(v) for v in (close, sma50, sma150, sma200))
    aligned = bool(finite_150 and close > sma50 > sma150 > sma200)
    near_52w = True if h52 is None else bool(close >= h52 * 0.75)
    minervini_stage2 = bool(aligned and ind["sma200_rising"] and near_52w)

    vol_threshold = 1.5 if group == "US_MEGA" else 1.2
    vol_known = vol_ratio is not None and math.isfinite(vol_ratio)
    vol_ok = bool(vol_known and vol_ratio >= vol_threshold)
    half_day_suspect = bool(vol_known and vol_ratio <= 0.6)

    vcp_tight = bool(ind.get("vcp_tight"))
    no_chase = bool(high20 is not None and high20 > 0 and ((close / high20) - 1.0) <= 0.05)
    rs_beat_spy = bool(rs_60d_diff is not None and math.isfinite(rs_60d_diff) and rs_60d_diff >= 0.0)

    checks = {
        "stage2_minervini": minervini_stage2,
        "vol_ok": vol_ok,
        "vcp_tight": vcp_tight,
        "no_chase": no_chase,
        "rs_beat_spy": rs_beat_spy,
    }
    score = sum(1 for v in checks.values() if v)
    return checks, score, minervini_stage2, half_day_suspect, vol_threshold, aligned, near_52w


def compute_grade(
    status: str,
    ind: dict,
    market_ok: bool,
    to_breakout_pct: float | None,
    a_score: int,
    half_day_suspect: bool,
    market_status: str,
) -> tuple[str, str, str]:
    """v3.3 3상태 라벨 (grade, grade_label, grade_reason).

    grade(A/B/C/D)는 하위 호환용 기계 버킷일 뿐 화면에는 쓰지 않는다.
    grade_label 이 최종 3상태 라벨이다:
      - BUY_SIGNAL → "진입 후보" (5관문 점수와 무관 — 점수는 진입·등급을 막지 않는다)
      - STAGE2_WAIT → "돌파 대기"
      - CAUTION_MA50 / BEAR_SKIP → "패스"
    """
    close, sma50, sma150, sma200 = ind["close"], ind["sma50"], ind["sma150"], ind["sma200"]
    vol_ratio = ind["vol_ratio20"]

    if status == "BUY_SIGNAL":
        grade = "A" if a_score == 5 else "B"
        reason = "20일 고가 돌파"
        if half_day_suspect and vol_ratio is not None and math.isfinite(vol_ratio):
            reason += f" · 반장 거래량 의심({vol_ratio:.2f}x)"
        if market_status == "yellow":
            reason += " · 시장 혼조라 관망 우선"
        return grade, SIGNAL_LABELS["BUY_SIGNAL"], reason

    if status == "STAGE2_WAIT":
        tb = to_breakout_pct if (to_breakout_pct is not None and math.isfinite(to_breakout_pct)) else 0.0
        return "C", SIGNAL_LABELS["STAGE2_WAIT"], f"돌파 대기({tb:+.2f}%)"

    if status == "CAUTION_MA50":
        return "D", SIGNAL_LABELS["CAUTION_MA50"], "50일선 이탈"

    finite_150 = all(math.isfinite(v) for v in (close, sma50, sma150, sma200))
    if not market_ok:
        reason = "시장 200일선 아래"
    elif finite_150 and close < sma200:
        reason = "200일선 아래"
    elif finite_150 and not (close > sma50 > sma200):
        reason = "정배열 미달"
    elif not ind["sma200_rising"]:
        reason = "200일선 하락"
    else:
        reason = "관망"
    return "D", SIGNAL_LABELS["BEAR_SKIP"], reason


def write_payload(payload: dict, path: str) -> None:
    """signals.json 저장 — ohlcv60 배열은 한 줄로 압축해 전체 크기를 억제한다."""
    slim = json.loads(json.dumps(payload, ensure_ascii=False))
    markers: dict[str, str] = {}
    for idx, sig in enumerate(slim.get("signals", [])):
        key = f"__OHLCV60_{idx}__"
        markers[key] = json.dumps(sig.get("ohlcv60", []), ensure_ascii=False, separators=(",", ":"))
        sig["ohlcv60"] = key
    text = json.dumps(slim, ensure_ascii=False, indent=2)
    for key, compact in markers.items():
        text = text.replace('"' + key + '"', compact)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
        fh.write("\n")


def build_levels(entry: float, stop_pct: float) -> dict:
    stop_price = entry * (1.0 - stop_pct / 100.0)
    r_per_share = entry - stop_price
    target_3r = entry + 3.0 * r_per_share
    target_6r = entry + 6.0 * r_per_share
    return {
        "stop_pct": r2(stop_pct),
        "stop_price": r2(stop_price),
        "r_per_share": r2(r_per_share),
        "target_3r": r2(target_3r),
        "target_3r_pct": r2((target_3r / entry - 1.0) * 100.0),
        "target_6r": r2(target_6r),
        "target_6r_pct": r2((target_6r / entry - 1.0) * 100.0),
    }


def classify(ind: dict, market_ok: bool) -> str:
    close, sma50, sma200 = ind["close"], ind["sma50"], ind["sma200"]
    if not all(math.isfinite(v) for v in (close, sma50, sma200)):
        return "BEAR_SKIP"
    if close < sma50:
        return "CAUTION_MA50"
    stage2 = close > sma50 > sma200 and ind["sma200_rising"]
    if (not market_ok) or (not stage2):
        return "BEAR_SKIP"
    if ind["close"] > ind["high20_prev"]:
        return "BUY_SIGNAL"
    return "STAGE2_WAIT"


def main() -> int:
    tickers = [u[0] for u in UNIVERSE]
    raw = download_all(tickers)

    # ---- 저장 전 데이터 무결성 검증 (가격/OHLC 이상치·NaN) ----
    ind_by_ticker: dict[str, dict] = {}
    for t in tickers:
        df = raw[t]
        if len(df) < MIN_BARS:
            raise SystemExit(f"[update_signals] {t}: 거래일 {len(df)} < 최소 {MIN_BARS}")
        last = df.iloc[-1]
        try:
            o_, h_, l_, c_ = (float(last["Open"]), float(last["High"]), float(last["Low"]), float(last["Close"]))
        except (TypeError, ValueError):
            raise SystemExit(f"[update_signals] {t}: 최신 OHLC 변환 실패 — 저장 중단")
        if not (all(math.isfinite(x) for x in (o_, h_, l_, c_)) and c_ > 0 and o_ > 0 and h_ >= l_ > 0):
            raise SystemExit(f"[update_signals] {t}: 최신 OHLC 이상치 o={o_} h={h_} l={l_} c={c_} — 저장 중단")
        ind = indicators(df)
        required = ("close", "prev_close", "sma10", "sma20", "sma50", "sma150", "sma200",
                    "high20_prev", "high52w_prev", "atr14", "atr14_pct", "ret60")
        bad = [k for k in required if ind.get(k) is None or not math.isfinite(float(ind[k]))]
        if bad:
            raise SystemExit(f"[update_signals] {t}: 필수 지표 NaN/누락 {bad} — 저장 중단")
        if ind["prev_close"] <= 0:
            raise SystemExit(f"[update_signals] {t}: prev_close 이상치 {ind['prev_close']} — 저장 중단")
        ind_by_ticker[t] = ind

    spy_ret60 = ind_by_ticker["SPY"]["ret60"]

    # 시장 필터 상태 (SPY · KODEX 200)·분산일 카운트 (SPY · QQQ · KODEX 200)
    market_ok_by_index: dict[str, bool] = {}
    dd_by_index: dict[str, dict] = {}
    for t, name in MARKET_INDICES:
        ind = ind_by_ticker[t]
        above = bool(ind["close"] > ind["sma200"])
        market_ok_by_index[t] = above
        dd_counts = distribution_day_counts(raw[t])
        dd_count = int(dd_counts.iloc[-1])
        temp_key, temp_label, temp_desc = dd_temperature(dd_count)
        dd_by_index[t] = {
            "count": dd_count,
            "status": temp_key,
            "label": temp_label,
            "desc": temp_desc,
        }
        print(f"[market] {t}: close={ind['close']:.2f} sma200={ind['sma200']:.2f} "
              f"above={above} dist_days={dd_count}({temp_label})")

    # ---- v3.3 시장 판정: SPY · QQQ 200일선 3단계 (실제 성과가 갈린 핵심 필터만) ----
    spy_above = market_ok_by_index["SPY"]
    qqq_above = market_ok_by_index["QQQ"]
    spy_mkt = ind_by_ticker["SPY"]
    qqq_mkt = ind_by_ticker["QQQ"]
    spy_dist = (spy_mkt["close"] / spy_mkt["sma200"] - 1.0) * 100.0
    qqq_dist = (qqq_mkt["close"] / qqq_mkt["sma200"] - 1.0) * 100.0
    spy_dd_count = dd_by_index["SPY"]["count"]

    if spy_above and qqq_above:
        mkt_status, mkt_label = "green", "정상 진입"
        mkt_units, units_label, units_short, exposure_label = 5, "최대 5유닛", "5", "노출 80~100%"
        mkt_evidence = "SPY·QQQ 모두 200일선 위 — 2010~2026 검증에서 유효했던 경계 조건(혼조 구간 제외)"
        mkt_advice = "규칙대로 최대 5유닛까지"
    elif spy_above and not qqq_above:
        mkt_status, mkt_label = "yellow", "혼조 · 관망"
        mkt_units, units_label, units_short, exposure_label = 1, "0~1유닛", "0~1", "현금 우선"
        mkt_evidence = "17년 혼조장(SPY만 200일선 위) 14트레이드 · 승률 14.3% · 평균 −0.51R · PF 0.44"
        mkt_advice = "신규 진입은 0~1유닛만 · 현금 우선"
    else:
        mkt_status, mkt_label = "red", "현금 휴식"
        mkt_units, units_label, units_short, exposure_label = 0, "0유닛", "0", "현금 100%"
        mkt_evidence = "SPY 200일선 아래 — 2010~2026 검증에서 신규 진입 신호 0건(시장 필터)"
        mkt_advice = "신규 진입 중단 · 현금 100%"

    mkt_detail = (
        f"SPY 200일선 {'위' if spy_above else '아래'} ({spy_dist:+.2f}%) · "
        f"QQQ 200일선 {'위' if qqq_above else '아래'} ({qqq_dist:+.2f}%)"
    )
    mkt_ref_text = f"분산일 {spy_dd_count}회 · 참고 온도계 · 차단 X"

    signals = []
    counts = {"BUY_SIGNAL": 0, "STAGE2_WAIT": 0, "CAUTION_MA50": 0, "BEAR_SKIP": 0}
    grade_counts = {"A": 0, "B": 0, "C": 0, "D": 0}
    signal_counts = {"BUY": 0, "WAIT": 0, "PASS": 0}
    for t, name, group, currency, filter_index in UNIVERSE:
        ind = ind_by_ticker[t]
        market_ok = market_ok_by_index[filter_index]
        status = classify(ind, market_ok)
        counts[status] += 1

        close = ind["close"]
        high20 = ind["high20_prev"]
        # 추천 진입가: 이미 돌파(BUY_SIGNAL)면 최신 종가, 대기(STAGE2_WAIT)면 20일 돌파가.
        # 그 외(이탈·관망)는 참고용으로 최신 종가를 쓴다.
        suggest_entry = high20 if status == "STAGE2_WAIT" else close
        if currency == "KRW":
            suggest_entry = round(suggest_entry)
        else:
            suggest_entry = round(suggest_entry, 2)

        stop_fixed_pct = STOP_FIXED_PCT
        stop_atr_pct = round(ind["stop_atr_pct"], 2)
        # 백테스트 근거: 미국 ETF는 ATR×1.5가 약간 우세, 미국 대형주·한국 ETF는 고정 −8%가 근소 우세.
        if group == "US_ETF":
            rec_pct, stop_basis = stop_atr_pct, "ATR×1.5"
        else:
            rec_pct, stop_basis = stop_fixed_pct, "고정 −8%"

        levels_fixed = build_levels(suggest_entry, stop_fixed_pct)
        levels_atr = build_levels(suggest_entry, stop_atr_pct)
        rec_levels = levels_fixed if stop_basis.startswith("고정") else levels_atr

        to_breakout_pct = (high20 / close - 1.0) * 100.0
        dist_ma50_pct = (close / ind["sma50"] - 1.0) * 100.0 if ind["sma50"] else None
        dist_ma200_pct = (close / ind["sma200"] - 1.0) * 100.0 if ind["sma200"] else None
        change_pct = (
            (close / ind["prev_close"] - 1.0) * 100.0
            if ind["prev_close"] and ind["prev_close"] > 0
            else None
        )
        # 액면분할·API 오염 가드: 일간 변동 ±35% 초과면 저장 자체를 중단(기존 signals.json 보존)
        if change_pct is not None and abs(change_pct) > 35.0:
            raise SystemExit(
                f"[update_signals] {t}: change_pct {change_pct:+.2f}%가 ±35% 초과 — "
                "액면분할/데이터 오염 의심, 저장 중단(기존 signals.json 보존)"
            )

        ret60 = ind["ret60"]
        rs_60d_diff = round(ret60 - spy_ret60, 2) if (ret60 is not None and spy_ret60 is not None) else None
        a_checks, a_score, minervini_stage2, half_day_suspect, vol_threshold, aligned, near_52w = compute_a_checks(
            status, ind, group, rs_60d_diff
        )
        grade, grade_label, grade_reason = compute_grade(
            status, ind, market_ok, to_breakout_pct,
            a_score, half_day_suspect, mkt_status,
        )
        grade_counts[grade] += 1
        signal_state = SIGNAL_STATE[status]
        signal_label = SIGNAL_LABELS[status]
        signal_note = "혼조 · 관망 우선" if (status == "BUY_SIGNAL" and mkt_status == "yellow") else None
        signal_counts[signal_state] += 1

        signals.append(
            {
                "ticker": t,
                "name": name,
                "group": group,
                "group_label": GROUP_LABELS[group],
                "currency": currency,
                "market_index": filter_index,
                "market_ok": bool(market_ok),
                "as_of": ind["as_of"],
                "price": r2(close),
                "change_pct": r2(change_pct),
                "sma10": r2(ind["sma10"]),
                "sma20": r2(ind["sma20"]),
                "sma50": r2(ind["sma50"]),
                "sma150": r2(ind["sma150"]),
                "sma200": r2(ind["sma200"]),
                "sma200_rising": ind["sma200_rising"],
                "high20_prev": r2(high20),
                "high52w_prev": r2(ind["high52w_prev"]),
                "to_high52w_pct": r2((ind["high52w_prev"] / close - 1.0) * 100.0) if ind["high52w_prev"] else None,
                "breakout_52w": ind["breakout_52w"],
                "vol_ratio20": r2(ind["vol_ratio20"]),
                "vol_surge": ind["vol_surge"],
                "vol_ok": a_checks["vol_ok"],
                "half_day_suspect": half_day_suspect,
                "to_breakout_pct": r2(to_breakout_pct),
                "dist_ma50_pct": r2(dist_ma50_pct),
                "dist_ma200_pct": r2(dist_ma200_pct),
                "atr14": r2(ind["atr14"]),
                "atr14_pct": r2(ind["atr14_pct"]),
                "stop_fixed_pct": stop_fixed_pct,
                "stop_atr_pct": stop_atr_pct,
                "stop_recommended_pct": r2(rec_pct),
                "stop_basis": stop_basis,
                "suggest_entry": suggest_entry,
                "levels_fixed8": levels_fixed,
                "levels_atr15": levels_atr,
                "levels_recommended": rec_levels,
                "status": status,
                "status_label": STATUS_LABELS[status],
                "signal_state": signal_state,
                "signal_label": signal_label,
                "signal_note": signal_note,
                "ret60": r2(ret60),
                "rs_60d_diff": r2(rs_60d_diff) if rs_60d_diff is not None else None,
                "a_checks": a_checks,
                "a_score": a_score,
                "minervini_stage2": minervini_stage2,
                "cluster": CLUSTERS.get(t),
                "cluster_warning": None,
                "grade": grade,
                "grade_label": grade_label,
                "grade_reason": grade_reason,
                "ohlcv60": build_ohlcv60(raw[t], currency, t),
            }
        )

    # 동일 테마 중복 쏠림 경고: 같은 cluster 안에 BUY_SIGNAL이 2개 이상이면 cluster_warning 부여
    cluster_buy_counts: dict[str, int] = {}
    for s in signals:
        c = s.get("cluster")
        if c and s["status"] == "BUY_SIGNAL":
            cluster_buy_counts[c] = cluster_buy_counts.get(c, 0) + 1
    for s in signals:
        c = s.get("cluster")
        if c and s["status"] == "BUY_SIGNAL" and cluster_buy_counts.get(c, 0) >= 2:
            s["cluster_warning"] = (
                f"{c} 동일 테마 돌파 {cluster_buy_counts[c]}개 동시 — 중복 쏠림 주의"
            )

    market = []
    for t, name in MARKET_INDICES:
        ind = ind_by_ticker[t]
        market.append(
            {
                "ticker": t,
                "name": name,
                "currency": "USD" if t in ("SPY", "QQQ") else "KRW",
                "as_of": ind["as_of"],
                "price": r2(ind["close"]),
                "sma50": r2(ind["sma50"]),
                "sma200": r2(ind["sma200"]),
                "above_sma200": market_ok_by_index[t],
                "dist_ma200_pct": r2((ind["close"] / ind["sma200"] - 1.0) * 100.0),
                "sma200_rising": ind["sma200_rising"],
                "dist_days": dd_by_index[t],
            }
        )

    # ---- v3.3 시장 판정 dict (3단계 + 근거 + 분산일 참고 온도계) ----
    market_signals = {
        "version": "v3.3",
        "status": mkt_status,
        "label": mkt_label,
        "detail": mkt_detail,
        "spy_above_sma200": bool(spy_above),
        "qqq_above_sma200": bool(qqq_above),
        "recommended_units": mkt_units,
        "units_label": units_label,
        "units_short": units_short,
        "exposure_label": exposure_label,
        "evidence": mkt_evidence,
        "advice": mkt_advice,
        "reference": {
            "spy_dist_days": spy_dd_count,
            "text": mkt_ref_text,
        },
        "summary": f"{mkt_label} → {units_label} · {exposure_label}",
    }

    newest_as_of = max(s["as_of"] for s in signals)
    us_dates = [s["as_of"] for s in signals if s["currency"] == "USD"]
    kr_dates = [s["as_of"] for s in signals if s["currency"] == "KRW"]
    latest_us_date = max(us_dates) if us_dates else None
    latest_kr_date = max(kr_dates) if kr_dates else None

    payload = {
        "schema_version": 1,
        "strategy": "추세전략 · 3R 돌파 신호 (v3.3)",
        "generated_at": datetime.now(KST).isoformat(timespec="seconds"),
        "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "data_source": "Yahoo Finance via yfinance (auto_adjust=True)",
        "data_verified": True,
        "latest_trading_date": newest_as_of,
        "latest_us_date": latest_us_date,
        "latest_kr_date": latest_kr_date,
        "rules": {
            "market_filter": "v3.3 3단계 (SPY·QQQ 200일선): 🟢 정상 진입=둘 다 위(최대 5유닛·노출 80~100%) / 🟡 혼조·관망=SPY만 위(0~1유닛·현금 우선) / 🔴 현금 휴식=SPY 아래(0유닛·현금 100%)",
            "entry": "Close > SMA50 > SMA200 AND SMA200 상승 AND Close > 직전 20일 고가",
            "stop": "고정 −8% 또는 ATR14×1.5 (5~10% 클램프)",
            "exit": "+3R 절반 익절 + 본전 스톱, 잔량은 +6R 또는 50일선 종가 이탈",
            "distribution_days": "참고 온도계로만 표시 (차단 X · 0~2회가 더 좋다는 근거 없음)",
            "signal_labels": "BUY_SIGNAL → 진입 후보(혼조장이면 '혼조 · 관망 우선' 병기) / STAGE2_WAIT → 돌파 대기 / CAUTION_MA50·BEAR_SKIP → 패스",
            "gates": "5관문(정배열·거래량·수축·추격X·RS)은 참고 지표로만 표시 — 진입·등급 차단에 쓰지 않음 (17년 절제: A급 5/5 0.26R < Base 0.41R)",
        },
        "market": market,
        "market_signals": market_signals,
        "counts": counts,
        "counts_by_grade": grade_counts,
        "counts_by_signal": signal_counts,
        "signals": signals,
    }

    # ---- 파일 쓰기 직전 수식·집계 assert 검수 ----
    assert sum(counts.values()) == len(signals), f"counts 합계 {sum(counts.values())} != {len(signals)}"
    assert sum(grade_counts.values()) == len(signals), f"counts_by_grade 합계 {sum(grade_counts.values())} != {len(signals)}"
    assert sum(signal_counts.values()) == len(signals), f"counts_by_signal 합계 {sum(signal_counts.values())} != {len(signals)}"
    assert market_signals["recommended_units"] in (0, 1, 5), "recommended_units 값이 이상함"
    assert market_signals["status"] in ("green", "yellow", "red"), "market_signals.status 값이 이상함"
    if market_signals["status"] == "green":
        assert market_signals["spy_above_sma200"] and market_signals["qqq_above_sma200"] and market_signals["recommended_units"] == 5, "green 조건 불일치"
    elif market_signals["status"] == "yellow":
        assert market_signals["spy_above_sma200"] and not market_signals["qqq_above_sma200"] and market_signals["recommended_units"] == 1, "yellow 조건 불일치"
    else:
        assert not market_signals["spy_above_sma200"] and market_signals["recommended_units"] == 0, "red 조건 불일치"
    assert sorted(signals[0]["a_checks"].keys()) == sorted(GATE_LABELS.keys()), "a_checks 키 불일치"
    for s in signals:
        assert all(isinstance(v, bool) for v in s["a_checks"].values()), f"{s['ticker']}: a_checks 타입 오류"
        assert s["a_score"] == sum(1 for v in s["a_checks"].values() if v), f"{s['ticker']}: a_score 불일치"
        assert s["signal_label"] == SIGNAL_LABELS[s["status"]], f"{s['ticker']}: signal_label 불일치"
        assert s["signal_state"] == SIGNAL_STATE[s["status"]], f"{s['ticker']}: signal_state 불일치"
        expect_note = "혼조 · 관망 우선" if (s["status"] == "BUY_SIGNAL" and market_signals["status"] == "yellow") else None
        assert s["signal_note"] == expect_note, f"{s['ticker']}: signal_note 불일치"
        if s["status"] == "BUY_SIGNAL":
            assert market_signals["status"] in ("green", "yellow"), f"{s['ticker']}: red 시장에서 진입 후보 오류"
        lv = s["levels_recommended"]
        assert lv["stop_price"] < s["suggest_entry"] < lv["target_3r"] < lv["target_6r"], (
            f"{s['ticker']}: R 레벨 순서 오류 stop={lv['stop_price']} entry={s['suggest_entry']} "
            f"3R={lv['target_3r']} 6R={lv['target_6r']}"
        )
        if s["grade"] == "A":
            assert s["status"] == "BUY_SIGNAL" and s["a_score"] == 5, f"{s['ticker']}: A등급 조건 위반"
        elif s["grade"] == "B":
            assert s["status"] == "BUY_SIGNAL" and s["a_score"] < 5, f"{s['ticker']}: B등급 조건 위반"
        elif s["grade"] == "C":
            assert s["status"] == "STAGE2_WAIT", f"{s['ticker']}: C등급 조건 위반"
        elif s["grade"] == "D":
            assert s["status"] in ("CAUTION_MA50", "BEAR_SKIP"), f"{s['ticker']}: D등급 조건 위반"
        else:
            raise AssertionError(f"{s['ticker']}: 알 수 없는 grade {s['grade']}")

    write_payload(payload, OUT_PATH)
    size_kb = os.path.getsize(OUT_PATH) / 1024.0

    print(f"[update_signals] wrote {OUT_PATH} ({size_kb:.1f} KB) · tickers={len(signals)} "
          f"· latest_trading_date={newest_as_of} (US {latest_us_date} / KR {latest_kr_date}) "
          f"· counts={counts} · signals={signal_counts}")
    print(f"[market_signals] {market_signals['status']} {market_signals['label']} → {units_label} · {exposure_label} "
          f"· {mkt_detail} · {mkt_ref_text}")
    for s in signals:
        checks_txt = "".join("O" if s["a_checks"][k] else "X" for k in GATE_LABELS)
        print(f"  {s['ticker']:<11} {s['status']:<12} {s['signal_label']:<5} note={s['signal_note']} [{checks_txt} {s['a_score']}/5]({s['grade_reason']}) "
              f"close={s['price']} to_breakout={s['to_breakout_pct']}% stop={s['stop_recommended_pct']}%({s['stop_basis']}) "
              f"3R={s['levels_recommended']['target_3r']} 6R={s['levels_recommended']['target_6r']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
