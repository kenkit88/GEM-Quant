import streamlit as st
import yfinance as yf
import pandas as pd
import time
import plotly.graph_objects as go
from deep_translator import GoogleTranslator
from st_keyup import st_keyup  # 🚀 引入即時鍵盤監聽套件

# ==========================================
# 1. 頁面全域設定
# ==========================================
st.set_page_config(
    page_title="GEM AI 量化終端", 
    page_icon="🖥️", 
    layout="wide",
    initial_sidebar_state="expanded"
)

# ==========================================
# 2. 核心快取函數 (資料抓取)
# ==========================================
@st.cache_data 
def get_sp500_components():
    """抓取 S&P 500 完整名單與板塊資訊"""
    url = 'https://en.wikipedia.org/wiki/List_of_S%26P_500_companies'
    headers = {'User-Agent': 'Mozilla/5.0'}
    table = pd.read_html(url, storage_options=headers)[0]
    # 修正：補上 regex=False 消除 Pandas 官方未來版本警告
    table['Symbol'] = table['Symbol'].str.replace('.', '-', regex=False)
    return table

@st.cache_data 
def get_nasdaq100_tickers():
    url = 'https://en.wikipedia.org/wiki/Nasdaq-100'
    headers = {'User-Agent': 'Mozilla/5.0'}
    table = pd.read_html(url, storage_options=headers, match='Ticker')[0]
    return [ticker.replace('.', '-') for ticker in table['Ticker'].tolist()]

def create_mini_candle_chart(df):
    x_dates = df.index.strftime('%Y-%m-%d')
    fig = go.Figure(data=[go.Candlestick(
        x=x_dates, 
        open=df['Open'], high=df['High'],
        low=df['Low'], close=df['Close'],
        increasing_line_color='#26a69a', 
        decreasing_line_color='#ef5350', 
        showlegend=False
    )])
    
    max_high = df['High'].max()
    max_high_date = df['High'].idxmax().strftime('%Y-%m-%d')
    fig.add_annotation(
        x=max_high_date, y=max_high, text=f"▲ Max: {max_high:,.0f}",
        showarrow=True, arrowhead=1, ax=0, ay=-22,  
        font=dict(color="#FFD700", size=11, family="Arial"), arrowcolor="#FFD700"
    )
    fig.update_xaxes(type='category', visible=False, rangeslider=dict(visible=False))
    fig.update_layout(
        margin=dict(l=5, r=5, t=15, b=0), height=130, yaxis=dict(visible=False),
        paper_bgcolor='rgba(0,0,0,0)', plot_bgcolor='rgba(0,0,0,0)'
    )
    return fig

@st.cache_data(ttl=300)
def get_market_overview():
    indices = {"^DJI": "道瓊工業指數", "^GSPC": "標普 500", "^IXIC": "納斯達克"}
    overview_data = []
    
    for ticker, name in indices.items():
        try:
            stock = yf.Ticker(ticker)
            df = stock.history(period="3mo")
            if df.empty or len(df) < 15: continue
                
            current_price = df['Close'].iloc[-1]
            prev_price = df['Close'].iloc[-2]
            abs_change = current_price - prev_price
            pct_change = (abs_change / prev_price) * 100
            
            df['B1'] = df['Close'] < df['Close'].shift(4)
            df['NT_Buy'] = df['B1'].groupby((~df['B1']).cumsum()).cumcount() + 1
            df.loc[~df['B1'], 'NT_Buy'] = 0
            
            df['S1'] = df['Close'] > df['Close'].shift(4)
            df['NT_Sell'] = df['S1'].groupby((~df['S1']).cumsum()).cumcount() + 1
            df.loc[~df['S1'], 'NT_Sell'] = 0
            
            overview_data.append({
                "name": name, "price": current_price, "change_abs": abs_change,
                "change_pct": pct_change, "alert_buy": df['NT_Buy'].iloc[-3:].max() == 9,
                "alert_sell": df['NT_Sell'].iloc[-3:].max() == 9, "history_df": df
            })
        except Exception: pass
            
    return overview_data

