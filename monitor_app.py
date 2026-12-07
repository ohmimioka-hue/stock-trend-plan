

2026年12月7日(月) 9:04 茂崎 悟司 / Satoshi Mozaki <mozaki426@mec-np.com>:
# app.py  —  テーマ集中トレード 指示書ver.1.0 対応(Streamlit版)

# 起動: streamlit run app.py

# 必要: pip install streamlit yfinance pandas

import pandas as pd

import streamlit as st

import yfinance as yf

 

st.set_page_config(page_title="テーマ集中トレード", layout="wide")

 

# ===== 指示書の数値(固定) =====

VOL_MIN, RSI_BAN, VIX_BAN = 1.5, 85, 50

STOP_STD, STOP_HI = 0.05, 0.08

MAX_PER, MAX_POS, CAP_WEAK = 0.50, 3, 0.25

 

DEFAULT_WATCH = pd.DataFrame([

    ("4498.T", "サイバートラスト", "電子認証・PQC一番手", False),

    ("3788.T", "GMOグローバルサイン・HD", "電子証明書大手", False),

    ("3762.T", "テクマトリックス", "セキュリティ流動性高", False),

    ("4288.T", "アズジェント", "セキュリティ専業", False),

    ("3692.T", "FFRIセキュリティ", "国産セキュリティ代表", False),

    ("PANW", "Palo Alto Networks", "PQC対応一番手", False),

    ("S", "SentinelOne", "決算+自社株買い", False),

    ("NET", "Cloudflare", "PQC標準搭載", False),

    ("CRWD", "CrowdStrike", "業界最大手", False),

    ("FTNT", "Fortinet", "FW大手", False),

], columns=["ティッカー", "名称", "一番手根拠", "高ボラ(-8%)"])

 

 

# ===== データ取得・指標 =====

@st.cache_data(ttl=600, show_spinner=False)

def fetch(t: str, asof: str):

    try:

        df = yf.download(t, period="1y", auto_adjust=False, actions=True, progress=False)

        if df.empty:

            return None

        df.columns = df.columns.get_level_values(0)

        df = df.dropna(subset=["Close", "Volume"])

        if asof:

            df = df[df.index <= pd.Timestamp(asof)]

        return df if len(df) >= 40 else None

    except Exception:

        return None

 

 

def rsi(c, n=14):

    d = c.diff()

    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()

    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()

    return 100 - 100 / (1 + up / dn)

 

 

def indicators(df, vol_days, jump_limit):

    c, v = df["Close"], df["Volume"]

    m = c.ewm(span=12, adjust=False).mean() - c.ewm(span=26, adjust=False).mean()

    hist = m - m.ewm(span=9, adjust=False).mean()

    r = rsi(c)

    return dict(

        date=df.index[-1].date(), close=float(c.iloc[-1]),

        vol_ratio=float(v.iloc[-1] / v.iloc[-1 - vol_days:-1].mean()),

        vol_d1=float(v.iloc[-1] / v.iloc[-2] - 1),

        rsi=float(r.iloc[-1]), rsi_peak5=float(r.iloc[-5:].max()), rsi_prev=float(r.iloc[-2]),

        macd_up=bool(hist.iloc[-1] > hist.iloc[-2]),

        ma5=float(c.rolling(5).mean().iloc[-1]),

        anomaly=bool((c.pct_change().iloc[-5:].abs() > jump_limit).any()),

    )

 

 

def exit_signs(x):

    s = []

    if x["vol_d1"] <= -0.30:

        s.append(f"出来高前日比{x['vol_d1'] * 100:.0f}%")

    if x["rsi_peak5"] > 80 and x["rsi"] < x["rsi_prev"]:

        s.append("RSI80超からの反転")

    return s

 

 

def last_close(t, asof):

    df = fetch(t, asof)

    return None if df is None else float(df["Close"].iloc[-1])

 

 

# ===== サイドバー =====

st.sidebar.header("設定")

asset = st.sidebar.number_input("運用資産(円)", 100_000, 1_000_000_000, 1_000_000, 100_000)

