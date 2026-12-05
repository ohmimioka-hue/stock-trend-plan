import json
from pathlib import Path
import numpy as np
import pandas as pd
import streamlit as st
import yfinance as yf

st.set_page_config(
    page_title="米国個別株33銘柄 売買＆損益管理",
    layout="centered",
    initial_sidebar_state="collapsed",
)

st.markdown("### 米国個別株33銘柄 売買＆損益管理")
st.caption("LONG限定・SPY 200MA・20日騰落>2%・Risk 0.85%・EMA30撤退・上限2枠")

with st.expander("📋 実戦ステップ＆運用ルール（必ず守る基準）", expanded=False):
  st.markdown("""
  **【資金配分の原則】**
  * 50万円ずつ均等に割るのではなく、**1R（許容損失 0.85%＝100万円で8,500円）**から逆算した株数で買う。
  * 同時保有は**最大2枠**。空き枠があっても、シグナルが出ない日は現金のまま待つ。

  **【100万円への段階的ステップ】**
  1. **準備：** 生活防衛資金と完全に分け、逆指値・撤退注文の操作を確認する。
  2. **スモールスタート（1〜2ヶ月）：** 資金20〜30万円相当（または1Rを2,500〜3,000円程度）の極小ロットで、発注・約定ズレ・損切りに慣れる。
  3. **段階引き上げ（10〜15トレード後）：** ルール通りに執行できたら、50万円基準 → **100万円基準（1R＝8,500円）**へ移行する。
  4. **点検（日次・週次・月次）：** 朝3分のチェックでシグナルがなければすぐ閉じる。連敗中にルールやスライダーを勝手に変えない。
  """)

DATA_DIR = Path("portfolio_data")
DATA_DIR.mkdir(exist_ok=True)
POS_FILE = DATA_DIR / "positions.json"
CLOSED_FILE = DATA_DIR / "closed_trades.json"


def load_json(path: Path, default):
  if path.exists():
    try:
      return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
      return default
  return default


def save_json(path: Path, obj):
  path.write_text(
      json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8"
  )


def calc_atr14_series(df: pd.DataFrame) -> pd.Series:
  tr = pd.concat(
      [
          df["High"] - df["Low"],
          (df["High"] - df["Close"].shift(1)).abs(),
          (df["Low"] - df["Close"].shift(1)).abs(),
      ],
      axis=1,
  ).max(axis=1)
  return tr.rolling(14).mean()


