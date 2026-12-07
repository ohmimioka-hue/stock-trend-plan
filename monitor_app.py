# app.py — テーマ集中トレード ver.2（テーマ強度の自動判定つき）
# 起動: streamlit run app.py   必要: pip install streamlit yfinance pandas
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

import pandas as pd
import streamlit as st
import yfinance as yf

st.set_page_config(page_title="テーマ集中トレード", layout="wide")

# ===== 指示書の数値(固定) =====
VOL_MIN, RSI_BAN, VIX_BAN = 1.5, 85, 50
STOP_STD, STOP_HI = 0.05, 0.08
MAX_PER, MAX_POS, CAP_WEAK = 0.50, 3, 0.25

# ===== テーマ強度の自動判定（すべて仮置き値・未検証。要見直し） =====
BREADTH_MIN = 0.60     # 25日線より上にいる銘柄の割合
RET20_MIN = 0.05       # 直近20営業日の騰落率（中央値）
VOLUP_MIN = 1.20       # 直近5日の出来高 / 直近20日の平均（中央値）
NEWS_UP = 1.5          # 直近7日のニュース件数 / その前7日
NEWS_MIN = 5           # ニュース増加と見なす最低件数
POS_WORDS = ["最高値", "上昇", "急伸", "好調", "上方修正", "増額", "受注", "拡大", "高騰", "買い", "最高益", "増益"]
NEG_WORDS = ["下落", "急落", "下方修正", "減益", "不祥事", "懸念", "売り", "失速", "暴落", "規制", "赤字", "不正"]

