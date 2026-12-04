import numpy as np
import pandas as pd
import streamlit as st
import yfinance as yf

st.set_page_config(
    page_title="米国ETF 売買プラン（LONG・200MA）",
    layout="centered",
    initial_sidebar_state="collapsed",
)

st.markdown("### 米国ETF トレンド＆売買プラン")
st.caption("LONG限定・SPY 200日線フィルター・1R資金管理（増し玉なし基準）")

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
      period="1y",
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

with st.spinner("米国市場データ（200日線含む）を取得中..."):
  data = load_market_data(list(TICKERS.keys()))

spy_df = data.get("SPY")
market_bull = False
spy_info = "SPYデータ取得不可"

if spy_df is not None and len(spy_df) >= 200:
  spy_close = float(spy_df["Close"].iloc[-1])
  spy_sma200 = float(spy_df["Close"].rolling(200).mean().iloc[-1])
  market_bull = spy_close > spy_sma200
  diff_200 = ((spy_close / spy_sma200) - 1.0) * 100.0
  if market_bull:
    st.success(
        f"**地合い：上昇基調（LONG許可）**｜SPY ${spy_close:.2f} ＞ 200MA"
        f" ${spy_sma200:.2f}（{diff_200:+.1f}%）"
    )
  else:
    st.warning(
        f"**地合い：下落/調整基調（新規LONG停止）**｜SPY ${spy_close:.2f} ＜"
        f" 200MA ${spy_sma200:.2f}（{diff_200:+.1f}%）"
    )
else:
  st.warning("200日移動平均線の算出に必要なデータ日数が不足しています。")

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
    regime = "強（LONG適格）"
  elif ret_20d < 0 and last_close < last_ema20:
    regime = "弱（見送り）"
  else:
    regime = "中立/混在"

  is_breakout = last_close > high_20d
  if market_bull and regime == "強（LONG適格）" and is_breakout and shares > 0:
    stop_price = last_close - stop_dist_usd
    signals.append({
        "sym": sym,
        "name": name,
        "price": round(last_close, 2),
        "stop": round(stop_price, 2),
        "ema20": round(last_ema20, 2),
        "shares": shares,
        "notional": notional_jpy,
    })

  rows.append({
      "Ticker": sym,
      "名称": name,
      "終値($)": round(last_close, 2),
      "20日(%)": round(ret_20d, 1),
      "EMA20乖離(%)": round(ema_diff_pct, 1),
      "環境": regime,
  })

st.markdown("#### 1. 今日のLONGシグナル（SPY > 200MA時のみ）")
if signals:
  for s in signals:
    with st.container(border=True):
      st.markdown(f"**{s['sym']} ({s['name']})** — `LONG`")
      c1, c2 = st.columns(2)
      c1.metric("試し玉株数", f"{s['shares']} 株", f"約 ¥{s['notional']:,}")
      c2.metric("目安価格 / 損切り", f"${s['price']}", f"SL: ${s['stop']}")
      st.caption(f"撤退目安（終値EMA20割れ）: **${s['ema20']}**")
else:
  st.info(
      "新規LONGシグナルはありません（地合い条件または20日高値ブレイク未達・待機フェーズ）。"
  )

st.markdown("#### 2. 14銘柄 環境ランキング")
df_rows = pd.DataFrame(rows).sort_values("20日(%)", ascending=False)
st.dataframe(df_rows, use_container_width=True, hide_index=True)
