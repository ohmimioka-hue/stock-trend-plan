import numpy as np
import pandas as pd
import streamlit as st
import yfinance as yf

st.set_page_config(page_title="15テーマ急騰監視コックピット", layout="wide")
st.title("15テーマ・セクター連動コックピット")
st.caption("※ 15テーマ（各約10銘柄・重複許容）の資金流入検知・企業名表示・トレード基準算出")

# ---------------------------------------------------------
# 15テーマ別ユニバース定義（コード: 企業名 / 複数テーマ重複OK）
# ---------------------------------------------------------
SECTOR_STOCKS: dict[str, dict[str, str]] = {
    "1. サイバーセキュリティ": {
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
    "2. 防衛・宇宙": {
        "7011.T": "三菱重工業",
        "7012.T": "川崎重工業",
        "7013.T": "IHI",
        "6503.T": "三菱電機",
        "6701.T": "NEC",
        "6702.T": "富士通",
        "6208.T": "石川製作所",
        "7721.T": "東京計器",
        "9348.T": "ispace",
        "186A.T": "アストロスケールHD",
    },
    "3. 半導体製造装置・検査": {
        "8035.T": "東京エレクトロン",
        "6857.T": "アドバンテスト",
        "6146.T": "ディスコ",
        "6920.T": "レーザーテック",
        "7735.T": "SCREENホールディングス",
        "6315.T": "TOWA",
        "6254.T": "野村マイクロ・サイエンス",
        "6323.T": "ローツェ",
        "6871.T": "日本マイクロニクス",
        "6526.T": "ソシオネクスト",
    },
    "4. 半導体素材・電子部品": {
        "4063.T": "信越化学工業",
        "3436.T": "SUMCO",
        "4185.T": "JSR",
        "4004.T": "レゾナックHD",
        "6981.T": "村田製作所",
        "6762.T": "TDK",
        "6971.T": "京セラ",
        "6963.T": "ローム",
        "6723.T": "ルネサスエレクトロニクス",
        "4062.T": "イビデン",
    },
    "5. AI・データセンター・電線": {
        "9984.T": "ソフトバンクグループ",
        "5803.T": "フジクラ",
        "5801.T": "古河電気工業",
        "5802.T": "住友電気工業",
        "3993.T": "PKSHA Technology",
        "4382.T": "HEROZ",
        "4480.T": "メドレー",
        "3778.T": "さくらインターネット",
        "9432.T": "NTT",
        "6701.T": "NEC",
    },
    "6. 量子コンピュータ・次世代通信": {
        "6701.T": "NEC",
        "6702.T": "富士通",
        "9432.T": "NTT",
        "6501.T": "日立製作所",
        "6838.T": "多摩川ホールディングス",
        "3687.T": "フィックスターズ",
        "6754.T": "アンリツ",
        "6814.T": "古野電気",
        "9433.T": "KDDI",
        "9434.T": "ソフトバンク",
    },
    "7. 電力・原発再稼働・エネルギー": {
        "9501.T": "東京電力HD",
        "9503.T": "関西電力",
        "9502.T": "中部電力",
        "9508.T": "九州電力",
        "9509.T": "北海道電力",
        "7011.T": "三菱重工業",
        "6501.T": "日立製作所",
        "1605.T": "INPEX",
        "5020.T": "ENEOSホールディングス",
        "6378.T": "木村化工機",
    },
    "8. ロボティクス・FA・自動化": {
        "6861.T": "キーエンス",
        "6954.T": "ファナック",
        "6273.T": "SMC",
        "6506.T": "安川電機",
        "6645.T": "オムロン",
        "6383.T": "ダイフク",
        "6481.T": "THK",
        "7012.T": "川崎重工業",
        "6141.T": "DMG森精機",
        "6135.T": "牧野フライス製作所",
    },
    "9. 銀行・金利上昇メリット": {
        "8306.T": "三菱UFJフィナンシャルG",
        "8316.T": "三井住友フィナンシャルG",
        "8411.T": "みずほフィナンシャルG",
        "8308.T": "りそなホールディングス",
        "8309.T": "三井住友トラストG",
        "7182.T": "ゆうちょ銀行",
        "8331.T": "千葉銀行",
        "8354.T": "ふくおかフィナンシャルG",
        "7186.T": "コンコルディアFG",
        "5838.T": "楽天銀行",
    },
    "10. 総合商社・資源": {
        "8058.T": "三菱商事",
        "8001.T": "伊藤忠商事",
        "8031.T": "三井物産",
        "8002.T": "丸紅",
        "8053.T": "住友商事",
        "8015.T": "豊田通商",
        "2768.T": "双日",
        "5713.T": "住友金属鉱山",
        "5401.T": "日本製鉄",
        "5411.T": "JFEホールディングス",
    },
    "11. バイオ・創薬・医療機器": {
        "4568.T": "第一三共",
        "4519.T": "中外製薬",
        "4502.T": "武田薬品工業",
        "4503.T": "アステラス製薬",
        "4523.T": "エーザイ",
        "4507.T": "塩野義製薬",
        "4578.T": "大塚ホールディングス",
        "7741.T": "HOYA",
        "7733.T": "オリンパス",
        "4565.T": "ネクセラファーマ",
    },
    "12. ゲーム・IP・エンタメ": {
        "7974.T": "任天堂",
        "6758.T": "ソニーグループ",
        "9697.T": "カプコン",
        "7832.T": "バンダイナムコHD",
        "9766.T": "コナミグループ",
        "9684.T": "スクウェア・エニックスHD",
        "3635.T": "コーエーテクモHD",
        "8136.T": "サンリオ",
        "4661.T": "オリエンタルランド",
        "9468.T": "KADOKAWA",
    },
    "13. インバウンド・観光・小売": {
        "9983.T": "ファーストリテイリング",
        "3382.T": "セブン＆アイHD",
        "7532.T": "パン・パシフィックIHD",
        "3099.T": "三越伊勢丹HD",
        "8233.T": "高島屋",
        "9201.T": "日本航空",
        "9202.T": "ANAホールディングス",
        "9020.T": "JR東日本",
        "9022.T": "JR東海",
        "4911.T": "資生堂",
    },
    "14. 海運・造船・物流": {
        "9101.T": "日本郵船",
        "9104.T": "商船三井",
        "9107.T": "川崎汽船",
        "7011.T": "三菱重工業",
        "7012.T": "川崎重工業",
        "7003.T": "三井E&S",
        "7014.T": "名村造船所",
        "9064.T": "ヤマトホールディングス",
        "9143.T": "SGホールディングス",
        "9147.T": "NIPPON EXPRESS HD",
    },
    "15. 不動産・建設・インフラ": {
        "8801.T": "三井不動産",
        "8802.T": "三菱地所",
        "8830.T": "住友不動産",
        "1925.T": "大和ハウス工業",
        "1928.T": "積水ハウス",
        "1801.T": "大成建設",
        "1802.T": "大林組",
        "1803.T": "清水建設",
        "1812.T": "鹿島建設",
        "3289.T": "東急不動産HD",
    },
}

# コード -> 企業名 / 所属テーマリスト の逆引きマップ（重複対応）
CODE_TO_NAME: dict[str, str] = {}
CODE_TO_SECTORS: dict[str, list[str]] = {}
ALL_TICKERS: list[str] = []

for sec_name, stocks in SECTOR_STOCKS.items():
    for ticker, corp_name in stocks.items():
        CODE_TO_NAME[ticker] = corp_name
        CODE_TO_SECTORS.setdefault(ticker, [])
        if sec_name not in CODE_TO_SECTORS[ticker]:
            CODE_TO_SECTORS[ticker].append(sec_name)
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


with st.spinner("15テーマ（約130銘柄）の最新市場データを取得中..."):
    dfs = load_market_data(ALL_TICKERS)

if not dfs:
    st.error("市場データを取得できませんでした。時間をおいて再読み込みしてください。")
    st.stop()

# 全ユニーク銘柄の指標集計
stock_metrics: dict[str, dict] = {}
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

    stock_metrics[t] = {
        "ティッカー": t,
        "コード": t.replace(".T", ""),
        "企業名": CODE_TO_NAME.get(t, t),
        "所属テーマ": " / ".join(CODE_TO_SECTORS.get(t, [])),
        "直近終値": round(c_now, 1),
        "前日比(%)": round(chg_pct, 2),
        "ギャップ(%)": round(gap_pct, 2),
        "出来高倍率": round(vol_ratio, 2),
        "20日高値比(%)": round(dist_h20_pct, 2),
        "直近高値": round(h_now, 1),
        "直近安値": round(l_now, 1),
        "ATR14": round(atr14, 1),
        "急騰フラグ": is_surge,
    }

all_df = pd.DataFrame(list(stock_metrics.values()))

# ---------------------------------------------------------
# 1. 15テーマ別 前日比変動率サマリー
# ---------------------------------------------------------
st.subheader("1. 15テーマ別 前日比変動率（資金流入ランキング）")

sector_rows = []
for sec_name, stocks in SECTOR_STOCKS.items():
    sec_tickers = [t for t in stocks.keys() if t in stock_metrics]
    if not sec_tickers:
        continue
    sub = pd.DataFrame([stock_metrics[t] for t in sec_tickers])
    top_row = sub.sort_values("前日比(%)", ascending=False).iloc[0]
    up_cnt = int((sub["前日比(%)"] > 0).sum())
    sector_rows.append({
        "テーマ": sec_name,
        "平均前日比(%)": round(float(sub["前日比(%)"].mean()), 2),
        "中央値(%)": round(float(sub["前日比(%)"].median()), 2),
        "上昇銘柄数": f"{up_cnt} / {len(sub)}",
        "急騰合致数": int(sub["急騰フラグ"].sum()),
        "牽引銘柄": f"{top_row['コード']} {top_row['企業名']} ({top_row['前日比(%)']:+.1f}%)",
    })

sector_summary_df = pd.DataFrame(sector_rows).sort_values("平均前日比(%)", ascending=False)
st.dataframe(sector_summary_df, use_container_width=True, hide_index=True)

# ---------------------------------------------------------
# 2. テーマ選択 → 個別株一覧
# ---------------------------------------------------------
st.subheader("2. テーマ別 個別株一覧")

sector_options = ["全テーマ横断（急騰フラグ・上昇率順）"] + list(sector_summary_df["テーマ"])
selected_sector = st.selectbox("確認したいテーマを選択", options=sector_options)

if selected_sector == "全テーマ横断（急騰フラグ・上昇率順）":
    filtered_df = all_df.sort_values(["急騰フラグ", "前日比(%)"], ascending=[False, False])
else:
    sec_tickers = [t for t in SECTOR_STOCKS[selected_sector].keys() if t in stock_metrics]
    filtered_df = pd.DataFrame([stock_metrics[t] for t in sec_tickers]).sort_values("前日比(%)", ascending=False)

display_cols = ["コード", "企業名", "直近終値", "前日比(%)", "出来高倍率", "20日高値比(%)", "急騰フラグ", "所属テーマ"]
st.dataframe(filtered_df[display_cols], use_container_width=True, hide_index=True)

# ---------------------------------------------------------
# 3. 個別株選択 → エントリー・損切り・利確ポイント算出
# ---------------------------------------------------------
st.subheader("3. 個別株トレード設計（エントリー・損切り・利確ポイント）")

stock_choices = filtered_df["ティッカー"].tolist() if not filtered_df.empty else all_df["ティッカー"].tolist()
selected_ticker = st.selectbox(
    "詳細・価格ラインを確認する銘柄を選択",
    options=stock_choices,
    format_func=lambda t: f"{t.replace('.T', '')}｜{CODE_TO_NAME.get(t, t)}（前日比 {stock_metrics[t]['前日比(%)']:+.2f}%）",
)

row_info = stock_metrics[selected_ticker]
sel_df = dfs[selected_ticker]

col_chart, col_plan = st.columns([1.4, 1.6])

with col_chart:
    st.markdown(f"**{row_info['コード']} {row_info['企業名']}**（終値: ¥{row_info['直近終値']:,.1f} / 前日比: {row_info['前日比(%)']:+.2f}%）")
    st.caption(f"所属テーマ: {row_info['所属テーマ']}")
    st.line_chart(sel_df["Close"].tail(60), height=260)
    st.caption(f"直近高値: ¥{row_info['直近高値']:,.1f} ｜ 直近安値: ¥{row_info['直近安値']:,.1f} ｜ 14日ATR: ¥{row_info['ATR14']:,.1f}")

with col_plan:
    default_entry = float(row_info["直近終値"])
    atr_sl = max(default_entry - float(row_info["ATR14"]) * 1.5, 1.0)
    low_sl = float(row_info["直近安値"])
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
chk_sec = c1.checkbox("テーマ全体（複数銘柄）も連れ高している")
chk_news = c2.checkbox("跳ねた材料・テーマの原因を確認した")
chk_cont = c3.checkbox("話題が数日〜数週間続きそうと判断できる")
chk_exit = c4.checkbox("損切り・+20%利確・終値割れ基準を確認した")

if all([chk_sec, chk_news, chk_cont, chk_exit]):
    st.success("全チェック完了。設定した価格ラインと撤退条件を崩さずに執行してください。")