# テーマ名: (ニュース検索語, [(ティッカー, 名称, 根拠, 高ボラ)])
# ★銘柄は私（Claude）が選んだ案です。証券アプリのテーマ構成と必ず照合し、自由に編集してください。
# 日本株は 4498.T、米国株は PANW の形式。どのテーマも6銘柄以上。
THEMES = {
    "サイバーセキュリティ": ("サイバーセキュリティ 株", [
        ("3762.T", "テクマトリックス", "セキュリティ流動性高", False),
        ("3692.T", "FFRIセキュリティ", "国産セキュリティ代表", False),
        ("4288.T", "アズジェント", "セキュリティ専業", False),
        ("4704.T", "トレンドマイクロ", "セキュリティ大手", False),
        ("2326.T", "デジタルアーツ", "Webセキュリティ", False),
        ("4493.T", "サイバーセキュリティクラウド", "WAF", True),
        ("3857.T", "ラック", "セキュリティ運用", False),
        ("PANW", "Palo Alto Networks", "業界大手", False),
        ("CRWD", "CrowdStrike", "業界最大手", False),
        ("FTNT", "Fortinet", "FW大手", False),
        ("ZS", "Zscaler", "クラウドセキュリティ", False),
        ("S", "SentinelOne", "決算+自社株買い", False)]),
    "耐量子計算機暗号": ("耐量子暗号 PQC", [
        ("4498.T", "サイバートラスト", "電子認証・PQC一番手", False),
        ("3788.T", "GMOグローバルサイン・HD", "電子証明書大手", False),
        ("3692.T", "FFRIセキュリティ", "国産セキュリティ代表", False),
        ("4288.T", "アズジェント", "セキュリティ専業", False),
        ("6702.T", "富士通", "量子耐性暗号を研究", False),
        ("6701.T", "NEC", "暗号・セキュリティ", False),
        ("PANW", "Palo Alto Networks", "PQC対応一番手", False),
        ("NET", "Cloudflare", "PQC標準搭載", False),
        ("IBM", "IBM", "PQC標準化に貢献", False)]),
    "半導体": ("半導体 株", [
        ("8035.T", "東京エレクトロン", "製造装置大手", False),
        ("6857.T", "アドバンテスト", "テスタ首位", False),
        ("6146.T", "ディスコ", "切断・研削", False),
        ("7735.T", "SCREEN HD", "洗浄装置", False),
        ("6920.T", "レーザーテック", "検査装置", True),
        ("6723.T", "ルネサスエレクトロニクス", "車載半導体", False),
        ("3436.T", "SUMCO", "ウエハ", False),
        ("NVDA", "NVIDIA", "AI半導体", False),
        ("TSM", "TSMC", "受託製造", False),
        ("AVGO", "Broadcom", "AI向け通信半導体", False)]),
    "量子コンピューター": ("量子コンピューター 株", [
        ("IONQ", "IonQ", "量子専業", True),
        ("RGTI", "Rigetti Computing", "量子専業", True),
        ("QBTS", "D-Wave Quantum", "量子アニーリング", True),
        ("QUBT", "Quantum Computing Inc", "量子専業", True),
        ("IBM", "IBM", "量子大手", False),
        ("6702.T", "富士通", "国産量子コンピューター", False),
        ("6701.T", "NEC", "量子アニーリング", False),
        ("3687.T", "フィックスターズ", "量子ソフト", True)]),
    "レアアース": ("レアアース 株", [
        ("MP", "MP Materials", "米国のレアアース", True),
        ("5714.T", "DOWA HD", "非鉄・リサイクル", False),
        ("5713.T", "住友金属鉱山", "非鉄大手", False),
        ("5706.T", "三井金属", "非鉄・電子材料", False),
        ("5711.T", "三菱マテリアル", "非鉄", False),
        ("8002.T", "丸紅", "商社・資源", False),
        ("8058.T", "三菱商事", "商社・資源", False)]),
    "フィジカルAI": ("フィジカルAI ロボット 株", [
        ("6954.T", "ファナック", "産業ロボット", False),
        ("6506.T", "安川電機", "ロボット・モーター", False),
        ("6861.T", "キーエンス", "センサー", False),
        ("6324.T", "ハーモニック・ドライブ・システムズ", "減速機", True),
        ("6383.T", "ダイフク", "物流自動化", False),
        ("6645.T", "オムロン", "制御機器", False),
        ("TSLA", "Tesla", "ヒューマノイド", False),
        ("NVDA", "NVIDIA", "ロボット向けAI", False)]),
    "人工知能": ("人工知能 AI 株", [
        ("9984.T", "ソフトバンクグループ", "AI投資", True),
        ("3993.T", "PKSHA Technology", "AIソフト", True),
        ("6702.T", "富士通", "AI・IT", False),
        ("6701.T", "NEC", "AI・IT", False),
        ("MSFT", "Microsoft", "AI大手", False),
        ("GOOGL", "Alphabet", "AI大手", False),
        ("PLTR", "Palantir", "AIソフト", True),
        ("NVDA", "NVIDIA", "AI半導体", False)]),
    "データセンター": ("データセンター 株 電力", [
        ("5803.T", "フジクラ", "光ファイバー", True),
        ("5801.T", "古河電気工業", "電線・光", False),
        ("1942.T", "関電工", "電気設備工事", False),
        ("1951.T", "協和エクシオ", "通信設備工事", False),
        ("6501.T", "日立製作所", "電力・IT", False),
        ("9432.T", "NTT", "データセンター", False),
        ("VRT", "Vertiv", "DC電源・冷却", False),
        ("EQIX", "Equinix", "DC運営", False)]),
    "防衛": ("防衛 株 防衛費", [
        ("7011.T", "三菱重工業", "防衛最大手", False),
        ("7013.T", "IHI", "エンジン", False),
        ("7012.T", "川崎重工業", "航空・艦艇", False),
        ("6503.T", "三菱電機", "誘導武器・電子", False),
        ("6701.T", "NEC", "防衛電子", False),
        ("6208.T", "石川製作所", "防衛関連の小型株", True)]),
    "核融合発電": ("核融合 発電 株", [
        ("5801.T", "古河電気工業", "超電導線材", False),
        ("5802.T", "住友電気工業", "超電導線材", False),
        ("7011.T", "三菱重工業", "ITER関連", False),
        ("6330.T", "東洋エンジニアリング", "エンジニアリング", True),
        ("6366.T", "千代田化工建設", "エンジニアリング", True),
        ("1963.T", "日揮ホールディングス", "エンジニアリング", False),
        ("6501.T", "日立製作所", "電力設備", False)]),
    "ドローン": ("ドローン 株", [
        ("6232.T", "ACSL", "国産ドローン", True),
        ("5597.T", "ブルーイノベーション", "ドローン運用", True),
        ("6701.T", "NEC", "ドローン・防衛", False),
        ("AVAV", "AeroVironment", "米国ドローン大手", False),
        ("KTOS", "Kratos Defense", "無人機", True),
        ("RCAT", "Red Cat Holdings", "ドローン", True)]),
    "銀行・金利上昇": ("銀行株 金利", [
        ("8306.T", "三菱UFJ", "メガバンク", False),
        ("8316.T", "三井住友FG", "メガバンク", False),
        ("8411.T", "みずほFG", "メガバンク", False),
        ("8308.T", "りそなHD", "銀行", False),
        ("8309.T", "三井住友トラストHD", "信託銀行", False),
        ("7186.T", "コンコルディアFG", "地方銀行", False),
        ("8331.T", "千葉銀行", "地方銀行", False)]),
    "資源・エネルギー": ("原油 資源株 商社", [
        ("1605.T", "INPEX", "石油開発", False),
        ("5020.T", "ENEOS", "石油元売り", False),
        ("5019.T", "出光興産", "石油元売り", False),
        ("1662.T", "石油資源開発", "石油開発", False),
        ("8058.T", "三菱商事", "商社", False),
        ("8031.T", "三井物産", "商社", False)]),
    "ゲーム関連": ("ゲーム 株", [
        ("7974.T", "任天堂", "ゲーム大手", False),
        ("9684.T", "スクウェア・エニックスHD", "ゲーム", False),
        ("9697.T", "カプコン", "ゲーム", False),
        ("9766.T", "コナミグループ", "ゲーム", False),
        ("7832.T", "バンダイナムコHD", "ゲーム・玩具", False),
        ("3659.T", "ネクソン", "オンラインゲーム", False),
        ("3765.T", "ガンホー・オンライン・エンターテイメント", "ゲーム", True)]),
    "海底資源": ("海底資源 レアアース泥 株", [
        ("6269.T", "三井海洋開発", "海洋設備", True),
        ("6330.T", "東洋エンジニアリング", "エンジニアリング", True),
        ("1963.T", "日揮ホールディングス", "エンジニアリング", False),
        ("1605.T", "INPEX", "石油開発", False),
        ("5713.T", "住友金属鉱山", "非鉄大手", False),
        ("8058.T", "三菱商事", "商社・資源", False),
        ("1662.T", "石油資源開発", "石油開発", False)]),
    "ペロブスカイト太陽電池": ("ペロブスカイト太陽電池 株", [
        ("4204.T", "積水化学工業", "フィルム型ペロブスカイト", False),
        ("4107.T", "伊勢化学工業", "ヨウ素", True),
        ("4115.T", "合同資源", "ヨウ素", True),
        ("6752.T", "パナソニックHD", "太陽電池", False),
        ("4041.T", "日本曹達", "ヨウ素・化学", False),
        ("4188.T", "三菱ケミカルグループ", "化学", False)]),
    "外食": ("外食 株", [
        ("3197.T", "すかいらーくHD", "外食大手", False),
        ("7550.T", "ゼンショーHD", "外食大手", False),
        ("3563.T", "FOOD & LIFE COMPANIES", "スシロー", False),
        ("8153.T", "モスフードサービス", "ハンバーガー", False),
        ("9887.T", "松屋フーズHD", "牛丼", False),
        ("2702.T", "日本マクドナルドHD", "ハンバーガー", False),
        ("7581.T", "サイゼリヤ", "ファミレス", False),
        ("3543.T", "コメダHD", "喫茶", False)]),
    "量子暗号通信": ("量子暗号通信 株", [
        ("6701.T", "NEC", "量子暗号通信", False),
        ("6702.T", "富士通", "量子暗号", False),
        ("9432.T", "NTT", "通信大手", False),
        ("9433.T", "KDDI", "通信大手", False),
        ("6754.T", "アンリツ", "通信計測", False),
        ("6503.T", "三菱電機", "量子通信研究", False),
        ("4498.T", "サイバートラスト", "電子認証・PQC", False)]),
    "仮想通貨": ("仮想通貨 暗号資産 株", [
        ("8473.T", "SBIホールディングス", "暗号資産事業", False),
        ("8698.T", "マネックスグループ", "暗号資産事業", False),
        ("8628.T", "松井証券", "ネット証券", False),
        ("3825.T", "リミックスポイント", "暗号資産関連", True),
        ("8604.T", "野村ホールディングス", "証券大手", False),
        ("COIN", "Coinbase", "取引所", True),
        ("MSTR", "Strategy", "ビットコイン保有", True),
        ("MARA", "MARA Holdings", "マイニング", True)]),
    "国土強靭化": ("国土強靭化 株 建設", [
        ("1812.T", "鹿島建設", "ゼネコン", False),
        ("1801.T", "大成建設", "ゼネコン", False),
        ("1802.T", "大林組", "ゼネコン", False),
        ("1803.T", "清水建設", "ゼネコン", False),
        ("1893.T", "五洋建設", "海洋土木", False),
        ("1860.T", "戸田建設", "ゼネコン", False)]),
    "医療・医薬品": ("製薬 医薬品 株", [
        ("4502.T", "武田薬品工業", "製薬大手", False),
        ("4568.T", "第一三共", "製薬", False),
        ("4519.T", "中外製薬", "製薬", False),
        ("4523.T", "エーザイ", "製薬", False),
        ("4578.T", "大塚HD", "製薬", False),
        ("4507.T", "塩野義製薬", "製薬", False),
        ("4503.T", "アステラス製薬", "製薬", False)]),
    "半導体製造装置": ("半導体製造装置 株", [
        ("8035.T", "東京エレクトロン", "製造装置大手", False),
        ("6857.T", "アドバンテスト", "テスタ首位", False),
        ("6146.T", "ディスコ", "切断・研削", False),
        ("7735.T", "SCREEN HD", "洗浄装置", False),
        ("6920.T", "レーザーテック", "検査装置", True),
        ("6525.T", "KOKUSAI ELECTRIC", "成膜装置", False),
        ("6323.T", "ローツェ", "搬送装置", True),
        ("7729.T", "東京精密", "検査・測定", False)]),
    "食品": ("食品 株", [
        ("2802.T", "味の素", "食品大手", False),
        ("2914.T", "JT", "たばこ・食品", False),
        ("2503.T", "キリンHD", "飲料", False),
        ("2502.T", "アサヒグループHD", "飲料", False),
        ("2269.T", "明治HD", "乳製品", False),
        ("2801.T", "キッコーマン", "調味料", False),
        ("2897.T", "日清食品HD", "即席麺", False)]),
    "地方銀行": ("地方銀行 株", [
        ("7186.T", "コンコルディアFG", "地方銀行", False),
        ("8331.T", "千葉銀行", "地方銀行", False),
        ("8354.T", "ふくおかFG", "地方銀行", False),
        ("8359.T", "八十二銀行", "地方銀行", False),
        ("8334.T", "群馬銀行", "地方銀行", False),
        ("8327.T", "西日本フィナンシャルHD", "地方銀行", False),
        ("8341.T", "七十七銀行", "地方銀行", False)]),
    "情報セキュリティ": ("情報セキュリティ 株", [
        ("4704.T", "トレンドマイクロ", "セキュリティ大手", False),
        ("2326.T", "デジタルアーツ", "Webセキュリティ", False),
        ("4493.T", "サイバーセキュリティクラウド", "WAF", True),
        ("3857.T", "ラック", "セキュリティ運用", False),
        ("3762.T", "テクマトリックス", "セキュリティ流動性高", False),
        ("3692.T", "FFRIセキュリティ", "国産セキュリティ代表", False),
        ("4288.T", "アズジェント", "セキュリティ専業", False),
        ("4498.T", "サイバートラスト", "電子認証", False)]),
    "金利上昇メリット": ("金利上昇 メリット 銀行 保険", [
        ("8306.T", "三菱UFJ", "メガバンク", False),
        ("8316.T", "三井住友FG", "メガバンク", False),
        ("8411.T", "みずほFG", "メガバンク", False),
        ("8766.T", "東京海上HD", "保険", False),
        ("8725.T", "MS&ADインシュアランスGHD", "保険", False),
        ("8630.T", "SOMPOホールディングス", "保険", False),
        ("8601.T", "大和証券グループ本社", "証券", False)]),
    "自動運転車": ("自動運転 株", [
        ("7203.T", "トヨタ自動車", "自動車大手", False),
        ("6902.T", "デンソー", "車載部品", False),
        ("7267.T", "本田技研工業", "自動車", False),
        ("7270.T", "SUBARU", "運転支援", False),
        ("6723.T", "ルネサスエレクトロニクス", "車載半導体", False),
        ("6770.T", "アルプスアルパイン", "車載部品", False),
        ("TSLA", "Tesla", "自動運転", False)]),
}
assert all(len(v[1]) >= 6 for v in THEMES.values())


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


