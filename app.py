import numpy as np
import pandas as pd
import streamlit as st
import yfinance as yf

st.set_page_config(
    page_title="米国ETF 売買プラン",
    layout="centered",
    initial_sidebar_state="collapsed",
)

st.markdown("### 米国ETF トレンド＆売買プラン")
st.caption("1R資金管理・セクターローテーション判定")

with st.expander("⚙️ 資金・リスク設定を変更する", expanded=False):
  capital_jpy = st.number_input(
      "運用資金（円）", min_value=100000, value=1000000, step=100000
  )
  risk_pct = st.slider(
      "1試し玉の許容損失（%）", min_value=0.5, max_value=2.0, value=1.0, step=0.25
  )
  atr_mult = st.slider(
      "損切り幅（14日ATR × 倍率）",
      min_value=1.0,
      max_value=3.0,
      value=1.5,
      step=0.25,
  )
  usdjpy = st.number_input(
      "想定ドル円レート（円）", min_value=100.0, max_value=200.0, value=155.0, step=1.0
  )

risk_jpy = capital_jpy * (risk_pct / 100.0)
st.info(
    f"**1R許容損失: ¥{risk_jpy:,.0f}** ｜ 最大DD目安(30%): ¥{capital_jpy * 0.3:,.0f}"
)

TICKERS = {
    "SPY": "S&P500 (指数)",
    "QQQ": "Nasdaq100 (指数)",
    "IWM": "Russell2000 (小型株)",
    "XLK": "テクノロジー",
    "XLF": "金融",
    "XLV": "ヘルスケア",
    "XLE": "エネルギー",
    "XLI": "資本財",
    "XLY": "一般消費財",
    "XLP": "生活必需品",
    "XLU": "公益事業",
    "XLB": "素材",
    "XLRE": "不動産",
    "XLC": "コミュニケーション",
}


@st.cache_data(ttl=1800)
def load_market_data(tickers: list[str]) -> dict[str, pd.DataFrame]:
  raw = yf.download(
      tickers,
      period="6mo",
      interval="1d",
      group_by="ticker",
      auto_adjust=True,
      progress=False,
  )
  result = {}
  for t in tickers:
    if t in raw and not raw[t].dropna().empty:
      result[t] = raw[t].dropna().copy()
  return result


if st.button("🔄 最新データに更新", use_container_width=True):
  st.cache_data.clear()

with st.spinner("米国市場データを取得中..."):
  data = load_market_data(list(TICKERS.keys()))

rows = []
signals = []

for sym, name in TICKERS.items():
  df = data.get(sym)
  if df is None or len(df) < 35:
    continue

  close = df["Close"]
  high = df["High"]
  low = df["Low"]

  last_close = float(close.iloc[-1])
  ret_20d = (last_close / float(close.iloc[-21]) - 1.0) * 100.0

  ema20 = close.ewm(span=20, adjust=False).mean()
  last_ema20 = float(ema20.iloc[-1])
  ema_diff_pct = (last_close / last_ema20 - 1.0) * 100.0

  high_20d = float(high.iloc[-21:-1].max())
  low_20d = float(low.iloc[-21:-1].min())

  tr = pd.concat(
      [
          high - low,
          (high - close.shift(1)).abs(),
          (low - close.shift(1)).abs(),
      ],
      axis=1,
  ).max(axis=1)
  atr14 = float(tr.rolling(14).mean().iloc[-1])

  stop_dist_usd = max(atr14 * atr_mult, 0.01)
  shares = max(int(risk_jpy // (stop_dist_usd * usdjpy)), 0)
  notional_jpy = int(shares * last_close * usdjpy)

  if ret_20d > 0 and last_close > last_ema20:
    regime = "強（ロング優位）"
  elif ret_20d < 0 and last_close < last_ema20:
    regime = "弱（ショート優位）"
  else:
    regime = "中立/混在"

  sig = None
  if regime == "強（ロング優位）" and last_close > high_20d:
    sig = "LONG（買い）"
    stop_price = last_close - stop_dist_usd
    add1_price = last_close + stop_dist_usd
    add2_price = last_close + stop_dist_usd * 2
  elif regime == "弱（ショート優位）" and last_close < low_20d:
    sig = "SHORT（売り）"
    stop_price = last_close + stop_dist_usd
    add1_price = last_close - stop_dist_usd
    add2_price = last_close - stop_dist_usd * 2

  rows.append({
      "Ticker": sym,
      "名称": name,
      "終値($)": round(last_close, 2),
      "20日(%)": round(ret_20d, 1),
      "EMA乖離(%)": round(ema_diff_pct, 1),
      "環境": regime,
  })

  if sig and shares > 0:
    signals.append({
        "sym": sym,
        "name": name,
        "sig": sig,
        "price": round(last_close, 2),
        "stop": round(stop_price, 2),
        "shares": shares,
        "notional": notional_jpy,
        "add1": round(add1_price, 2),
        "add2": round(add2_price, 2),
    })

st.markdown("#### 1. 今日の試し玉シグナル")
if signals:
  for s in signals:
    with st.container(border=True):
      st.markdown(f"**{s['sym']} ({s['name']})** — `{s['sig']}`")
      c1, c2 = st.columns(2)
      c1.metric("試し玉株数", f"{s['shares']} 株", f"約 ¥{s['notional']:,}")
      c2.metric("目安価格 / 損切り", f"${s['price']}", f"SL: ${s['stop']}")
      st.caption(
          f"増し玉目安: 1回目 **${s['add1']}** → 2回目 **${s['add2']}**"
      )
else:
  st.success(
      "新規シグナルなし（条件合致銘柄ゼロ・待機フェーズ）"
  )

st.markdown("#### 2. 14銘柄 環境ランキング")
df_rows = pd.DataFrame(rows).sort_values("20日(%)", ascending=False)
st.dataframe(df_rows, use_container_width=True, hide_index=True)