def calc_position_shares(
    entry_price: float,
    stop_price: float,
    risk_jpy: float,
    usd_jpy: float,
) -> tuple[int, float]:
  stop_dist_usd = entry_price - stop_price
  if stop_dist_usd <= 0.01 or usd_jpy <= 0:
    return 0, 0.0
  loss_per_share_jpy = stop_dist_usd * usd_jpy
  shares = int(risk_jpy // loss_per_share_jpy)
  actual_risk_jpy = shares * loss_per_share_jpy
  return max(shares, 0), actual_risk_jpy


if "positions" not in st.session_state:
  st.session_state.positions = load_json(POS_FILE, [])
if "closed_trades" not in st.session_state:
  st.session_state.closed_trades = load_json(CLOSED_FILE, [])

with st.expander("⚙️ ルール・資金設定", expanded=False):
  capital_init = st.number_input(
      "初期資金（円）", min_value=100000, value=1000000, step=100000
  )
  risk_pct = st.number_input(
      "1トレード許容損失（%）",
      min_value=0.1,
      max_value=5.0,
      value=0.85,
      step=0.05,
  )
  atr_mult = st.number_input(
      "損切り幅（14日ATR × 倍率）",
      min_value=0.5,
      max_value=5.0,
      value=1.5,
      step=0.25,
  )
  min_ret_20d = st.number_input(
      "最低20日騰落率（%）", min_value=0.0, max_value=20.0, value=2.0, step=0.5
  )
  max_positions = st.number_input(
      "同時保有上限（枠）", min_value=1, max_value=10, value=2, step=1
  )
  usdjpy = st.number_input(
      "想定ドル円レート（円）", min_value=100.0, max_value=200.0, value=155.0, step=1.0
  )

SECTOR_STOCKS = {
    "XLK": ["AAPL", "MSFT", "NVDA"],
    "XLC": ["META", "GOOGL", "NFLX"],
    "XLY": ["AMZN", "HD", "MCD"],
    "XLF": ["JPM", "BAC", "GS"],
    "XLV": ["LLY", "UNH", "JNJ"],
    "XLI": ["CAT", "GE", "HON"],
    "XLP": ["WMT", "PG", "COST"],
    "XLE": ["XOM", "CVX", "COP"],
    "XLU": ["NEE", "SO", "DUK"],
    "XLB": ["LIN", "SHW", "FCX"],
    "XLRE": ["PLD", "AMT", "WELL"],
}
STOCKS = [t for group in SECTOR_STOCKS.values() for t in group]
ALL_TICKERS = ["SPY"] + STOCKS


@st.cache_data(ttl=1800)
def load_market_data(tickers: list[str]) -> dict[str, pd.DataFrame]:
  raw = yf.download(
      tickers,
      period="1y",
      interval="1d",
      group_by="ticker",
      auto_adjust=True,
      progress=False,
  )
  out = {}
  for t in tickers:
    if t in raw and not raw[t].dropna().empty:
      out[t] = raw[t].dropna().copy()
  return out


if st.button("🔄 最新市場データを更新", use_container_width=True):
  st.cache_data.clear()

with st.spinner("33銘柄とSPYの市場データを取得中..."):
  data = load_market_data(ALL_TICKERS)

all_closed_df = pd.DataFrame(st.session_state.closed_trades)
realized_pnl_jpy = (
    float(all_closed_df["pnl_jpy"].sum()) if not all_closed_df.empty else 0.0
)
current_capital_jpy = capital_init + realized_pnl_jpy
risk_jpy = current_capital_jpy * (risk_pct / 100.0)

spy_df = data.get("SPY")
market_bull = False
if spy_df is not None and len(spy_df) >= 200:
  spy_close = float(spy_df["Close"].iloc[-1])
  spy_sma200 = float(spy_df["Close"].rolling(200).mean().iloc[-1])
  market_bull = spy_close > spy_sma200
  spy_diff = ((spy_close / spy_sma200) - 1.0) * 100.0
  if market_bull:
    st.success(
        f"**地合い：上昇基調（LONG許可）**｜SPY ${spy_close:.2f} ＞ 200MA"
        f" ${spy_sma200:.2f}（{spy_diff:+.1f}%）"
    )
  else:
    st.warning(
        f"**地合い：下落/調整基調（新規LONG停止）**｜SPY ${spy_close:.2f} ＜"
        f" 200MA ${spy_sma200:.2f}（{spy_diff:+.1f}%）"
    )
else:
  st.warning("SPYの200日線算出に必要なデータ日数が不足しています。")

unrealized_total_jpy = 0.0
pos_cards = []
held_tickers = set()

for idx, pos in enumerate(st.session_state.positions):
  sym = pos["ticker"]
  held_tickers.add(sym)
  entry_p = float(pos["entry_price"])
  shares = int(pos["shares"])
  init_sl = float(pos["stop_price"])

  df = data.get(sym)
  if df is not None and len(df) >= 30:
    last_close = float(df["Close"].iloc[-1])
    ema30 = float(df["Close"].ewm(span=30, adjust=False).mean().iloc[-1])
    unrl_jpy = (last_close - entry_p) * shares * usdjpy
    unrl_pct = ((last_close / entry_p) - 1.0) * 100.0
    r_dist = max(entry_p - init_sl, 0.01)
    be_target = entry_p + 2.0 * r_dist
    exit_alert = last_close < ema30
  else:
    last_close = entry_p
    ema30 = 0.0
    unrl_jpy = 0.0
    unrl_pct = 0.0
    be_target = entry_p
    exit_alert = False

  unrealized_total_jpy += unrl_jpy
  pos_cards.append({
      "idx": idx,
      "sym": sym,
      "entry": entry_p,
      "shares": shares,
      "init_sl": init_sl,
      "last_close": last_close,
      "ema30": ema30,
      "unrl_jpy": unrl_jpy,
      "unrl_pct": unrl_pct,
      "be_target": be_target,
      "exit_alert": exit_alert,
  })

total_equity_jpy = current_capital_jpy + unrealized_total_jpy

m1, m2, m3 = st.columns(3)
m1.metric(
    "総資産目安",
    f"¥{total_equity_jpy:,.0f}",
    f"{total_equity_jpy - capital_init:+,.0f}円",
)
m2.metric("累計確定損益", f"¥{realized_pnl_jpy:+,.0f}")
m3.metric("含み損益", f"¥{unrealized_total_jpy:+,.0f}")

st.caption(
    f"現在基準資金: ¥{current_capital_jpy:,.0f} ｜ 1R許容損失: ¥{risk_jpy:,.0f}"
    f" ({risk_pct}%) ｜ 保有枠: {len(st.session_state.positions)} /"
    f" {max_positions}枠"
)

tab_sig, tab_pos, tab_pnl = st.tabs(
    ["📡 新規シグナル", "📦 保有中管理", "📊 確定損益管理"]
)

with tab_sig:
  open_slots = max(int(max_positions) - len(st.session_state.positions), 0)
  signals = []
  rows = []

  for sec, tickers in SECTOR_STOCKS.items():
    for sym in tickers:
      df = data.get(sym)
      if df is None or len(df) < 40:
        continue
      close = df["Close"]
      high = df["High"]

      last_close = float(close.iloc[-1])
      ret_20d = (last_close / float(close.iloc[-21]) - 1.0) * 100.0
      ema20 = float(close.ewm(span=20, adjust=False).mean().iloc[-1])
      ema30 = float(close.ewm(span=30, adjust=False).mean().iloc[-1])
      h20 = float(high.iloc[-21:-1].max())
      atr14 = float(calc_atr14_series(df).iloc[-1])

      if np.isnan(atr14):
        continue

      stop_dist_usd = max(atr14 * atr_mult, 0.01)
      stop_price = max(last_close - stop_dist_usd, 0.01)
      shares, _ = calc_position_shares(last_close, stop_price, risk_jpy, usdjpy)
      notional_jpy = int(shares * last_close * usdjpy)

      qualified = (ret_20d > min_ret_20d) and (last_close > ema20)
      breakout = last_close > h20
      is_signal = (
          market_bull
          and qualified
          and breakout
          and (shares > 0)
          and (sym not in held_tickers)
      )

      if is_signal:
        signals.append({
            "sym": sym,
            "sec": sec,
            "close": last_close,
            "stop": stop_price,
            "ema30": ema30,
            "shares": shares,
            "notional": notional_jpy,
            "ret_20d": ret_20d,
        })

      rows.append({
          "Ticker": sym,
          "Sec": sec,
          "終値($)": round(last_close, 2),
          "20日(%)": round(ret_20d, 1),
          "20日高値($)": round(h20, 2),
          "EMA30($)": round(ema30, 2),
          "SL($)": round(stop_price, 2),
          "自動株数": shares,
          "状態": (
              "LONG"
              if is_signal
              else (
                  "Breakout"
                  if (qualified and breakout)
                  else ("Qualified" if qualified else "-")
              )
          ),
      })

  st.markdown(f"#### 今日のLONGシグナル（残り空き枠：{open_slots}枠）")
  if not market_bull:
    st.info("SPYが200MAを下回っているため、新規LONGシグナルはありません。")
  elif open_slots == 0:
    st.info(
        f"同時保有上限（{max_positions}枠）に達しているため、新規エントリーは見送りです。"
    )
  elif not signals:
    st.info("条件を満たす新規LONGシグナルはありません。")
  else:
    for s in signals[:open_slots]:
      with st.container(border=True):
        st.markdown(
            f"**{s['sym']} ({s['sec']})** — `LONG`（20日:"
            f" {s['ret_20d']:+.1f}%）"
        )
        c1, c2 = st.columns(2)
        c1.metric("自動計算株数", f"{s['shares']} 株", f"約 ¥{s['notional']:,}")
        c2.metric(
            "目安価格 / 自動SL", f"${s['close']:.2f}", f"SL: ${s['stop']:.2f}"
        )
        st.caption(f"撤退目安（終値EMA30割れ）: **${s['ema30']:.2f}**")
    if len(signals) > open_slots:
      st.caption(
          "枠超過のため見送り候補: "
          + ", ".join(x["sym"] for x in signals[open_slots:])
      )

  st.markdown("#### 33銘柄 一覧（20日騰落率順）")
  st.dataframe(
      pd.DataFrame(rows).sort_values("20日(%)", ascending=False),
      use_container_width=True,
      hide_index=True,
  )

with tab_pos:
  st.markdown("#### 保有ポジションの追加（SL・株数ともに自動計算）")
  add_sym = st.selectbox("銘柄を選択", STOCKS, key="select_add_sym")
  sym_df = data.get(add_sym)
  default_entry = (
      round(float(sym_df["Close"].iloc[-1]), 2)
      if sym_df is not None and not sym_df.empty
      else 100.0
  )
  default_atr = (
      float(calc_atr14_series(sym_df).iloc[-1])
      if sym_df is not None and len(sym_df) >= 15
      else 2.0
  )
  if np.isnan(default_atr):
    default_atr = 2.0

  auto_stop_dist = max(default_atr * atr_mult, 0.01)
  default_sl = round(max(default_entry - auto_stop_dist, 0.01), 2)

  c_in1, c_in2 = st.columns(2)
  input_entry = c_in1.number_input(
      "約定単価 ($)",
      min_value=0.01,
      value=float(default_entry),
      step=0.01,
      format="%.2f",
      key="pos_entry_input",
  )
  # 約定単価を変えたら、初期SLも「約定単価 - (ATR×倍率)」で自動追従
  dynamic_auto_sl = round(max(float(input_entry) - auto_stop_dist, 0.01), 2)
  input_sl = c_in2.number_input(
      "初期損切りSL ($)",
      min_value=0.01,
      value=float(dynamic_auto_sl),
      step=0.01,
      format="%.2f",
      key="pos_sl_input",
  )

  calc_shares, calc_risk_jpy = calc_position_shares(
      float(input_entry), float(input_sl), risk_jpy, usdjpy
  )
  calc_notional_jpy = int(calc_shares * float(input_entry) * usdjpy)

  if calc_shares > 0:
    st.success(
        f"**自動計算 適正株数：{calc_shares} 株**（想定建玉 約¥{calc_notional_jpy:,} ／ 損切り時リスク 約¥{calc_risk_jpy:,.0f} / 上限¥{risk_jpy:,.0f}）"
    )
  else:
    st.warning(
        f"1株あたりの損失額が1R上限（¥{risk_jpy:,.0f}）を超えるため、適正株数は0株です（資金・リスク設定またはSLを確認してください）。"
    )

  if st.button("➕ 自動計算株数で保有登録する", use_container_width=True):
    if len(st.session_state.positions) >= max_positions:
      st.error(f"同時保有上限（{max_positions}枠）を超えています。")
    elif add_sym in held_tickers:
      st.error(f"{add_sym} はすでに保有リストにあります。")
    elif calc_shares <= 0:
      st.error("適正株数が0株のため登録できません。")
    else:
      st.session_state.positions.append({
          "ticker": add_sym,
          "shares": int(calc_shares),
          "entry_price": float(input_entry),
          "stop_price": float(input_sl),
      })
      save_json(POS_FILE, st.session_state.positions)
      st.rerun()

  st.markdown("#### 現在の保有中ポジション")
  if not pos_cards:
    st.info("現在保有中のポジションはありません。")
  else:
    for pc in pos_cards:
      with st.container(border=True):
        st.markdown(
            f"**{pc['sym']}**｜{pc['shares']}株 @ ${pc['entry']:.2f}"
            f"（現在値 ${pc['last_close']:.2f}）"
        )
        if pc["exit_alert"]:
          st.error(
              f"⚠️ **撤退シグナル**：終値 ${pc['last_close']:.2f} ＜ EMA30"
              f" ${pc['ema30']:.2f}"
          )
        else:
          st.caption(
              f"撤退基準EMA30: **${pc['ema30']:.2f}** ｜ 初期SL:"
              f" **${pc['init_sl']:.2f}** ｜ 建値SL目安（+2R）:"
              f" **${pc['be_target']:.2f}**"
          )

        st.metric(
            "評価損益",
            f"¥{pc['unrl_jpy']:+,.0f}",
            f"{pc['unrl_pct']:+.2f}%",
        )

        with st.expander(f"{pc['sym']} を決済して確定損益に記録する"):
          with st.form(f"close_form_{pc['idx']}"):
            exit_p_in = st.number_input(
                "決済約定単価 ($)",
                min_value=0.01,
                value=float(round(pc["last_close"], 2)),
                step=0.01,
                format="%.2f",
                key=f"exit_p_{pc['idx']}",
            )
            exit_date_in = st.date_input("決済日", key=f"exit_d_{pc['idx']}")
            if st.form_submit_button(
                "✅ 決済確定して履歴へ移動", use_container_width=True
            ):
              realized_trade_jpy = (
                  float(exit_p_in) - pc["entry"]
              ) * pc["shares"] * usdjpy
              st.session_state.closed_trades.append({
                  "date": str(exit_date_in),
                  "ticker": pc["sym"],
                  "shares": pc["shares"],
                  "entry": pc["entry"],
                  "exit": float(exit_p_in),
                  "pnl_jpy": round(realized_trade_jpy, 0),
              })
              save_json(CLOSED_FILE, st.session_state.closed_trades)
              st.session_state.positions.pop(pc["idx"])
              save_json(POS_FILE, st.session_state.positions)
              st.rerun()

with tab_pnl:
  st.markdown("#### 確定トレード成績サマリー（期間指定）")
  if all_closed_df.empty:
    st.info("まだ確定トレードの記録はありません。")
  else:
    df_work = all_closed_df.copy()
    df_work["dt"] = pd.to_datetime(df_work["date"], errors="coerce")
    min_d = df_work["dt"].min().date()
    max_d = max(df_work["dt"].max().date(), pd.Timestamp.today().date())

    period_preset = st.selectbox(
        "集計期間",
        ["全期間", "直近1ヶ月", "直近3ヶ月", "直近1年", "カスタム指定"],
        index=0,
    )
    today_d = pd.Timestamp.today().date()

    if period_preset == "直近1ヶ月":
      start_d, end_d = today_d - pd.Timedelta(days=30), today_d
    elif period_preset == "直近3ヶ月":
      start_d, end_d = today_d - pd.Timedelta(days=90), today_d
    elif period_preset == "直近1年":
      start_d, end_d = today_d - pd.Timedelta(days=365), today_d
    elif period_preset == "カスタム指定":
      dc1, dc2 = st.columns(2)
      start_d = dc1.date_input(
          "開始日", value=min_d, min_value=min_d, max_value=max_d
      )
      end_d = dc2.date_input(
          "終了日", value=today_d, min_value=min_d, max_value=max_d
      )
    else:
      start_d, end_d = min_d, max_d

    if start_d > end_d:
      st.error("開始日は終了日以前を指定してください。")
      filtered_df = df_work.iloc[0:0]
    else:
      mask = (df_work["dt"].dt.date >= start_d) & (
          df_work["dt"].dt.date <= end_d
      )
      filtered_df = df_work[mask].sort_values("dt")

    st.caption(f"対象期間: **{start_d}** 〜 **{end_d}**（{len(filtered_df)}件）")

    if filtered_df.empty:
      st.info("指定した期間内に確定トレードはありません。")
    else:
      pnls = filtered_df["pnl_jpy"].astype(float)
      wins = pnls[pnls > 0]
      losses = pnls[pnls <= 0]
      win_rate = (len(wins) / len(pnls)) * 100.0
      pf_val = (
          (wins.sum() / abs(losses.sum())) if losses.sum() < 0 else float("inf")
      )

      eq_series = capital_init + pnls.cumsum()
      peak_series = eq_series.cummax()
      dd_pct = float((((eq_series - peak_series) / peak_series) * 100.0).min())

      k1, k2, k3, k4 = st.columns(4)
      k1.metric("期間確定損益", f"¥{pnls.sum():+,.0f}")
      k2.metric("PF", f"{pf_val:.2f}" if np.isfinite(pf_val) else "∞")
      k3.metric("勝率", f"{win_rate:.1f}%", f"{len(wins)}勝 / {len(losses)}敗")
      k4.metric("期間最大DD", f"{dd_pct:.1f}%")

      st.markdown("#### 期間内トレード履歴")
      disp_cols = [
          c
          for c in ["date", "ticker", "shares", "entry", "exit", "pnl_jpy"]
          if c in filtered_df.columns
      ]
      st.dataframe(
          filtered_df[disp_cols], use_container_width=True, hide_index=True
      )

    with st.expander("履歴データの削除・リセット"):
      if st.button("🗑️ 全確定履歴を削除", type="secondary"):
        st.session_state.closed_trades = []
        save_json(CLOSED_FILE, [])
        st.rerun()