# ===== テーマ強度（株価ベース + ニュース確認） =====
def theme_price_stats(tickers, asof, jump_limit):
    br, ret, vup, n = [], [], [], 0
    for t in tickers:
        df = fetch(t, asof)
        if df is None:
            continue
        c, v = df["Close"], df["Volume"]
        if (c.pct_change().iloc[-5:].abs() > jump_limit).any():
            continue
        n += 1
        br.append(float(c.iloc[-1] > c.rolling(25).mean().iloc[-1]))
        ret.append(float(c.iloc[-1] / c.iloc[-21] - 1))
        vup.append(float(v.iloc[-5:].mean() / v.iloc[-25:-5].mean()))
    if n < 3:
        return None
    s = pd.Series
    return dict(n=n, breadth=s(br).mean(), ret20=s(ret).median(), volup=s(vup).median())


@st.cache_data(ttl=1800, show_spinner=False)
def theme_news(query: str):
    """Google Newsの見出しから、直近7日/その前7日の件数と好悪の語句を数える。失敗時はNone"""
    try:
        url = ("https://news.google.com/rss/search?q=" + urllib.parse.quote(query + " when:14d")
               + "&hl=ja&gl=JP&ceid=JP:ja")
        raw = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}),
                                     timeout=10).read()
        now = datetime.now(timezone.utc)
        recent = prev = pos = neg = 0
        heads = []
        for it in ET.fromstring(raw).iter("item"):
            title = re.sub(r"\s", "", it.findtext("title") or "")
            when = parsedate_to_datetime(it.findtext("pubDate"))
            age = now - when
            heads.append((when, it.findtext("title") or "", it.findtext("source") or "", it.findtext("link") or ""))
            if age <= timedelta(days=7):
                recent += 1
                pos += sum(w in title for w in POS_WORDS)
                neg += sum(w in title for w in NEG_WORDS)
            elif age <= timedelta(days=14):
                prev += 1
        heads.sort(key=lambda h: h[0], reverse=True)
        return dict(recent=recent, prev=prev, pos=pos, neg=neg, heads=heads[:5])
    except Exception:
        return None