# ==========================================
# 3. 側邊欄 UI 設計
# ==========================================
with st.sidebar:
    st.title("⚙️ 終端機控制台")
    st.divider()
    
    st.subheader("1. 策略引擎")
    strategy_choice = st.radio("選擇主策略", ["符合任一策略", "只找箱體突破", "只找神奇九轉", "同時符合兩者"], label_visibility="collapsed")
    nine_turn_mode = st.radio("神奇九轉模式", ["標準版 (當日必須是9)", "放寬版 (近3日內有9)"])
    direction = st.radio("掃描方向", ["找買點 (向下9轉)", "找賣點 (向上9轉)", "雙向全能掃描 (同時看多空)"])
    st.divider()
    
    st.subheader("2. 目標市場與濾網")
    pool_choice = st.selectbox(
        "掃描範圍",
        options=[
            "快速測試 (40檔權值股)", 
            "全面掃描 (S&P 500)", 
            "科技巨頭 (Nasdaq 100)",
            "🏢 S&P 500 行業板塊",
            "🔥 熱門主題概念股",
            "📊 11大板塊 ETF (看資金流向)",
            "✍️ 自訂輸入代號"
        ]
    )
    
    # --- 動態次級選單邏輯 ---
    selected_sector_en = None
    theme_choice = None
    custom_input = ""

    if pool_choice == "🏢 S&P 500 行業板塊":
        sp500_df = get_sp500_components()
        sectors = sp500_df['GICS Sector'].unique().tolist()
        sector_dict = {
            "Information Technology": "💻 資訊科技", "Health Care": "🏥 醫療保健",
            "Financials": "🏦 金融", "Consumer Discretionary": "🛍️ 非必需消費",
            "Communication Services": "📱 通訊服務", "Industrials": "🏭 工業",
            "Consumer Staples": "🛒 必需消費", "Energy": "🛢️ 能源",
            "Utilities": "⚡ 公用事業", "Real Estate": "🏢 房地產", "Materials": "🧱 原物料"
        }
        display_options = [sector_dict.get(s, s) for s in sectors]
        selected_sector_display = st.selectbox("選擇特定行業", options=display_options)
        selected_sector_en = {v: k for k, v in sector_dict.items()}.get(selected_sector_display, selected_sector_display)

    elif pool_choice == "🔥 熱門主題概念股":
        # 🐛 Bug 修正：將原本的「加密貨戶」修正為「加密貨幣」，與下文掃描邏輯字串完全對齊
        theme_choice = st.selectbox("選擇市場資金熱點", [
            "🤖 AI 與先進半導體", "🪙 加密貨幣與區塊鏈", "🔋 電動車與綠能", "💉 現代生技與減肥藥"
        ])

    elif pool_choice == "✍️ 自訂輸入代號":
        default_tickers = st.query_params.get("tickers", "PLTR, SOFI, COIN, ARM, PLUG, SMCI")
        custom_input = st.text_area("請輸入股票代號 (用半形逗號分隔)", value=default_tickers)
        st.query_params["tickers"] = custom_input
    # ------------------------
    
    min_market_cap = st.selectbox("最低市值門檻", [0, 2000000000, 10000000000, 100000000000], format_func=lambda x: "不限" if x == 0 else f"{int(x/1000000000)}0 億美元" if x < 100000000000 else "1000 億美元以上")
    
    st.divider()
    st.subheader("3. 專業機構濾網")
    use_trend = st.toggle("📈 啟用大趨勢濾網", value=False)
    use_volume = st.toggle("🔥 啟用爆量確認", value=False)
    
    st.caption("GEM AI System v7.1 (Bug Fixed)")

# ==========================================
# 4. 主畫面 UI: 大盤晴雨表
# ==========================================
st.title("🖥️ GEM AI 專業量化交易終端")

market_data = get_market_overview()

