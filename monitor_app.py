import numpy as np
import pandas as pd
import streamlit as st
import yfinance as yf

st.set_page_config(page_title="急騰テーマ監視コックピット", layout="wide")
st.title("急騰テーマ・セクター連動コックピット")
st.caption("※ セクター別の初動検知・企業名表示・エントリー/損切り/利確基準の自動算出ツール")

# ---------------------------------------------------------
# テーマ（セクター）別ユニバース定義（コード: 企業名）
# ---------------------------------------------------------
SECTOR_STOCKS: dict[str, dict[str, str]] = {
    "サイバーセキュリティ": {
        "3692.T": "FFRIセキュリティ",
        "4493.T": "サイバーセキュリティクラウド",
        "4417.T": "グローバルセキュリティエキスパート",
        "4258.T": "網屋",
        "4475.T": "HENNGE",
        "2326.T": "デジタルアーツ",
        "3040.T": "ソリトンシステムズ",
        "4704.T": "トレンドマイクロ",
        "4398.T": "ブロードバンドセキュリティ",
        "338A.T": "ZenmuTech",
    },
    "防衛・重工": {
        "7011.T": "三菱重工業",
        "7012.T": "川崎重工業",
        "7013.T": "IHI",
        "6503.T": "三菱電機",
        "6701.T": "NEC",
        "6702.T": "富士通",
        "6208.T": "石川製作所",
        "7721.T": "東京計器",
    },
    "半導体・AIインフラ": {
        "8035.T": "東京エレクトロン",
        "6857.T": "アドバンテスト",
        "6146.T": "ディスコ",
        "6920.T": "レーザーテック",
        "7735.T": "SCREENホールディングス",
        "6315.T": "TOWA",
        "3132.T": "マクニカホールディングス",
        "5803.T": "フジクラ",
        "5801.T": "古河電気工業",
        "9984.T": "ソフトバンクグループ",
    },
    "主力大型（比較用）": {
        "7203.T": "トヨタ自動車",
        "6758.T": "ソニーグループ",
        "8306.T": "三菱UFJフィナンシャルG",
        "8316.T": "三井住友フィナンシャルG",
        "8058.T": "三菱商事",
        "6501.T": "日立製作所",
    },
}

# コード -> セクター / 企業名 の逆引きマップ作成
CODE_TO_SECTOR: dict[str, str] = {}
CODE_TO_NAME: dict[str, str] = {}
ALL_TICKERS: list[str] = []

for sec_name, stocks in SECTOR_STOCKS.items():
    for ticker, corp_name in stocks.items():
        CODE_TO_SECTOR[ticker] = sec_name
        CODE_TO_NAME[ticker] = corp_name
        if ticker not in ALL_TICKERS:
            ALL_TICKERS.append(ticker)

# ---------------------------------------------------------
# サイドバー：資金・スクリーニング条件
# ---------------------------------------------------------
st.sidebar.header("資金・リスク設定")
capital = st.sidebar.number_input("運用資金（円）", min_value=100_000, value=1_000_000, step=100_000)
risk_pct = st.sidebar.slider("1トレード許容損失（%）", min_value=0.5, max_value=5.0, value=1.5, step=0.5)

st.sidebar.header("急騰判定フィルター")
min_jump_pct = st.sidebar.slider("注目する前日比上昇率（%）", min_value=2.0, max_value=25.0, value=5.0, step=0.5)
vol_mult_min = st.sidebar.slider("出来高倍率の下限（対20日平均）", min_value=1.0, max_value=10.0, value=1.8, step=0.2)


def calc_atr14(df: pd.DataFrame) -> float:
    tr = pd.concat(
        [
            df["High"] - df["Low"],
            (df["High"] - df["Close"].shift(1)).abs(),
            (df["Low"] - df["Close"].shift(1)).abs(),
        ],
        axis=1,
    ).max(axis=1)
    val = tr.rolling(14).mean().iloc[-1]
    return float(val) if not np.isnan(val) else float(df["Close"].iloc[-1] * 0.03)


@st.cache_data(ttl=300)
def load_market_data(ticker_list: list[str]) -> dict[str, pd.DataFrame]:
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
            if len(df) >= 22:
                out[t] = df
        except Exception:
            continue
    return out


dfs = load_market_data(ALL_TICKERS)

if not dfs:
    st.error("市場データを取得できませんでした。時間をおいて再読み込みしてください。")
    st.stop()

