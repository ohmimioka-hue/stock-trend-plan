import json
from pathlib import Path
import numpy as np
import pandas as pd
import streamlit as st
import yfinance as yf

st.set_page_config(
    page_title="日本株スイング攻撃仕様 売買＆損益管理",
    layout="centered",
    initial_sidebar_state="collapsed",
)

st.markdown("### 日本株スイング攻撃仕様（100株単位）")
st.caption("LONG限定・TOPIX 75MA・10日高値ブレイク・Risk 1.5%・EMA20撤退・上限3枠")

with st.expander("📋 スイング攻撃仕様の運用ルール", expanded=False):
  st.markdown("""
  **【攻撃仕様のコア設計】**
  * **100株単位のリスク制限：** 100株買ったときの「1.5 ATR損切り額」が **1R（1.5%＝100万円で15,000円）** 以内に収まる銘柄だけを対象とする（100株で15,000円を超える値嵩株は自動除外）。
  * **集中・偏り許容（最大3枠）：** セクター分散はせず、20日騰落率が高い強い銘柄から上位最大3枠まで集中投資する。
  * **回転重視の出口：** スイングの利益を残すため、**終値がEMA20を割ったら翌日寄りで機械的に撤退**する。
  * **注意：** 決算発表日の前日引けまでに原則手仕舞い（ストップ安ギャップ回避）。
  """)

DATA_DIR = Path("portfolio_data_jp_swing")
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