if market_data:
    st.subheader("🌐 全球大盤晴雨表 (近3個月走勢)")
    cols = st.columns(3)
    for i, data in enumerate(market_data):
        with cols[i]:
            with st.container(border=True):
                st.metric(label=data["name"], value=f"{data['price']:,.2f}", delta=f"{data['change_abs']:+.2f} ({data['change_pct']:+.2f}%)")
                st.plotly_chart(create_mini_candle_chart(data["history_df"]), use_container_width=True, config={'displayModeBar': False})
                if data["alert_sell"]: st.error("⚠️ 大盤觸發向上 9 轉 (回調風險)")
                elif data["alert_buy"]: st.success("🟢 大盤觸發向下 9 轉 (潛在反彈)")
                else: st.info("指標中性：目前無極端訊號")

st.divider()

# ==========================================
# 5. 主程式掃描邏輯 (運算與儲存)
# ==========================================
if st.button("🚀 啟動引擎開始掃描", type="primary", use_container_width=True):
    
    if pool_choice == "快速測試 (40檔權值股)":
        stock_pool = ["AAPL", "MSFT", "NVDA", "GOOGL", "AMZN", "META", "TSLA", "BRK-B", "LLY", "V", "JPM", "UNH", "AVGO", "PG", "MA", "JNJ", "HD", "MRK", "COST", "ABBV", "CRM", "BAC", "KO", "WMT", "NFLX", "TMO", "MCD", "ADBE", "PEP", "LIN", "DIS", "CSCO", "ACN", "INTC", "QCOM", "TXN", "AMAT", "BA", "IBM", "ORCL"]
    elif pool_choice == "全面掃描 (S&P 500)":
        stock_pool = get_sp500_components()['Symbol'].tolist()
    elif pool_choice == "科技巨頭 (Nasdaq 100)":
        stock_pool = get_nasdaq100_tickers()
    elif pool_choice == "🏢 S&P 500 行業板塊":
        sp500_df = get_sp500_components()
        stock_pool = sp500_df[sp500_df['GICS Sector'] == selected_sector_en]['Symbol'].tolist()
    elif pool_choice == "🔥 熱門主題概念股":
        if theme_choice == "🤖 AI 與先進半導體": stock_pool = ["NVDA", "AMD", "TSM", "ASML", "AVGO", "MU", "SMCI", "ARM", "PLTR", "MRVL"]
        elif theme_choice == "🪙 加密貨幣與區塊鏈": stock_pool = ["COIN", "MSTR", "MARA", "RIOT", "CLSK", "HOOD"]
        elif theme_choice == "🔋 電動車與綠能": stock_pool = ["TSLA", "RIVN", "LCID", "ENPH", "FSLR", "PLUG", "SEDG"]
        elif theme_choice == "💉 現代生技與減肥藥": stock_pool = ["LLY", "NVO", "VKTX", "AMGN", "REGN", "VRTX"]
    elif pool_choice == "📊 11大板塊 ETF (看資金流向)":
        stock_pool = ["XLK", "XLF", "XLV", "XLY", "XLC", "XLI", "XLP", "XLE", "XLU", "XLRE", "XLB"]
    elif pool_choice == "✍️ 自訂輸入代號":
        stock_pool = [x.strip().upper() for x in custom_input.split(",") if x.strip()]

    if len(stock_pool) == 0:
        st.warning("⚠️ 股票池目前為空。")
        st.stop()

    results = []
    
    with st.status(f"系統正對 {len(stock_pool)} 檔標的執行演算法...", expanded=True) as status:
        my_bar = st.progress(0)
        status_text = st.empty()
        
        for i, ticker in enumerate(stock_pool):
            percent_complete = int((i + 1) / len(stock_pool) * 100)
            my_bar.progress(percent_complete)
            status_text.text(f"正在分析標的: {ticker} ({i+1}/{len(stock_pool)})")
            
            try:
                stock = yf.Ticker(ticker)
                info = stock.info
                
                sector = info.get('sector', '未知板塊')
                market_cap = info.get('marketCap', 0)
                trailing_pe = info.get('trailingPE', None)
                forward_pe = info.get('forwardPE', None)
                
                if market_cap is None or market_cap < min_market_cap: continue 
                    
                df = stock.history(period="1y")
                if df.empty or len(df) < 200: continue
                df.index = df.index.tz_localize(None)
                
                df['MA50'] = df['Close'].rolling(window=50).mean()
                df['MA200'] = df['Close'].rolling(window=200).mean()
                df['Vol_MA20'] = df['Volume'].rolling(window=20).mean()
                
                df['BoxTop'] = df['High'].rolling(window=20).max()
                df['BoxBot'] = df['Low'].rolling(window=20).min()
                is_breakout = df['Close'].iloc[-1] > df['BoxTop'].iloc[-2]
                
                if use_trend and (df['Close'].iloc[-1] < df['MA200'].iloc[-1]): is_breakout = False 
                if use_volume and (df['Volume'].iloc[-1] < df['Vol_MA20'].iloc[-1] * 1.5): is_breakout = False 
                
                df['B1'] = df['Close'] < df['Close'].shift(4)
                df['NT_Buy'] = df['B1'].groupby((~df['B1']).cumsum()).cumcount() + 1
                df.loc[~df['B1'], 'NT_Buy'] = 0
                
                df['S1'] = df['Close'] > df['Close'].shift(4)
                df['NT_Sell'] = df['S1'].groupby((~df['S1']).cumsum()).cumcount() + 1
                df.loc[~df['S1'], 'NT_Sell'] = 0

                is_9_buy = (df['NT_Buy'].iloc[-1] == 9) if "標準" in nine_turn_mode else (df['NT_Buy'].iloc[-3:].max() == 9)
                is_9_sell = (df['NT_Sell'].iloc[-1] == 9) if "標準" in nine_turn_mode else (df['NT_Sell'].iloc[-3:].max() == 9)

                is_9 = False
                nine_signal_name = ""
                stop_loss_price = ""

                if direction == "找買點 (向下9轉)":
                    is_9 = is_9_buy
                    nine_signal_name = "🟣 向下九轉(買入)" if "標準" in nine_turn_mode else "🟣 向下九轉(醞釀)"
                    if use_trend and (df['Close'].iloc[-1] < df['MA50'].iloc[-1]): is_9 = False 
                elif direction == "找賣點 (向上9轉)":
                    is_9 = is_9_sell
                    nine_signal_name = "🔴 向上九轉(賣出)" if "標準" in nine_turn_mode else "🔴 向上九轉(過熱)"
                else: 
                    if is_9_buy:
                        is_9 = True
                        nine_signal_name = "🟣 向下九轉(買入)"
                        if use_trend and (df['Close'].iloc[-1] < df['MA50'].iloc[-1]): is_9 = False 
                    elif is_9_sell:
                        is_9 = True
                        nine_signal_name = "🔴 向上九轉(賣出)"

                is_match = False
                if strategy_choice == "同時符合兩者": is_match = is_breakout and is_9
                elif strategy_choice == "只找箱體突破": is_match = is_breakout
                elif strategy_choice == "只找神奇九轉": is_match = is_9
                else: is_match = is_breakout or is_9
                
                if is_match:
                    signal_type = []
                    if is_breakout: 
                        signal_type.append("📈 突破")
                        stop_loss_price = f"${df['BoxBot'].iloc[-1]:.2f}"
                    if is_9: 
                        signal_type.append(nine_signal_name)
                        if "向上九轉" in nine_signal_name:
                            stop_loss_price = f"${df['High'].iloc[-3:].max():.2f}"
                        else:
                            stop_loss_price = f"${df['Low'].iloc[-3:].min():.2f}"
                    
                    if is_breakout and is_9 and "向下九轉" in nine_signal_name:
                        stop_loss_price = f"${min(df['BoxBot'].iloc[-1], df['Low'].iloc[-3:].min()):.2f}"

                    summary_en = info.get('longBusinessSummary', '')
                    if summary_en:
                        try:
                            summary_zh = GoogleTranslator(source='auto', target='zh-TW').translate(summary_en)
                        except Exception:
                            summary_zh = summary_en 
                    else:
                        summary_zh = "暫無介紹資料"

                    results.append({
                        "板塊 (Sector)": sector,
                        "股票代號": ticker,
                        "最新收盤價": f"${df['Close'].iloc[-1]:.2f}",
                        "觸發訊號": " + ".join(signal_type),
                        "建議停損價": stop_loss_price,  
                        "靜態 P/E": f"{trailing_pe:.1f}" if trailing_pe else "-",
                        "動態 P/E": f"{forward_pe:.1f}" if forward_pe else "-",
                        "市值 (十億)": f"${market_cap / 1000000000:.1f}B" if market_cap > 0 else "N/A",
                        "公司簡介": summary_zh 
                    })
                    
                time.sleep(0.05) 
                
            except Exception: pass 
                
        status.update(label="✅ 掃描完成！數據已呈現於下方。", state="complete", expanded=False)
        
        # 數據鎖定入長期記憶庫
        st.session_state["scan_results"] = results
        st.session_state["total_scanned"] = len(stock_pool)
        st.session_state["current_pool"] = pool_choice