def judge(price, news):
    """株価で強中弱を決め、ニュースで確認。強はニュースが悪くない時だけ。ニュース不明なら強→中"""
    if price is None:
        return "判定不能", 0, "データ不足"
    pts = int(price["breadth"] >= BREADTH_MIN) + int(price["ret20"] >= RET20_MIN) + int(price["volup"] >= VOLUP_MIN)
    level = {3: "強", 2: "中"}.get(pts, "弱")
    if news is None:
        note = "ニュース取得不可"
        if level == "強":
            level, note = "中", "ニュース取得不可のため強→中"
        return level, pts, note
    up = news["recent"] >= NEWS_MIN and news["recent"] >= NEWS_UP * max(news["prev"], 1)
    bad = news["neg"] > news["pos"]
    note = f"ニュース{news['recent']}件(前週{news['prev']}件)" + ("・増加" if up else "") + \
           f"・好材料語{news['pos']}/悪材料語{news['neg']}"
    if level == "強" and bad:
        level, note = "中", note + " → 悪材料が多く強→中"
    return level, pts, note


# ===== サイドバー =====
st.sidebar.header("設定")
asset = st.sidebar.number_input("運用資産(円)", 100_000, 1_000_000_000, 1_000_000, 100_000)
asof = st.sidebar.text_input("基準日(空欄=最新 / 例 2026-12-04)", "").strip()
with st.sidebar.expander("仮置き値(指示書に数値なし・要見直し)"):
    vol_days = st.number_input("出来高平均の日数", 5, 60, 20)
    rsi_heat = st.number_input("過熱注意のRSI", 60, 84, 75)
    pullback = st.number_input("押し目判定: 5日線からの乖離%", 1.0, 30.0, 8.0) / 100
    rr = st.number_input("利確目安(損切り幅の倍数)", 1.0, 5.0, 2.0, 0.5)
    jump_limit = st.number_input("データ異常とみなす1日変動%", 20.0, 100.0, 40.0) / 100

