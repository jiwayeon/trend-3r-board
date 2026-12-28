#!/usr/bin/env python3
"""signals.json을 읽어 텔레그램 브리핑 메시지를 발송한다 (v3.3 시장 판정 · 진입 후보/돌파 대기/패스).

필요 환경변수 (GitHub Actions Secrets):
  - TELEGRAM_BOT_TOKEN
  - TELEGRAM_CHAT_ID
  - ACCOUNT_USD (선택, 기본값 10000)
  - BASE_R_PCT (선택, 기본값 1.0)
  - APP_URL (선택, 기본값 https://jiwayeon.github.io/trend-3r-board/)

둘 중 하나라도 비어 있으면 오류 없이 조용히 건너뛴다.
"""
from __future__ import annotations

import json
import math
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SIGNALS_PATH = os.path.join(ROOT, "signals.json")


def fmt_usd(v: float | None) -> str:
    if v is None:
        return "-"
    return f"${v:,.2f}"


def market_banner_and_unit(data: dict) -> tuple[str, str, int, str]:
    """(배너, 상태 이모지, 권장 상한 유닛, 상세 노트) — v3.3 SPY·QQQ 200일선 3단계."""
    ms = data.get("market_signals")
    if isinstance(ms, dict) and ms.get("status") in ("green", "yellow", "red"):
        status = ms["status"]
        emoji = {"green": "🟢", "yellow": "🟡", "red": "🔴"}[status]
        units_max = int(ms.get("recommended_units") or 0)
        units_label = ms.get("units_label") or f"{units_max}유닛"
        exposure = ms.get("exposure_label") or "-"
        banner = f"{emoji} {ms.get('label', '')} → {units_label} · {exposure}"
        parts = []
        if ms.get("detail"):
            parts.append(ms["detail"])
        if ms.get("evidence"):
            parts.append("근거: " + ms["evidence"])
        ref = ms.get("reference") or {}
        if ref.get("text"):
            parts.append(ref["text"])
        note = " · ".join(parts) if parts else (ms.get("advice") or "-")
        return banner, emoji, units_max, note

    # 옛 스냅샷( market_signals 없음) 호환: SPY·QQQ 200일선 기준으로 직접 판정
    market_map = {m["ticker"]: m for m in data.get("market", [])}
    spy = market_map.get("SPY")
    qqq = market_map.get("QQQ")
    spy_ok = bool(spy and spy.get("above_sma200"))
    qqq_ok = bool(qqq and qqq.get("above_sma200"))
    spy_dd = spy["dist_days"]["count"] if spy and spy.get("dist_days") else None
    if spy_ok and qqq_ok:
        return "🟢 정상 진입 → 최대 5유닛 · 노출 80~100%", "🟢", 5, "SPY·QQQ 모두 200일선 위"
    if spy_ok and not qqq_ok:
        return "🟡 혼조 · 관망 → 0~1유닛 · 현금 우선", "🟡", 1, (
            "SPY 200일선 위 · QQQ 200일선 아래 · 17년 혼조장 승률 14.3% · 평균 −0.51R"
        )
    ref_txt = f" · 분산일 {spy_dd}회 · 참고 온도계 · 차단 X" if spy_dd is not None else ""
    return "🔴 현금 휴식 → 0유닛 · 현금 100%", "🔴", 0, "SPY 200일선 아래 — 신규 진입 중단" + ref_txt