# ==========================================
# 6. 結果呈現區 (記憶體讀取 + st_keyup 毫秒級濾網)
# ==========================================
if "scan_results" in st.session_state:
    results = st.session_state["scan_results"]
    total_scanned = st.session_state["total_scanned"]
    current_pool = st.session_state["current_pool"]

    st.markdown("### 📊 量化掃描數據總表")
    
    col1, col2, col3 = st.columns(3)
    col1.metric("總掃描標的", f"{total_scanned} 檔")
    col2.metric("符合條件數量", f"{len(results)} 檔")
    
    if results:
        results_df = pd.DataFrame(results).sort_values(by=["板塊 (Sector)", "股票代號"]).reset_index(drop=True)
        top_sector = results_df["板塊 (Sector)"].mode()[0]
        col3.metric("🔥 系統熱點板塊", top_sector)
        
        st.markdown("<br>", unsafe_allow_html=True) 
        
        # 顯示乾淨的數據總表
        display_df = results_df.drop(columns=["公司簡介"])
        st.dataframe(
            display_df, 
            use_container_width=True, 
            height=300,
            hide_index=True
        )
        
        st.divider()
        
        # ==========================================
        # 🚀 毫秒級即時過濾工具列
        # ==========================================
        st.markdown("### 📖 個股業務簡介與操作細節")
        
        c_search, c_filter = st.columns(2)
        with c_search:
            # 優化點：明確加上專屬 key 鎖定元件狀態，防止多端連動時的組件識別衝突
            search_query = st_keyup("🔍 即時搜尋代號或關鍵字", placeholder="打字即刻過濾卡片 (免按 Enter)...", debounce=250, key="live_search_box")
        with c_filter:
            unique_sectors = results_df["板塊 (Sector)"].unique().tolist()
            selected_filter = st.selectbox("📂 按板塊快速過濾", ["顯示全部"] + unique_sectors, key="sector_filter_select")
            
        # 動態過濾過濾邏輯
        filtered_df = results_df.copy()
        
        if search_query:
            filtered_df = filtered_df[
                filtered_df["股票代號"].str.contains(search_query.upper(), na=False) |
                filtered_df["公司簡介"].str.contains(search_query, na=False)
            ]
            
        if selected_filter != "顯示全部":
            filtered_df = filtered_df[filtered_df["板塊 (Sector)"] == selected_filter]
            
        st.caption(f"為您顯示 {len(filtered_df)} 筆符合條件的卡片：")
        
        if filtered_df.empty:
            st.info("👀 找不到符合條件的標的，請嘗試更換關鍵字或取消板塊過濾。")
        else:
            for _, row in filtered_df.iterrows():
                with st.expander(f"📌 {row['股票代號']} ({row['板塊 (Sector)']}) - 訊號: {row['觸發訊號']}"):
                    st.markdown(f"**🏢 公司業務簡介：**")
                    st.info(row['公司簡介'])
                    
                    c1, c2, c3 = st.columns(3)
                    c1.metric("最新收盤價", row['最新收盤價'])
                    c2.metric("建議防守價", row['建議停損價'])
                    c3.metric("動態 P/E", row['動態 P/E'])
            
    else:
        col3.metric("🔥 系統熱點板塊", "無")
        st.warning(f"📉 目前在【{current_pool}】中沒有標的符合您的嚴格濾網設定。")