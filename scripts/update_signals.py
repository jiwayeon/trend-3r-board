#!/usr/bin/env python3
"""오늘의 추세 신호(signals.json) 생성 스크립트.

확정 전략: "깡토 × 올투 3R 추세 돌파" (2026-12-27, 288회 백테스트)
  - 시장 필터: 지수(미국 SPY / 한국 KODEX 200) > 200일선
  - 진입: Close > SMA50 > SMA200, SMA200 우상향, Close > 직전 20거래일 고가
  - 손절: 고정 −8% 또는 ATR14 × 1.5 (5~10% 클램프)
  - 익절: +3R에서 절반 익절 + 본전 스톱, 잔량은 +6R 또는 50일선 종가 이탈
  - 분산일(25거래일 카운트)은 차단 규칙이 아니라 시장 온도계 배지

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

STATUS_LABELS = {
    "BUY_SIGNAL": "돌파 진입",
    "STAGE2_WAIT": "상승 대기",
    "CAUTION_MA50": "50일선 이탈",
    "BEAR_SKIP": "관망",
}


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
    """(등급 키, 라벨, 설명) — 차단이 아닌 온도계."""
    if count >= 6:
        return "danger", "위험", "분산일 6회+ · 신규 매수 비중 대폭 축소"
    if count >= 4:
        return "warning", "경고", "차단 X, 비중 유의"
    if count == 3:
        return "caution", "주의", "훈련된 종목만 소량"
    return "healthy", "건강", "정상 진입 가능"


def indicators(df: pd.DataFrame) -> dict:
    close = df["Close"].astype(float)
    high = df["High"].astype(float)
    low = df["Low"].astype(float)
    prev_close = close.shift(1)

    sma10 = close.rolling(10).mean()
    sma20 = close.rolling(20).mean()
    sma50 = close.rolling(50).mean()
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

    v_cur = float(vol.iloc[i]) if math.isfinite(float(vol.iloc[i])) else 0.0
    v_avg = float(vol_avg20_prev.iloc[i]) if math.isfinite(float(vol_avg20_prev.iloc[i])) else 0.0
    vol_ratio20 = (v_cur / v_avg) if v_avg > 0 else None
    h52 = float(high52w_prev.iloc[i]) if math.isfinite(float(high52w_prev.iloc[i])) else None

    out = {
        "bar_index": i,
        "bars": len(df),
        "as_of": df.index[i].strftime("%Y-%m-%d"),
        "close": float(close.iloc[i]),
        "prev_close": float(close.iloc[i - 1]) if i >= 1 else None,
        "sma10": float(sma10.iloc[i]),
        "sma20": float(sma20.iloc[i]),
        "sma50": float(sma50.iloc[i]),
        "sma200": float(sma200.iloc[i]),
        "sma200_prev20": float(sma200.iloc[j]) if j >= 0 and math.isfinite(sma200.iloc[j]) else None,
        "high20_prev": float(high20_prev.iloc[i]),
        "high52w_prev": h52,
        "vol_ratio20": vol_ratio20,
        "vol_surge": bool(vol_ratio20 is not None and vol_ratio20 >= 1.5),
        "breakout_52w": bool(h52 is not None and float(close.iloc[i]) > h52),
        "atr14": float(atr14.iloc[i]),
    }
    out["sma200_rising"] = bool(
        out["sma200_prev20"] is not None and out["sma200"] > out["sma200_prev20"]
    )
    out["atr14_pct"] = out["atr14"] / out["close"] * 100.0
    out["stop_atr_pct"] = min(ATR_CLAMP_HI, max(ATR_CLAMP_LO, ATR_MULT * out["atr14_pct"]))
    return out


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

    ind_by_ticker: dict[str, dict] = {}
    for t in tickers:
        df = raw[t]
        if len(df) < MIN_BARS:
            raise SystemExit(f"[update_signals] {t}: 거래일 {len(df)} < 최소 {MIN_BARS}")
        ind = indicators(df)
        vals = [ind[k] for k in ("close", "sma50", "sma200", "high20_prev", "atr14", "atr14_pct")]
        if not all(v is not None and math.isfinite(v) for v in vals):
            raise SystemExit(f"[update_signals] {t}: 지표 계산 불가(NaN)")
        ind_by_ticker[t] = ind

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

    signals = []
    counts = {"BUY_SIGNAL": 0, "STAGE2_WAIT": 0, "CAUTION_MA50": 0, "BEAR_SKIP": 0}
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
                "price": r2(close) if currency == "USD" else r2(close),
                "change_pct": r2(change_pct),
                "sma10": r2(ind["sma10"]),
                "sma20": r2(ind["sma20"]),
                "sma50": r2(ind["sma50"]),
                "sma200": r2(ind["sma200"]),
                "sma200_rising": ind["sma200_rising"],
                "high20_prev": r2(high20),
                "high52w_prev": r2(ind["high52w_prev"]),
                "to_high52w_pct": r2((ind["high52w_prev"] / close - 1.0) * 100.0) if ind["high52w_prev"] else None,
                "breakout_52w": ind["breakout_52w"],
                "vol_ratio20": r2(ind["vol_ratio20"]),
                "vol_surge": ind["vol_surge"],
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
            }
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

    newest_as_of = max(s["as_of"] for s in signals)
    payload = {
        "schema_version": 1,
        "strategy": "깡토 × 올투 3R 추세 돌파 (v3.0)",
        "generated_at": datetime.now(KST).isoformat(timespec="seconds"),
        "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "data_source": "Yahoo Finance via yfinance (auto_adjust=True)",
        "latest_trading_date": newest_as_of,
        "rules": {
            "market_filter": "지수(SPY / KODEX 200) > SMA200",
            "entry": "Close > SMA50 > SMA200 AND SMA200 상승 AND Close > 직전 20일 고가",
            "stop": "고정 −8% 또는 ATR14×1.5 (5~10% 클램프)",
            "exit": "+3R 절반 익절 + 본전 스톱, 잔량은 +6R 또는 50일선 종가 이탈",
            "distribution_days": "온도계 배지로만 사용 (차단 X) · 0~2 건강 / 3 주의 / 4~5 경고 / 6+ 위험",
        },
        "market": market,
        "counts": counts,
        "signals": signals,
    }

    with open(OUT_PATH, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)
        fh.write("\n")

    print(f"[update_signals] wrote {OUT_PATH} · tickers={len(signals)} "
          f"· latest_trading_date={newest_as_of} · counts={counts}")
    for s in signals:
        print(f"  {s['ticker']:<11} {s['status']:<12} close={s['price']} "
              f"to_breakout={s['to_breakout_pct']}% stop={s['stop_recommended_pct']}%({s['stop_basis']}) "
              f"3R={s['levels_recommended']['target_3r']} 6R={s['levels_recommended']['target_6r']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