def build_message(data: dict, account_usd: float, base_r_pct: float, app_url: str) -> str:
    now_kst = datetime.now(KST)
    wd = "월화수목금토일"[now_kst.weekday()]
    as_of = data.get("latest_us_date") or data.get("latest_trading_date", "-")
    counts = data.get("counts", {})
    signals = data.get("signals", [])
    market_map = {m["ticker"]: m for m in data.get("market", [])}

    banner, _, rec_unit, unit_note = market_banner_and_unit(data)
    unit_risk_usd = account_usd * (base_r_pct / 100.0) * (rec_unit / 5.0) if rec_unit > 0 else 0.0

    spy_m = market_map.get("SPY")
    qqq_m = market_map.get("QQQ")
    kr_m = market_map.get("069500.KS")

    n_buy = sum(1 for s in signals if s.get("status") == "BUY_SIGNAL")
    n_wait = sum(1 for s in signals if s.get("status") == "STAGE2_WAIT")
    n_pass = sum(1 for s in signals if s.get("status") in ("CAUTION_MA50", "BEAR_SKIP"))

    lines = [
        f"📈 추세전략 DAILY BRIEF (v3.3)",
        f"{now_kst.strftime('%Y-%m-%d')} ({wd}) · {now_kst.strftime('%H:%M')} KST",
        "",
        f"🚦 시장 판정: {banner}",
        f"{unit_note}",
        f"{len(signals)}종목: 진입 후보 {n_buy} · 돌파 대기 {n_wait} · 패스 {n_pass}"
        f" (50일선 이탈 {counts.get('CAUTION_MA50', 0)} · 관망 {counts.get('BEAR_SKIP', 0)})",
    ]
    if data.get("latest_us_date") or data.get("latest_kr_date"):
        dparts = []
        if data.get("latest_us_date"):
            dparts.append(f"미국 {data['latest_us_date']} 종가")
        if data.get("latest_kr_date"):
            dparts.append(f"한국 {data['latest_kr_date']} 종가")
        lines.append("기준일: " + " · ".join(dparts) + (" · 데이터 검증됨" if data.get("data_verified") else ""))
    lines += [
        "",
        "📊 지수 온도계",
    ]
    if spy_m:
        dd = spy_m["dist_days"]
        pos = "위" if spy_m["above_sma200"] else "아래"
        lines.append(f"· SPY {fmt_usd(spy_m['price'])} (200일선 {pos} {spy_m['dist_ma200_pct']:+.2f}% · 분산일 {dd['count']}회 {dd['label']})")
    if qqq_m:
        dd = qqq_m["dist_days"]
        pos = "위" if qqq_m["above_sma200"] else "아래"
        lines.append(f"· QQQ {fmt_usd(qqq_m['price'])} (200일선 {pos} {qqq_m['dist_ma200_pct']:+.2f}% · 분산일 {dd['count']}회 {dd['label']})")
    if kr_m:
        pos = "위" if kr_m["above_sma200"] else "아래"
        lines.append(f"· KODEX 200 {kr_m['price']:,.0f}원 (200일선 {pos} {kr_m['dist_ma200_pct']:+.1f}%)")

    # 미국 1배 현물 ETF 돌파 신호 우선 표기
    buys_etf = [s for s in signals if s["status"] == "BUY_SIGNAL" and s["group"] == "US_ETF"]
    waits_etf = [s for s in signals if s["status"] == "STAGE2_WAIT" and s["group"] == "US_ETF"]
    waits_etf.sort(key=lambda x: x.get("to_breakout_pct") if x.get("to_breakout_pct") is not None else 999)

    lines.append("")
    lines.append(f"🎯 미국 ETF 진입 후보 ({len(buys_etf)}개)")
    if not buys_etf:
        lines.append("· 오늘 신규 돌파 없음 (현금 유지)")
    else:
        for s in buys_etf:
            lv = s["levels_recommended"]
            vr = s.get("vol_ratio20")
            vol_tag = f" 🔥거래량 {vr:.2f}x" if s.get("vol_surge") else (f" · 거래량 {vr:.2f}x" if vr is not None else "")
            h52_tag = " · 52주고가돌파!" if s.get("breakout_52w") else ""
            tag = s.get("signal_label") or "진입 후보"
            if s.get("signal_note"):
                tag += " · " + s["signal_note"]
            warn_tag = " ⚠️ 중복 테마 주의" if s.get("cluster_warning") else ""
            reason = s.get("grade_reason")
            reason_line = f"\n  근거: {reason}" if reason else ""

            qty_str = ""
            if rec_unit > 0 and lv.get("r_per_share"):
                qty = math.floor(unit_risk_usd / lv["r_per_share"])
                if qty > 0:
                    invest = qty * s["price"]
                    qty_str = f"\n  ${account_usd:,.0f}·{rec_unit}유닛(${unit_risk_usd:,.0f}): {qty}주 (${invest:,.0f})"

            lines.append(
                f"· [{tag}] {s['ticker']} {fmt_usd(s['price'])}{vol_tag}{h52_tag}{warn_tag}"
                f"{reason_line}\n"
                f"  손절 -{lv['stop_pct']:.1f}% ({fmt_usd(lv['stop_price'])}) · +3R {fmt_usd(lv['target_3r'])} · +6R {fmt_usd(lv['target_6r'])}"
                f"{qty_str}"
            )

    if waits_etf:
        lines.append("")
        lines.append("👀 돌파 대기 미국 섹터 (상위 4)")
        for s in waits_etf[:4]:
            tb = s.get("to_breakout_pct")
            tb_txt = f"+{tb:.2f}%" if tb is not None else "-"
            lines.append(f"· {s['name']} {fmt_usd(s['price'])} (돌파까지 {tb_txt})")

    lines.extend([
        "",
        "※ 5관문(정배열·거래량·수축·추격X·RS)은 참고 지표로만 표시합니다 (진입·등급 차단 X).",
        f"미국장 {as_of} 종가 기준 · 자동 주문 없음",
        f"앱: {app_url}",
    ])
    return "\n".join(lines)


def send_telegram(token: str, chat_id: str, text: str) -> None:
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    data = urllib.parse.urlencode(
        {
            "chat_id": chat_id,
            "text": text,
            "disable_web_page_preview": "true",
        }
    ).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST")
    with urllib.request.urlopen(req, timeout=20) as resp:
        body = json.loads(resp.read().decode("utf-8"))
        if not body.get("ok"):
            raise RuntimeError(f"Telegram API error: {body}")


def main() -> int:
    with open(SIGNALS_PATH, "r", encoding="utf-8") as fh:
        data = json.load(fh)

    account_usd = float(os.environ.get("ACCOUNT_USD") or 10000)
    base_r_pct = float(os.environ.get("BASE_R_PCT") or 1.0)
    app_url = os.environ.get("APP_URL") or "https://jiwayeon.github.io/trend-3r-board/"
    msg = build_message(data, account_usd, base_r_pct, app_url)

    if "--dry-run" in sys.argv:
        print(msg)
        return 0

    token = (os.environ.get("TELEGRAM_BOT_TOKEN") or "").strip()
    chat_id = (os.environ.get("TELEGRAM_CHAT_ID") or "").strip()
    if not token or not chat_id:
        print("[send_telegram] TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID not set; skipping.")
        return 0

    try:
        send_telegram(token, chat_id, msg)
        print("[send_telegram] sent successfully.")
    except (urllib.error.URLError, RuntimeError) as exc:
        print(f"[send_telegram] failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