st.title("テーマ集中トレード")
tab0, tab1, tab2 = st.tabs(["テーマ監視", "スクリーニング", "状況確認"])

# ===== テーマ監視 =====
with tab0:
    st.caption("株価の動き（25日線の上にいる銘柄の割合・20日騰落率・出来高の増加）で強さを出し、"
               "ニュースの件数と語句で確認します。基準値は仮置きで、未検証です。")
    show_all = st.checkbox("弱いテーマも表示", False)
    all_ck = st.checkbox("全テーマを更新（数分かかります）", False)
    pick = st.multiselect("更新するテーマ", list(THEMES), default=["サイバーセキュリティ", "半導体", "量子コンピューター", "人工知能", "データセンター"])
    if all_ck:
        pick = list(THEMES)
    if st.button("テーマ強度を更新", type="primary"):
        res = dict(st.session_state.get("themes", {}))
        with st.spinner("取得中…（初回は数分かかります）"):
            for name in pick:
                q, items = THEMES[name]
                p = theme_price_stats([i[0] for i in items], asof, jump_limit)
                nw = theme_news(q) if not asof else None  # 基準日指定時は過去ニュースを取れない
                lv, pts, note = judge(p, nw)
                res[name] = dict(level=lv, pts=pts, note=note, p=p, news=nw)
        st.session_state["themes"] = res
    res = st.session_state.get("themes")
    if res:
        order = {"強": 0, "中": 1, "弱": 2, "判定不能": 3}
        rows = []
        for name, r in sorted(res.items(), key=lambda kv: (order[kv[1]["level"]], -kv[1]["pts"])):
            if r["level"] in ("弱", "判定不能") and not show_all:
                continue
            p = r["p"]
            rows.append({"テーマ": name, "強度": r["level"],
                         "25日線上の割合": f"{p['breadth'] * 100:.0f}%" if p else "-",
                         "20日騰落(中央値)": f"{p['ret20'] * 100:+.1f}%" if p else "-",
                         "出来高(5日/20日)": f"{p['volup']:.2f}倍" if p else "-",
                         "ニュース": r["note"]})
        if rows:
            st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
        else:
            st.info("強・中のテーマはありません。")
        for name, r in res.items():
            if r["level"] in ("強", "中") or show_all:
                with st.expander(f"{name}（{r['level']}）のニュース"):
                    heads = (r.get("news") or {}).get("heads") or []
                    if not heads:
                        st.write("ニュースを取得できませんでした。")
                    for when, title, src, link in heads:
                        st.markdown(f"- {when.astimezone().strftime('%m/%d')} [{title.replace('[', '(').replace(']', ')')}]({link})" + (f"（{src}）" if src else ""))
        st.caption("強=株価の3条件すべて+ニュースが悪くない。中=2条件、または強でもニュース不明・悪材料多め。"
                   "ニュースの語句判定は見出しの単純な数え上げで、精度は低めです。")