# 全銘柄の指標集計
records = []
for t, df in dfs.items():
    c_now = float(df["Close"].iloc[-1])
    c_prev = float(df["Close"].iloc[-2])
    l_now = float(df["Low"].iloc[-1])
    h_now = float(df["High"].iloc[-1])
    o_now = float(df["Open"].iloc[-1])
    h_20 = float(df["High"].iloc[-21:-1].max())
    vol_now = float(df["Volume"].iloc[-1])
    vol_avg20 = float(df["Volume"].iloc[-21:-1].mean())
    atr14 = calc_atr14(df)

    chg_pct = (c_now / c_prev - 1.0) * 100.0 if c_prev > 0 else 0.0
    gap_pct = (o_now / c_prev - 1.0) * 100.0 if c_prev > 0 else 0.0
    vol_ratio = (vol_now / vol_avg20) if vol_avg20 > 0 else 0.0
    dist_h20_pct = (c_now / h_20 - 1.0) * 100.0 if h_20 > 0 else 0.0
    is_surge = (chg_pct >= min_jump_pct) and (vol_ratio >= vol_mult_min)

    records.append({
        "ティッカー": t,
        "コード": t.replace(".T", ""),
        "企業名": CODE_TO_NAME.get(t, t),
        "セクター": CODE_TO_SECTOR.get(t, "その他"),
        "直近終値": round(c_now, 1),
        "前日比(%)": round(chg_pct, 2),
        "ギャップ(%)": round(gap_pct, 2),
        "出来高倍率": round(vol_ratio, 2),
        "20日高値比(%)": round(dist_h20_pct, 2),
        "直近高値": round(h_now, 1),
        "直近安値": round(l_now, 1),
        "ATR14": round(atr14, 1),
        "急騰フラグ": is_surge,
    })

all_df = pd.DataFrame(records)

# ---------------------------------------------------------
# 1. セクター別 前日比変動率サマリー
# ---------------------------------------------------------
st.subheader("1. セクター別 前日比変動率（資金流入チェック）")

sector_rows = []
for sec_name in SECTOR_STOCKS.keys():
    sub = all_df[all_df["セクター"] == sec_name]
    if sub.empty:
        continue
    top_row = sub.sort_values("前日比(%)", ascending=False).iloc[0]
    sector_rows.append({
        "セクター": sec_name,
        "平均前日比(%)": round(float(sub["前日比(%)"].mean()), 2),
        "中央値(%)": round(float(sub["前日比(%)"].median()), 2),
        "上昇銘柄数": f"{int((sub['前日比(%)'] > 0).sum())} / {len(sub)}",
        "急騰合致数": int(sub["急騰フラグ"].sum()),
        "牽引銘柄": f"{top_row['コード']} {top_row['企業名']} ({top_row['前日比(%)']:+.1f}%)",
    })

sector_summary_df = pd.DataFrame(sector_rows).sort_values("平均前日比(%)", ascending=False)
st.dataframe(sector_summary_df, use_container_width=True, hide_index=True)

# ---------------------------------------------------------
# 2. セクター選択 → 個別株一覧
# ---------------------------------------------------------
st.subheader("2. セクター別 個別株一覧")

sector_options = ["全セクター（急騰フラグ優先）"] + list(sector_summary_df["セクター"])
selected_sector = st.selectbox("確認したいセクターを選択", options=sector_options)

if selected_sector == "全セクター（急騰フラグ優先）":
    filtered_df = all_df.sort_values(["急騰フラグ", "前日比(%)"], ascending=[False, False])
else:
    filtered_df = all_df[all_df["セクター"] == selected_sector].sort_values("前日比(%)", ascending=False)

display_cols = ["コード", "企業名", "セクター", "直近終値", "前日比(%)", "出来高倍率", "20日高値比(%)", "急騰フラグ"]
st.dataframe(filtered_df[display_cols], use_container_width=True, hide_index=True)

# ---------------------------------------------------------
# 3. 個別株選択 → エントリー・損切り・利確ポイント算出
# ---------------------------------------------------------
st.subheader("3. 個別株トレード設計（エントリー・損切り・利確ポイント）")

stock_choices = filtered_df["ティッカー"].tolist() if not filtered_df.empty else all_df["ティッカー"].tolist()
selected_ticker = st.selectbox(
    "詳細・価格ラインを確認する銘柄を選択",
    options=stock_choices,
    format_func=lambda t: f"{t.replace('.T', '')}｜{CODE_TO_NAME.get(t, t)}（{CODE_TO_SECTOR.get(t, '')}）",
)

row_info = all_df[all_df["ティッカー"] == selected_ticker].iloc[0]
sel_df = dfs[selected_ticker]