theme = st.sidebar.text_input("テーマ名", "耐量子暗号・サイバーセキュリティ")

strength = st.sidebar.selectbox("テーマ強度(手入力)", ["強", "中", "弱"])

asof_in = st.sidebar.text_input("基準日(空欄=最新 / 例 2026-12-04)", "")

asof = asof_in.strip()

with st.sidebar.expander("仮置き値(指示書に数値なし・要見直し)"):

    vol_days = st.number_input("出来高平均の日数", 5, 60, 20)

    rsi_heat = st.number_input("過熱注意のRSI", 60, 84, 75)

    pullback = st.number_input("押し目判定: 5日線からの乖離%", 1.0, 30.0, 8.0) / 100

    rr = st.number_input("利確目安(損切り幅の倍数)", 1.0, 5.0, 2.0, 0.5)

    jump_limit = st.number_input("データ異常とみなす1日変動%", 20.0, 100.0, 40.0) / 100

 

st.title("テーマ集中トレード")

tab1, tab2 = st.tabs(["スクリーニング", "状況確認"])

 

# ===== スクリーニング =====

with tab1:

    st.caption("銘柄リストは編集・追加できます(日本株は 4498.T の形式)。")

    watch = st.data_editor(DEFAULT_WATCH, num_rows="dynamic", use_container_width=True, key="watch")

    run = st.button("スクリーニング実行", type="primary")

 

    if run:

        if strength == "弱":

            st.warning("弱テーマは待機(キャッシュ100%)。銘柄選定には進みません。")

            st.stop()

 

        with st.spinner("取得中…"):

            vix = last_close("^VIX", asof)

            fx = last_close("JPY=X", asof)

        c1, c2, c3 = st.columns(3)

        c1.metric("テーマ強度", strength)

        c2.metric("VIX", "データ取得不可" if vix is None else f"{vix:.2f}")

        c3.metric("USDJPY", "データ取得不可" if fx is None else f"{fx:.2f}")

 

        ratio = MAX_PER if strength == "強" else CAP_WEAK

        rows = []

        for _, w in watch.dropna(subset=["ティッカー"]).iterrows():

            t, name, why, hi = w["ティッカー"], w["名称"], w["一番手根拠"], bool(w["高ボラ(-8%)"])

            df = fetch(t, asof)

            x = indicators(df, vol_days, jump_limit) if df is not None else None

            if x is None or x["anomaly"]:

                rows.append(dict(t=t, name=name, why=why, ok=False, sort=99,

                                 status="データ取得不可" + ("(異常疑い)" if x else "")))

                continue

            ban = []

            if x["vol_ratio"] < VOL_MIN:

                ban.append(f"出来高{x['vol_ratio']:.2f}倍<{VOL_MIN}")

            if x["rsi"] > RSI_BAN:

                ban.append(f"RSI{x['rsi']:.0f}>{RSI_BAN}")

            if vix is None:

                ban.append("VIX取得不可")

            elif vix > VIX_BAN:

                ban.append(f"VIX{vix:.0f}>{VIX_BAN}")

            stop_pct = STOP_HI if hi else STOP_STD

            ex = exit_signs(x)

            if ban:

                st_txt = "禁止:" + "/".join(ban)

            elif x["rsi"] >= rsi_heat:

                st_txt = "過熱注意"

            elif x["close"] > x["ma5"] * (1 + pullback):

                st_txt = "押し目"

            else:

                st_txt = "今すぐ"

            entry = x["ma5"] if st_txt == "押し目" else x["close"]

            rows.append(dict(

                t=t, name=name, why=why, date=x["date"], close=x["close"],

                volr=x["vol_ratio"], rsi=x["rsi"], macd="↑" if x["macd_up"] else "↓",

                entry=entry, stop=entry * (1 - stop_pct), tp=entry * (1 + stop_pct * rr),

                stop_pct=stop_pct, ok=not ban, sort=0 if st_txt == "今すぐ" else 1,

                status=st_txt + (" ※終了サイン:" + ",".join(ex) if ex else ""), size=""))

 

        # ポジションサイズ(合計100%まで・最大3銘柄・出来高倍率の高い順)

        remain, n = 1.0, 0

        for r in sorted([r for r in rows if r["ok"]], key=lambda r: -r["volr"]):

            if n >= MAX_POS or remain <= 0:

                break

            jp = r["t"].endswith(".T")

            px = r["entry"] if jp else (r["entry"] * fx if fx else None)

            if px is None:

                continue

            unit = 100 if jp else 1

            sh = int(asset * min(ratio, remain) // px // unit * unit)

            if sh <= 0:

                continue

            r["size"] = (f"{sh}株/{sh * px:,.0f}円({sh * px / asset * 100:.0f}%) "

                         f"損切額{sh * px * r['stop_pct']:,.0f}円")

            remain -= sh * px / asset

            n += 1

 

        rows.sort(key=lambda r: r["sort"])

        table, lines = [], [f"【{theme}】強度:{strength}"]

        for r in rows:

            if "close" not in r:

                table.append({"銘柄": f"{r['name']}({r['t']})", "ステータス": r["status"]})

                lines.append(f"{r['name']}({r['t']}) {r['status']} → 株探の実数値を貼ってください")

                continue

            table.append({

                "銘柄": f"{r['name']}({r['t']})", "ステータス": r["status"],

                "基準日": r["date"], "終値": round(r["close"], 2),

                "出来高倍率": round(r["volr"], 2), "RSI": round(r["rsi"]), "MACD": r["macd"],

                "エントリー目安": round(r["entry"], 2),

                "損切り": round(r["stop"], 2), "利確目安": round(r["tp"], 2),

                "サイズ": r["size"], "一番手根拠": r["why"]})

            lines.append(

                f"{r['name']}({r['t']}) {r['status']} | 終値{r['close']:,.2f} 出来高{r['volr']:.2f}倍 "

                f"RSI{r['rsi']:.0f} | エントリー{r['entry']:,.2f} 損切り{r['stop']:,.2f}"

                f"(-{r['stop_pct'] * 100:.0f}%) 利確{r['tp']:,.2f}"

                + (f" | {r['size']}" if r["size"] else ""))

 

        st.dataframe(pd.DataFrame(table), use_container_width=True, hide_index=True)

        st.subheader("コピー用テキスト")

        st.code("\n".join(lines), language=None)

        st.info("数値はyfinance。株探【時系列】と照合してから執行。最終判断と執行は自分で行う。")

 

# ===== 状況確認 =====

with tab2:

    st.caption("1行に「ティッカー,取得価格」。例: 4498.T,2190")

    txt = st.text_area("保有銘柄", "4498.T,2190\nS,31.89", height=120)

    if st.button("状況確認を実行"):

        out = []

        for line in txt.strip().splitlines():

            try:

                t, p = [s.strip() for s in line.split(",")]

                p = float(p)

            except ValueError:

                out.append({"銘柄": line, "判定": "入力形式が不正"})

                continue

            df = fetch(t, asof)

            if df is None:

                out.append({"銘柄": t, "判定": "データ取得不可"})

                continue

            x = indicators(df, vol_days, jump_limit)

            stop = p * (1 - STOP_STD)

            ex = exit_signs(x)

            judge = ("★損切りライン到達。機械的に執行" if x["close"] <= stop

                     else ("撤退検討: " + ",".join(ex)) if ex

                     else "継続(ニュース続報の有無は別途確認)")

            out.append({

                "銘柄": t, "基準日": x["date"], "終値": round(x["close"], 2),

                "損益%": round((x["close"] / p - 1) * 100, 1),

                "損切り": round(stop, 2),

                "損切りまで%": round((x["close"] - stop) / x["close"] * 100, 1),

                "RSI": round(x["rsi"]), "出来高倍率": round(x["vol_ratio"], 2),

                "判定": judge})

        st.dataframe(pd.DataFrame(out), use_container_width=True, hide_index=True)
