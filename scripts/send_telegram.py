#!/usr/bin/env python3
"""signals.json을 읽어 TURSHIN 70 스타일의 텔레그램 브리핑 메시지를 발송한다.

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


def market_banner_and_unit(data: dict) -> tuple[str, int, str]:
    # v3.2: 장기/단기 이중 신호등 + 권장 상한 유닛/노출%
    ms = data.get("market_signals")
    if isinstance(ms, dict) and isinstance(ms.get("long"), dict) and isinstance(ms.get("short"), dict):
        long_ = ms["long"]
        short_ = ms["short"]
        emoji = {"green": "🟢", "yellow": "🟡", "red": "🔴"}
        le = emoji.get(long_.get("status"), "🟡")
        se = emoji.get(short_.get("status"), "🟡")
        units_max = int(ms.get("recommended_units") or 0)
        units_label = ms.get("units_label") or f"{units_max}유닛"
        exposure = ms.get("exposure_label") or "-"
        banner = f"장기 {le} {long_.get('label', '')} · 단기 {se} {short_.get('label', '')}"
        note = (f"권장 상한 {units_label} · 노출 {exposure} "
                f"({long_.get('detail', '')} / {short_.get('detail', '')})")
        return banner, units_max, note

    market_map = {m["ticker"]: m for m in data.get("market", [])}
    spy = market_map.get("SPY")
    qqq = market_map.get("QQQ")
    counts = data.get("counts", {})
    total = sum(counts.values()) or 1
    weak_ratio = (counts.get("CAUTION_MA50", 0) + counts.get("BEAR_SKIP", 0)) / total

    spy_ok = bool(spy and spy.get("above_sma200"))
    qqq_ok = bool(qqq and qqq.get("above_sma200"))
    spy_dd = spy["dist_days"]["count"] if spy else 99

    if (not spy_ok) or spy_dd >= 6:
        return "🔴 현금 휴식 (약세장)", 0, "신규 진입 중단 · 현금 대기"
    if spy_dd in (4, 5):
        return "🟡 소량·관망 (혼조장 · 분산일 경고)", 2, "권장 1~2유닛 · 보수적 대응"
    if spy_ok and qqq_ok and spy_dd <= 2 and weak_ratio < 0.60:
        return "🟢 본격 진입 (강세장)", 5, "최대 5유닛 (내 성적 유닛과 낮은 쪽)"
    if spy_dd == 3:
        return "🟡 소량·관망 (혼조장)", 3, "권장 3유닛 · 가볍게/관망 우선"
    return "🟡 소량·관망 (혼조장)", 3, "권장 3유닛 이하 · 현금 우선"


def build_message(data: dict, account_usd: float, base_r_pct: float, app_url: str) -> str:
    now_kst = datetime.now(KST)
    wd = "월화수목금토일"[now_kst.weekday()]
    as_of = data.get("latest_us_date") or data.get("latest_trading_date", "-")
    counts = data.get("counts", {})
    signals = data.get("signals", [])
    market_map = {m["ticker"]: m for m in data.get("market", [])}

    banner, rec_unit, unit_note = market_banner_and_unit(data)
    unit_risk_usd = account_usd * (base_r_pct / 100.0) * (rec_unit / 5.0) if rec_unit > 0 else 0.0

    spy_m = market_map.get("SPY")
    qqq_m = market_map.get("QQQ")
    kr_m = market_map.get("069500.KS")

    lines = [
        f"📈 추세전략 DAILY BRIEF",
        f"{now_kst.strftime('%Y-%m-%d')} ({wd}) · {now_kst.strftime('%H:%M')} KST",
        "",
        f"🚦 시장 판정: {banner}",
        f"{unit_note}",
        f"37종목: 돌파 {counts.get('BUY_SIGNAL', 0)} · 대기 {counts.get('STAGE2_WAIT', 0)} · 이탈 {counts.get('CAUTION_MA50', 0)} · 관망 {counts.get('BEAR_SKIP', 0)}",
    ]
    cbg = data.get("counts_by_grade")
    if isinstance(cbg, dict):
        lines.append(f"등급: A급 {cbg.get('A', 0)} · B급 {cbg.get('B', 0)} · C급 {cbg.get('C', 0)} · D급 {cbg.get('D', 0)}")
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

    spy_ok = bool(spy_m and spy_m.get("above_sma200"))
    qqq_ok = bool(qqq_m and qqq_m.get("above_sma200"))
    spy_dd_ok = bool(spy_m and spy_m["dist_days"]["count"] <= 2)

    lines.append("")
    lines.append(f"🎯 미국 ETF 돌파 신호 ({len(buys_etf)}개)")
    if not buys_etf:
        lines.append("· 오늘 신규 돌파 없음 (현금 유지)")
    else:
        for s in buys_etf:
            lv = s["levels_recommended"]
            vr = s.get("vol_ratio20")
            vol_tag = f" 🔥거래량 {vr:.2f}x" if s.get("vol_surge") else (f" · 거래량 {vr:.2f}x" if vr is not None else "")
            h52_tag = " · 52주고가돌파!" if s.get("breakout_52w") else ""
            near52 = (s.get("to_high52w_pct") is not None and s["to_high52w_pct"] <= 10.0) or s.get("breakout_52w")
            g_field = s.get("grade")
            if g_field in ("A", "B"):
                grade = g_field + "급"
            else:
                grade = "A급" if (spy_ok and qqq_ok and spy_dd_ok and near52 and s.get("vol_surge")) else "B급"
            warn_tag = " ⚠️ 중복 테마 주의" if s.get("cluster_warning") else ""
            reason = s.get("grade_reason")
            reason_line = f"\n  사유: {reason}" if reason else ""

            qty_str = ""
            if rec_unit > 0 and lv.get("r_per_share"):
                qty = math.floor(unit_risk_usd / lv["r_per_share"])
                if qty > 0:
                    invest = qty * s["price"]
                    qty_str = f"\n  ${account_usd:,.0f}·{rec_unit}유닛(${unit_risk_usd:,.0f}): {qty}주 (${invest:,.0f})"

            lines.append(
                f"· [{grade}] {s['ticker']} {fmt_usd(s['price'])}{vol_tag}{h52_tag}{warn_tag}"
                f"{reason_line}\n"
                f"  손절 -{lv['stop_pct']:.1f}% ({fmt_usd(lv['stop_price'])}) · +3R {fmt_usd(lv['target_3r'])} · +6R {fmt_usd(lv['target_6r'])}"
                f"{qty_str}"
            )

    if waits_etf:
        lines.append("")
        lines.append("👀 돌파 직전 미국 섹터 (상위 4)")
        for s in waits_etf[:4]:
            tb = s.get("to_breakout_pct")
            tb_txt = f"+{tb:.2f}%" if tb is not None else "-"
            lines.append(f"· {s['name']} {fmt_usd(s['price'])} (돌파까지 {tb_txt})")

    lines.extend([
        "",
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
