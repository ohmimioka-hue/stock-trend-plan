import numpy as np
import pandas as pd
import streamlit as st
import yfinance as yf

st.set_page_config(page_title="急騰テーマ監視コックピット", layout="wide")
st.title("急騰テーマ・初動監視コックピット")
st.caption("※ 価格・出来高の事実抽出とリスク計算のみ。材料の持続性は最終チェックで人が判断する前提。")

# ---------------------------------------------------------
# サイドバー：監視ユニバースとリスク管理パラメータ
# ---------------------------------------------------------
st.sidebar.header("リスク・資金設定")
capital = st.sidebar.number_input("運用資金（円）", min_value=100_000, value=1_000_000, step=100_000)
risk_pct = st.sidebar.slider("1トレード許容損失（%）", min_value=0.5, max_value=5.0, value=1.5, step=0.5)
min_jump_pct = st.sidebar.slider("注目する1日上昇率の下限（%）", min_value=3.0, max_value=30.0, value=8.0, step=1.0)
vol_mult_min = st.sidebar.slider("出来高倍率の下限（対20日平均）", min_value=1.0, max_value=10.0, value=2.0, step=0.5)

st.sidebar.header("監視銘柄（カンマ区切り・東証4桁）")
default_codes = (
    "7203,6758,9984,8035,6857,6146,5803,7011,7012,7013,"
    "3697,4324,2413,4755,3923,3769,4689,6502,6702,8306"
)
raw_codes = st.sidebar.text_area("対象コード", value=default_codes, height=90)
codes = [c.strip() for c in raw_codes.split(",") if c.strip()]
tickers = [f"{c}.T" if not c.endswith(".T") else c for c in codes]


@st.cache_data(ttl=300)
def load_market_data(ticker_list: list[str]) -> dict[str, pd.DataFrame]:
    if not ticker_list:
        return {}
    data = yf.download(
        ticker_list,
        period="6mo",
        interval="1d",
        group_by="ticker",
        auto_adjust=True,
        progress=False,
        threads=True,
    )
    out = {}
    for t in ticker_list:
        try:
            df = data[t].dropna().copy() if len(ticker_list) > 1 else data.dropna().copy()
            if len(df) >= 25:
                out[t] = df
        except Exception:
            continue
    return out


dfs = load_market_data(tickers)

# ---------------------------------------------------------
# 1. 急騰候補スクリーニング
# ---------------------------------------------------------
rows = []
for t, df in dfs.items():
    c_now = float(df["Close"].iloc[-1])
    c_prev = float(df["Close"].iloc[-2])
    o_now = float(df["Open"].iloc[-1])
    h_20 = float(df["High"].iloc[-21:-1].max())
    vol_now = float(df["Volume"].iloc[-1])
    vol_avg20 = float(df["Volume"].iloc[-21:-1].mean())

    day_chg_pct = (c_now / c_prev - 1.0) * 100.0 if c_prev > 0 else 0.0
    gap_pct = (o_now / c_prev - 1.0) * 100.0 if c_prev > 0 else 0.0
    vol_ratio = (vol_now / vol_avg20) if vol_avg20 > 0 else 0.0
    dist_h20_pct = (c_now / h_20 - 1.0) * 100.0 if h_20 > 0 else 0.0

    rows.append({
        "銘柄": t,
        "直近終値": round(c_now, 1),
        "前日比(%)": round(day_chg_pct, 2),
        "寄りギャップ(%)": round(gap_pct, 2),
        "出来高倍率": round(vol_ratio, 2),
        "20日高値比(%)": round(dist_h20_pct, 2),
        "急騰フラグ": (day_chg_pct >= min_jump_pct) and (vol_ratio >= vol_mult_min),
    })

summary_df = pd.DataFrame(rows)

st.subheader("1. 急騰・需給ピックアップ")
if summary_df.empty:
    st.warning("データを取得できませんでした。ティッカーや通信状態を確認してください。")
    st.stop()

flagged = summary_df[summary_df["急騰フラグ"]].sort_values("前日比(%)", ascending=False)
st.write(f"条件合致（前日比 +{min_jump_pct:.0f}% 以上 ＆ 出来高 {vol_mult_min:.1f}倍以上）: **{len(flagged)}件**")
st.dataframe(
    flagged if not flagged.empty else summary_df.sort_values("前日比(%)", ascending=False).head(10),
    use_container_width=True,
    hide_index=True,
)

# ---------------------------------------------------------
# 2. エントリー位置・100株サイジング計算機
# ---------------------------------------------------------
st.subheader("2. エントリー位置・100株ロット計算")
selected_ticker = st.selectbox("チャート・ロット確認する銘柄", options=list(dfs.keys()))
sel_df = dfs[selected_ticker]

col_chart, col_calc = st.columns([2, 1])
with col_chart:
    st.line_chart(sel_df["Close"].tail(60), height=260)

with col_calc:
    last_close = float(sel_df["Close"].iloc[-1])
    entry_px = st.number_input("想定エントリー価格（円）", min_value=1.0, value=round(last_close, 1), step=1.0)
    sl_px = st.number_input("損切りライン（円・前日安値や直近節目など）", min_value=0.5, value=round(last_close * 0.94, 1), step=1.0)

    risk_per_share = entry_px - sl_px
    max_loss_yen = capital * (risk_pct / 100.0)

    if risk_per_share <= 0:
        st.error("損切りラインはエントリー価格より低く設定してください。")
    else:
        shares_by_risk = int((max_loss_yen // risk_per_share) // 100) * 100
        shares_by_cash = int((capital // entry_px) // 100) * 100
        rec_shares = max(min(shares_by_risk, shares_by_cash), 0)
        est_cost = rec_shares * entry_px
        est_risk = rec_shares * risk_per_share
        plus_20_px = entry_px * 1.20

        st.metric("推奨株数（100株単位）", f"{rec_shares:,} 株")
        st.write(f"- 必要資金目安: **¥{est_cost:,.0f}**（資金上限: {shares_by_cash:,}株）")
        st.write(f"- 損切り時想定損失: **¥{est_risk:,.0f}**（許容枠: ¥{max_loss_yen:,.0f}）")
        st.write(f"- +20% 利確目安価格: **¥{plus_20_px:,.1f}**")

# ---------------------------------------------------------
# 3. 裁量チェックリスト（飛び乗り・放置防止）
# ---------------------------------------------------------
st.subheader("3. 執行前チェックリスト（事実確認）")
c1, c2, c3, c4 = st.columns(4)
chk_sector = c1.checkbox("同セクター・関連銘柄も連れ高している")
chk_catalyst = c2.checkbox("跳ねた理由（材料・テーマ）が特定できている")
chk_pos = c3.checkbox("ストップ高張り付き・垂直の吹き値ではない")
chk_exit = c4.checkbox("撤退基準（前日終値割れ / 5分足MA割れ / +20%対応）を決めた")

memo = st.text_input("テーマ・材料・懸念メモ（なぜ続くと思うか／何が起きたら撤退するか）")

if all([chk_sector, chk_catalyst, chk_pos, chk_exit]):
    st.success("全チェック項目を確認済み。あとは約定条件と5分足／日足の撤退ルールを機械的に守るだけです。")
else:
    st.info("未確認の項目があります。急騰株は『理由が曖昧な飛び乗り』と『撤退基準なしの持ち越し』で大きく削られます。")