# ===== スクリーニング =====
with tab1:
    res = st.session_state.get("themes", {})
    names = list(THEMES)
    theme = st.selectbox("テーマ", names, format_func=lambda n: f"{n}（自動:{res[n]['level']}）" if n in res else n)
    auto = res.get(theme, {}).get("level")
    manual = st.selectbox("強度", ["自動(テーマ監視の結果)", "強", "中", "弱"])
    strength = auto if manual.startswith("自動") else manual
    if strength in (None, "判定不能"):
        st.warning("先に「テーマ監視」で更新するか、強度を手動で選んでください。")
    st.caption("銘柄リストは編集・追加できます(日本株は 4498.T の形式)。テーマを切り替えると初期化されます。")
    watch = st.data_editor(
        pd.DataFrame(THEMES[theme][1], columns=["ティッカー", "名称", "一番手根拠", "高ボラ(-8%)"]),
        num_rows="dynamic", use_container_width=True, key=f"watch_{theme}")
    run = st.button("スクリーニング実行", type="primary")

    if run and strength in (None, "判定不能"):
        st.stop()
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
            judge_txt = ("★損切りライン到達。機械的に執行" if x["close"] <= stop
                         else ("撤退検討: " + ",".join(ex)) if ex
                         else "継続(ニュース続報の有無は別途確認)")
            out.append({
                "銘柄": t, "基準日": x["date"], "終値": round(x["close"], 2),
                "損益%": round((x["close"] / p - 1) * 100, 1),
                "損切り": round(stop, 2),
                "損切りまで%": round((x["close"] - stop) / x["close"] * 100, 1),
                "RSI": round(x["rsi"]), "出来高倍率": round(x["vol_ratio"], 2),
                "判定": judge_txt})
        st.dataframe(pd.DataFrame(out), use_container_width=True, hide_index=True)