def calc_lot_100_shares(
    entry_price: float, stop_price: float, risk_jpy: float
) -> tuple[int, float]:
  stop_dist = entry_price - stop_price
  if stop_dist <= 0.5:
    return 0, 0.0
  loss_per_100 = stop_dist * 100.0
  lots = int(risk_jpy // loss_per_100)
  shares = lots * 100
  return max(shares, 0), shares * stop_dist


if "jp_positions" not in st.session_state:
  st.session_state.jp_positions = load_json(POS_FILE, [])
if "jp_closed_trades" not in st.session_state:
  st.session_state.jp_closed_trades = load_json(CLOSED_FILE, [])

with st.expander("⚙️ スイング攻撃ルール・資金設定", expanded=False):
  capital_init = st.number_input(
      "初期資金（円）", min_value=100000, value=1000000, step=100000
  )
  risk_pct = st.number_input(
      "1トレード許容損失（%）",
      min_value=0.2,
      max_value=5.0,
      value=1.50,
      step=0.10,
  )
  atr_mult = st.number_input(
      "損切り幅（14日ATR × 倍率）",
      min_value=0.5,
      max_value=5.0,
      value=1.5,
      step=0.25,
  )
  min_ret_20d = st.number_input(
      "最低20日騰落率（%）", min_value=0.0, max_value=30.0, value=5.0, step=1.0
  )
  max_positions = st.number_input(
      "同時保有上限（枠）", min_value=1, max_value=10, value=3, step=1
  )

# 流動性・ボラティリティ重視の日本株スイング監視プール（東証プライム・グロース中心 約150銘柄）
JP_POOL = {
    "215A": "タイミー", "5253": "カバー", "9166": "GENDA", "5595": "QPS研究所",
    "3692": "FFRIセキュリティ", "4478": "フリー", "4485": "JTOWER", "4180": "Appier",
    "4477": "BASE", "3993": "PKSHA", "4385": "メルカリ", "2413": "エムスリー",
    "3659": "ネクソン", "4755": "楽天グループ", "4689": "LINEヤフー", "9432": "NTT",
    "9433": "KDDI", "9434": "ソフトバンク", "5032": "ANYCOLOR", "7011": "三菱重工業",
    "7012": "川崎重工業", "7013": "IHI", "6501": "日立製作所", "6503": "三菱電機",
    "6701": "NEC", "6702": "富士通", "6758": "ソニーG", "6752": "パナソニックHD",
    "6506": "安川電機", "6301": "コマツ", "6305": "日立建機", "6367": "ダイキン",
    "7735": "SCREEN", "6723": "ルネサス", "6963": "ローム", "6971": "京セラ",
    "6981": "村田製作所", "6762": "TDK", "6594": "ニデック", "7751": "キヤノン",
    "7733": "オリンパス", "4901": "富士フイルム", "5801": "古河電工", "5802": "住友電工",
    "5803": "フジクラ", "3436": "SUMCO", "4005": "住友化学", "4188": "三菱ケミカル",
    "4062": "イビデン", "6967": "新光電工", "8306": "三菱UFJ", "8316": "三井住友FG",
    "8411": "みずほFG", "8308": "りそなHD", "8309": "三井住友トラスト", "7182": "ゆうちょ銀行",
    "8604": "野村HD", "8601": "大和証券G", "8591": "オリックス", "8766": "東京海上HD",
    "8725": "MS&AD", "8750": "第一生命HD", "8058": "三菱商事", "8031": "三井物産",
    "8001": "伊藤忠商事", "8002": "丸紅", "8053": "住友商事", "2768": "双日",
    "1605": "INPEX", "5020": "ENEOS", "5019": "出光興産", "5401": "日本製鉄",
    "5411": "JFE", "5713": "住友金属鉱山", "5706": "三井金属", "9101": "日本郵船",
    "9104": "商船三井", "9107": "川崎汽船", "9201": "JAL", "9202": "ANA",
    "9020": "JR東日本", "9022": "JR東海", "8801": "三井不動産", "8802": "三菱地所",
    "8830": "住友不動産", "1925": "大和ハウス", "1928": "積水ハウス", "1801": "大成建設",
    "1802": "大林組", "1803": "清水建設", "1812": "鹿島建設", "7203": "トヨタ自動車",
    "7267": "ホンダ", "7201": "日産自動車", "7269": "スズキ", "7270": "SUBARU",
    "7202": "いすゞ", "5108": "ブリヂストン", "6902": "デンソー", "7259": "アイシン",
    "3092": "ZOZO", "3382": "セブン&アイ", "8267": "イオン", "7532": "パンパシHD",
    "3086": "Jフロント", "8233": "高島屋", "9843": "ニトリHD", "2802": "味の素",
    "2502": "アサヒGHD", "2503": "キリンHD", "2914": "JT", "4452": "花王",
    "4911": "資生堂", "4502": "武田薬品", "4503": "アステラス", "4523": "エーザイ",
    "4507": "塩野義製薬", "4578": "大塚HD", "9501": "東京電力HD", "9503": "関西電力",
    "9502": "中部電力", "9531": "東京ガス", "4661": "オリエンタルランド", "9602": "東宝",
    "9697": "カプコン", "7832": "バンダイナムコ", "6460": "セガサミー", "3656": "KLab",
    "3903": "gumi", "2432": "ディー・エヌ・エー", "2121": "MIXI", "4751": "サイバーエージェント",
    "6098": "リクルートHD", "2181": "パーソルHD", "2371": "カカクコム", "4324": "電通グループ",
    "6178": "日本郵政", "9735": "セコム", "4684": "オービック", "4704": "トレンドマイクロ",
    "3769": "GMOペイメント", "3923": "ラクス", "4443": "Sansan", "4186": "東京応化工業",
    "6526": "ソシオネクスト", "6871": "日本マイクロニクス", "6315": "TOWA", "6254": "野村マイクロ",
}

INDEX_TICKER = "1306.T"  # TOPIX連動型ETFを地合い指標に使用
ALL_TICKERS = [INDEX_TICKER] + [f"{c}.T" for c in JP_POOL.keys()]


@st.cache_data(ttl=1800)
def load_jp_data(tickers: list[str]) -> dict[str, pd.DataFrame]:
  raw = yf.download(
      tickers,
      period="6mo",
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


if st.button("🔄 日本株市場データを更新", use_container_width=True):
  st.cache_data.clear()

with st.spinner("日本株スイング監視プール（約150銘柄）を取得中..."):
  data = load_jp_data(ALL_TICKERS)

all_closed_df = pd.DataFrame(st.session_state.jp_closed_trades)
realized_pnl_jpy = (
    float(all_closed_df["pnl_jpy"].sum()) if not all_closed_df.empty else 0.0
)
current_capital_jpy = capital_init + realized_pnl_jpy
risk_jpy = current_capital_jpy * (risk_pct / 100.0)

# 地合い判定（TOPIX ETF vs 75MA）
idx_df = data.get(INDEX_TICKER)
market_bull = False
if idx_df is not None and len(idx_df) >= 75:
  idx_close = float(idx_df["Close"].iloc[-1])
  idx_sma75 = float(idx_df["Close"].rolling(75).mean().iloc[-1])
  market_bull = idx_close > idx_sma75
  idx_diff = ((idx_close / idx_sma75) - 1.0) * 100.0
  if market_bull:
    st.success(
        f"**地合い：上昇基調（LONG許可）**｜TOPIX連動 ¥{idx_close:,.1f} ＞ 75MA"
        f" ¥{idx_sma75:,.1f}（{idx_diff:+.1f}%）"
    )
  else:
    st.warning(
        f"**地合い：調整基調（新規LONG停止）**｜TOPIX連動 ¥{idx_close:,.1f} ＜"
        f" 75MA ¥{idx_sma75:,.1f}（{idx_diff:+.1f}%）"
    )
else:
  st.warning("TOPIX（1306.T）の75日線データ取得中です。")

# 保有中ポジション計算
unrealized_total_jpy = 0.0
pos_cards = []
held_codes = set()

for idx, pos in enumerate(st.session_state.jp_positions):
  code = pos["code"]
  held_codes.add(code)
  t_sym = f"{code}.T"
  entry_p = float(pos["entry_price"])
  shares = int(pos["shares"])
  init_sl = float(pos["stop_price"])

  df = data.get(t_sym)
  if df is not None and len(df) >= 20:
    last_close = float(df["Close"].iloc[-1])
    ema20 = float(df["Close"].ewm(span=20, adjust=False).mean().iloc[-1])
    unrl_jpy = (last_close - entry_p) * shares
    unrl_pct = ((last_close / entry_p) - 1.0) * 100.0
    r_dist = max(entry_p - init_sl, 1.0)
    be_target = entry_p + 2.0 * r_dist
    exit_alert = last_close < ema20
  else:
    last_close = entry_p
    ema20 = 0.0
    unrl_jpy = 0.0
    unrl_pct = 0.0
    be_target = entry_p
    exit_alert = False

  unrealized_total_jpy += unrl_jpy
  pos_cards.append({
      "idx": idx,
      "code": code,
      "name": JP_POOL.get(code, code),
      "entry": entry_p,
      "shares": shares,
      "init_sl": init_sl,
      "last_close": last_close,
      "ema20": ema20,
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
    f" ({risk_pct}%) ｜ 保有枠: {len(st.session_state.jp_positions)} /"
    f" {max_positions}枠"
)

tab_sig, tab_pos, tab_pnl = st.tabs(
    ["📡 スイングシグナル", "📦 保有中管理", "📊 確定損益管理"]
)

with tab_sig:
  open_slots = max(int(max_positions) - len(st.session_state.jp_positions), 0)
  signals = []
  rows = []

  for code, name in JP_POOL.items():
    df = data.get(f"{code}.T")
    if df is None or len(df) < 30:
      continue
    close = df["Close"]
    high = df["High"]

    last_close = float(close.iloc[-1])
    ret_20d = (last_close / float(close.iloc[-21]) - 1.0) * 100.0
    ema20 = float(close.ewm(span=20, adjust=False).mean().iloc[-1])
    h10 = float(high.iloc[-11:-1].max())
    atr14 = float(calc_atr14_series(df).iloc[-1])

    if np.isnan(atr14):
      continue

    stop_dist = max(atr14 * atr_mult, 1.0)
    stop_price = max(last_close - stop_dist, 1.0)
    shares, actual_risk = calc_lot_100_shares(last_close, stop_price, risk_jpy)
    notional_jpy = int(shares * last_close)

    # 資金自体が買付余力（現在基準資金）を超えないかもチェック
    can_afford = (shares >= 100) and (notional_jpy <= current_capital_jpy * 0.8)
    qualified = (ret_20d > min_ret_20d) and (last_close > ema20)
    breakout = last_close > h10
    is_signal = (
        market_bull
        and qualified
        and breakout
        and can_afford
        and (code not in held_codes)
    )

    if is_signal:
      signals.append({
          "code": code,
          "name": name,
          "close": last_close,
          "stop": stop_price,
          "ema20": ema20,
          "shares": shares,
          "notional": notional_jpy,
          "risk": actual_risk,
          "ret_20d": ret_20d,
      })

    rows.append({
        "コード": code,
        "銘柄名": name,
        "終値": round(last_close, 1),
        "20日(%)": round(ret_20d, 1),
        "10日高値": round(h10, 1),
        "EMA20": round(ema20, 1),
        "SL": round(stop_price, 1),
        "100株株数": shares,
        "状態": (
            "SWING LONG"
            if is_signal
            else (
                "100株リスク超過"
                if (qualified and breakout and not can_afford)
                else ("Breakout" if (qualified and breakout) else "-")
            )
        ),
    })

  # 20日騰落率が高い順にランキング（偏りOK・強い銘柄に集中）
  signals.sort(key=lambda x: x["ret_20d"], reverse=True)

  st.markdown(f"#### 今日のスイングLONG上位（残り空き枠：{open_slots}枠）")
  if not market_bull:
    st.info("TOPIXが75MAを下回っているため、新規スイングエントリーは見送りです。")
  elif open_slots == 0:
    st.info(f"同時保有上限（{max_positions}枠）に達しています。")
  elif not signals:
    st.info("100株単位のリスク条件を満たす新規スイングシグナルはありません。")
  else:
    for s in signals[:open_slots]:
      with st.container(border=True):
        st.markdown(
            f"**{s['code']} {s['name']}** — `SWING LONG`（20日:"
            f" {s['ret_20d']:+.1f}%）"
        )
        c1, c2 = st.columns(2)
        c1.metric(
            "推奨株数（100株単位）",
            f"{s['shares']} 株",
            f"建玉 ¥{s['notional']:,} / 1R ¥{s['risk']:,.0f}",
        )
        c2.metric(
            "目安価格 / 自動SL", f"¥{s['close']:,.1f}", f"SL: ¥{s['stop']:,.1f}"
        )
        st.caption(f"撤退目安（終値EMA20割れ）: **¥{s['ema20']:,.1f}**")
    if len(signals) > open_slots:
      st.caption(
          "次点候補（枠超過）: "
          + ", ".join(f"{x['code']}{x['name']}" for x in signals[open_slots:5])
      )

  st.markdown("#### 監視プール一覧（20日騰落率順）")
  if rows:
    st.dataframe(
        pd.DataFrame(rows).sort_values("20日(%)", ascending=False),
        use_container_width=True,
        hide_index=True,
    )

with tab_pos:
  st.markdown("#### 保有ポジションの追加（100株単位・SL＆株数自動計算）")
  code_options = [f"{c} : {n}" for c, n in JP_POOL.items()]
  sel_str = st.selectbox("銘柄を選択", code_options, key="jp_sel_sym")
  add_code = sel_str.split(" : ")[0]
  sym_df = data.get(f"{add_code}.T")

  default_entry = (
      round(float(sym_df["Close"].iloc[-1]), 1)
      if sym_df is not None and not sym_df.empty
      else 1000.0
  )
  default_atr = (
      float(calc_atr14_series(sym_df).iloc[-1])
      if sym_df is not None and len(sym_df) >= 15
      else 30.0
  )
  if np.isnan(default_atr):
    default_atr = 30.0

  auto_stop_dist = max(default_atr * atr_mult, 1.0)
  c_in1, c_in2 = st.columns(2)
  input_entry = c_in1.number_input(
      "約定単価（円）",
      min_value=1.0,
      value=float(default_entry),
      step=1.0,
      format="%.1f",
      key="jp_entry_in",
  )
  dynamic_sl = round(max(float(input_entry) - auto_stop_dist, 1.0), 1)
  input_sl = c_in2.number_input(
      "初期損切りSL（円）",
      min_value=1.0,
      value=float(dynamic_sl),
      step=1.0,
      format="%.1f",
      key="jp_sl_in",
  )

  calc_shares, calc_risk = calc_lot_100_shares(
      float(input_entry), float(input_sl), risk_jpy
  )
  calc_notional = int(calc_shares * float(input_entry))

  if calc_shares >= 100:
    st.success(
        f"**自動計算 適正株数：{calc_shares} 株**（想定建玉 ¥{calc_notional:,} ／ 損切り時リスク ¥{calc_risk:,.0f} / 上限¥{risk_jpy:,.0f}）"
    )
  else:
    loss_100 = (float(input_entry) - float(input_sl)) * 100
    st.warning(
        f"100株あたりの損切りリスク（約¥{loss_100:,.0f}）が1R上限（¥{risk_jpy:,.0f}）を超えるため、適正株数は0株です。"
    )

  if st.button("➕ 自動計算株数で保有登録する", use_container_width=True):
    if len(st.session_state.jp_positions) >= max_positions:
      st.error(f"同時保有上限（{max_positions}枠）を超えています。")
    elif add_code in held_codes:
      st.error(f"{add_code} はすでに保有中です。")
    elif calc_shares < 100:
      st.error("100株単位でリスク上限に収まらないため登録できません。")
    else:
      st.session_state.jp_positions.append({
          "code": add_code,
          "shares": int(calc_shares),
          "entry_price": float(input_entry),
          "stop_price": float(input_sl),
      })
      save_json(POS_FILE, st.session_state.jp_positions)
      st.rerun()

  st.markdown("#### 現在の保有中ポジション")
  if not pos_cards:
    st.info("現在保有中のポジションはありません。")
  else:
    for pc in pos_cards:
      with st.container(border=True):
        st.markdown(
            f"**{pc['code']} {pc['name']}**｜{pc['shares']}株 @"
            f" ¥{pc['entry']:,.1f}（現在値 ¥{pc['last_close']:,.1f}）"
        )
        if pc["exit_alert"]:
          st.error(
              f"⚠️ **スイング撤退シグナル**：終値 ¥{pc['last_close']:,.1f} ＜"
              f" EMA20 ¥{pc['ema20']:,.1f}"
          )
        else:
          st.caption(
              f"撤退基準EMA20: **¥{pc['ema20']:,.1f}** ｜ 初期SL:"
              f" **¥{pc['init_sl']:,.1f}** ｜ 建値SL目安（+2R）:"
              f" **¥{pc['be_target']:,.1f}**"
          )

        st.metric(
            "評価損益",
            f"¥{pc['unrl_jpy']:+,.0f}",
            f"{pc['unrl_pct']:+.2f}%",
        )

        with st.expander(f"{pc['code']} {pc['name']} を決済して確定損益に記録"):
          with st.form(f"jp_close_{pc['idx']}"):
            exit_p_in = st.number_input(
                "決済約定単価（円）",
                min_value=1.0,
                value=float(round(pc["last_close"], 1)),
                step=1.0,
                format="%.1f",
                key=f"jp_exit_p_{pc['idx']}",
            )
            exit_d_in = st.date_input("決済日", key=f"jp_exit_d_{pc['idx']}")
            if st.form_submit_button(
                "✅ 決済確定して履歴へ移動", use_container_width=True
            ):
              pnl_val = (float(exit_p_in) - pc["entry"]) * pc["shares"]
              st.session_state.jp_closed_trades.append({
                  "date": str(exit_d_in),
                  "code": pc["code"],
                  "name": pc["name"],
                  "shares": pc["shares"],
                  "entry": pc["entry"],
                  "exit": float(exit_p_in),
                  "pnl_jpy": round(pnl_val, 0),
              })
              save_json(CLOSED_FILE, st.session_state.jp_closed_trades)
              st.session_state.jp_positions.pop(pc["idx"])
              save_json(POS_FILE, st.session_state.jp_positions)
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
          for c in ["date", "code", "name", "shares", "entry", "exit", "pnl_jpy"]
          if c in filtered_df.columns
      ]
      st.dataframe(
          filtered_df[disp_cols], use_container_width=True, hide_index=True
      )

    with st.expander("履歴データの削除・リセット"):
      if st.button("🗑️ 全確定履歴を削除", type="secondary"):
        st.session_state.jp_closed_trades = []
        save_json(CLOSED_FILE, [])
        st.rerun()