col_chart, col_plan = st.columns([1.4, 1.6])

with col_chart:
    st.markdown(f"**{row_info['コード']} {row_info['企業名']}**（終値: ¥{row_info['直近終値']:,.1f} / 前日比: {row_info['前日比(%)']:+.2f}%）")
    st.line_chart(sel_df["Close"].tail(60), height=270)
    st.caption(f"直近高値: ¥{row_info['直近高値']:,.1f} ｜ 直近安値: ¥{row_info['直近安値']:,.1f} ｜ 14日ATR: ¥{row_info['ATR14']:,.1f}")

with col_plan:
    # 基準値の自動計算（直近終値・直近安値・ATRベース）
    default_entry = float(row_info["直近終値"])
    atr_sl = max(default_entry - float(row_info["ATR14"]) * 1.5, 1.0)
    low_sl = float(row_info["直近安値"])
    # 直近安値とATR1.5倍のうち、エントリーに近すぎず遠すぎない方を初期損切り候補に設定
    default_sl = round(min(low_sl, default_entry * 0.96) if low_sl < default_entry else atr_sl, 1)

    entry_px = st.number_input("想定エントリー価格（円）", min_value=1.0, value=default_entry, step=1.0)
    sl_px = st.number_input("損切りポイント（円・初期値: 直近安値/ATR基準）", min_value=0.5, value=default_sl, step=1.0)

    risk_per_share = entry_px - sl_px
    max_loss_yen = capital * (risk_pct / 100.0)

    if risk_per_share <= 0:
        st.error("損切りポイントはエントリー価格より低く設定してください。")
    else:
        shares_by_risk = int((max_loss_yen // risk_per_share) // 100) * 100
        shares_by_cash = int((capital // entry_px) // 100) * 100
        rec_shares = max(min(shares_by_risk, shares_by_cash), 0)

        sl_pct = (sl_px / entry_px - 1.0) * 100.0
        be_15r_px = entry_px + risk_per_share * 1.5
        tp_20_px = entry_px * 1.20
        tp_3r_px = entry_px + risk_per_share * 3.0

        m1, m2 = st.columns(2)
        m1.metric("推奨株数（100株単位）", f"{rec_shares:,} 株", f"必要資金: ¥{rec_shares * entry_px:,.0f}")
        m2.metric("損切りライン", f"¥{sl_px:,.1f}", f"{sl_pct:.1f}%（想定損失 ¥{rec_shares * risk_per_share:,.0f}）")

        plan_table = pd.DataFrame([
            {"区分": "① エントリー基準（直近終値 / 高値突破）", "価格目安": f"¥{entry_px:,.1f}（ブレイク目安: ¥{row_info['直近高値']:,.1f}）", "運用ルール": "寄り付きギャップ過大なら見送り"},
            {"区分": "② 損切りポイント（初期SL）", "価格目安": f"¥{sl_px:,.1f}（{sl_pct:.1f}%）", "運用ルール": "到達したら当日中に即撤退"},
            {"区分": "③ 建値引き上げ目安（+1.5R）", "価格目安": f"¥{be_15r_px:,.1f}（+{(be_15r_px/entry_px-1)*100:.1f}%）", "運用ルール": "SLを買値付近へ引き上げ負けを消す"},
            {"区分": "④ 利確・タイト化目安（+20% / +3R）", "価格目安": f"¥{tp_20_px:,.1f}（+20%） / ¥{tp_3r_px:,.1f}（+3R）", "運用ルール": "半分利確または5分足/10EMA割れで利確"},
            {"区分": "⑤ トレンド失速撤退", "価格目安": f"前日終値 ¥{row_info['直近終値']:,.1f} 割れ", "運用ルール": "前日終値割れ or 5分足MA割れで手仕舞い"},
        ])
        st.dataframe(plan_table, use_container_width=True, hide_index=True)

# ---------------------------------------------------------
# 4. 執行前チェックリスト
# ---------------------------------------------------------
st.subheader("4. 執行前最終チェック（材料・勢い確認）")
c1, c2, c3, c4 = st.columns(4)
chk_sec = c1.checkbox("セクター全体も連れ高している")
chk_news = c2.checkbox("跳ねた材料・テーマの原因を確認した")
chk_cont = c3.checkbox("話題が数日〜数週間続きそうと判断できる")
chk_exit = c4.checkbox("損切り・+20%利確・終値割れ基準を確認した")

if all([chk_sec, chk_news, chk_cont, chk_exit]):
    st.success("全チェック完了。設定した価格ラインと撤退条件を崩さずに執行してください。")
