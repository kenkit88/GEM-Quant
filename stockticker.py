import streamlit as st
import yfinance as yf
import pandas as pd
import time
import plotly.graph_objects as go
from deep_translator import GoogleTranslator # [新增] 載入翻譯套件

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
def get_sp500_tickers():
    url = 'https://en.wikipedia.org/wiki/List_of_S%26P_500_companies'
    headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'}
    table = pd.read_html(url, storage_options=headers)[0]
    return [ticker.replace('.', '-') for ticker in table['Symbol'].tolist()]

@st.cache_data 
def get_nasdaq100_tickers():
    url = 'https://en.wikipedia.org/wiki/Nasdaq-100'
    headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'}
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
        x=max_high_date,
        y=max_high,
        text=f"▲ Max: {max_high:,.0f}",
        showarrow=True,
        arrowhead=1,
        ax=0,
        ay=-22,  
        font=dict(color="#FFD700", size=11, family="Arial"), 
        arrowcolor="#FFD700"
    )
    
    fig.update_xaxes(
        type='category', 
        visible=False, 
        rangeslider=dict(visible=False)
    )
    
    fig.update_layout(
        margin=dict(l=5, r=5, t=15, b=0), 
        height=130, 
        yaxis=dict(visible=False),
        paper_bgcolor='rgba(0,0,0,0)',
        plot_bgcolor='rgba(0,0,0,0)'
    )
    return fig

@st.cache_data(ttl=300)
def get_market_overview():
    indices = {
        "^DJI": "道瓊工業指數 (Dow)",
        "^GSPC": "標普 500 (S&P 500)",
        "^IXIC": "納斯達克 (Nasdaq)"
    }
    
    overview_data = []
    
    for ticker, name in indices.items():
        try:
            stock = yf.Ticker(ticker)
            df = stock.history(period="3mo")
            if df.empty or len(df) < 15:
                continue
                
            current_price = df['Close'].iloc[-1]
            prev_price = df['Close'].iloc[-2]
            abs_change = current_price - prev_price
            pct_change = (abs_change / prev_price) * 100
            
            df['B1'] = df['Close'] < df['Close'].shift(4)
            df['NT_Buy'] = df['B1'].groupby((~df['B1']).cumsum()).cumcount() + 1
            df.loc[~df['B1'], 'NT_Buy'] = 0
            recent_9_buy = df['NT_Buy'].iloc[-3:].max() == 9 
            
            df['S1'] = df['Close'] > df['Close'].shift(4)
            df['NT_Sell'] = df['S1'].groupby((~df['S1']).cumsum()).cumcount() + 1
            df.loc[~df['S1'], 'NT_Sell'] = 0
            recent_9_sell = df['NT_Sell'].iloc[-3:].max() == 9 
            
            overview_data.append({
                "name": name,
                "price": current_price,
                "change_abs": abs_change,
                "change_pct": pct_change,
                "alert_buy": recent_9_buy,
                "alert_sell": recent_9_sell,
                "history_df": df
            })
        except Exception:
            pass
            
    return overview_data

# ==========================================
# 3. 側邊欄 UI 設計
# ==========================================
with st.sidebar:
    st.title("⚙️ 終端機控制台")
    st.divider()
    
    st.subheader("1. 策略引擎")
    strategy_choice = st.radio(
        "選擇主策略",
        options=["符合任一策略", "只找箱體突破", "只找神奇九轉", "同時符合兩者"],
        label_visibility="collapsed"
    )
    
    nine_turn_mode = st.radio(
        "神奇九轉模式",
        options=["標準版 (當日必須是9)", "放寬版 (近3日內有9)"]
    )
    
    st.divider()
    
    st.subheader("2. 目標市場與濾網")
    pool_choice = st.selectbox(
        "掃描範圍",
        options=[
            "快速測試 (40檔權值股)", 
            "全面掃描 (S&P 500)", 
            "科技巨頭 (Nasdaq 100)", 
            "✍️ 自訂輸入代號"
        ]
    )
    
    # --- [核心修改區]：利用 URL 參數實現永久記憶 ---
    if pool_choice == "✍️ 自訂輸入代號":
        # 嘗試從網址讀取 'tickers' 參數，若無則給予預設值
        default_tickers = st.query_params.get("tickers", "PLTR, SOFI, COIN, ARM, PLUG, SMCI")
        
        custom_input = st.text_area("請輸入股票代號 (用半形逗號分隔)", value=default_tickers)
        
        # 即時將使用者輸入的值更新到網址列中
        st.query_params["tickers"] = custom_input
    # ------------------------------------------------
    
    min_market_cap = st.selectbox(
        "最低市值門檻",
        options=[0, 2000000000, 10000000000, 100000000000],
        format_func=lambda x: "不限" if x == 0 else f"{int(x/1000000000)}0 億美元" if x < 100000000000 else "1000 億美元以上"
    )
    
    st.divider()
    
    st.subheader("3. 專業機構濾網")
    use_trend = st.toggle("📈 啟用大趨勢濾網", value=False)
    use_volume = st.toggle("🔥 啟用爆量確認", value=False)
    
    st.caption("GEM AI System v3.0 (URL Persistent)")

# ==========================================
# 4. 主畫面 UI: 大盤晴雨表
# ==========================================
st.title("🖥️ GEM AI 專業量化交易終端")

market_data = get_market_overview()

if market_data:
    st.subheader("🌐 全球大盤晴雨表 (近3個月季度走勢)")
    cols = st.columns(3)
    
    for i, data in enumerate(market_data):
        with cols[i]:
            with st.container(border=True):
                st.metric(
                    label=data["name"], 
                    value=f"{data['price']:,.2f}", 
                    delta=f"{data['change_abs']:+.2f} ({data['change_pct']:+.2f}%)"
                )
                
                mini_chart = create_mini_candle_chart(data["history_df"])
                st.plotly_chart(mini_chart, use_container_width=True, config={'displayModeBar': False})
                
                if data["alert_sell"]:
                    st.error("⚠️ 大盤觸發向上 9 轉 (回調風險)")
                elif data["alert_buy"]:
                    st.success("🟢 大盤觸發向下 9 轉 (潛在反彈)")
                else:
                    st.info("指標中性：目前無極端訊號")

st.divider()

# ==========================================
# 5. 主畫面 UI: 掃描引擎邏輯
# ==========================================
if pool_choice == "快速測試 (40檔權值股)":
    stock_pool = ["AAPL", "MSFT", "NVDA", "GOOGL", "AMZN", "META", "TSLA", "BRK-B", "LLY", "V", "JPM", "UNH", "AVGO", "PG", "MA", "JNJ", "HD", "MRK", "COST", "ABBV", "CRM", "BAC", "KO", "WMT", "NFLX", "TMO", "MCD", "ADBE", "PEP", "LIN", "DIS", "CSCO", "ACN", "INTC", "QCOM", "TXN", "AMAT", "BA", "IBM", "ORCL"]
elif pool_choice == "全面掃描 (S&P 500)":
    stock_pool = get_sp500_tickers()
elif pool_choice == "科技巨頭 (Nasdaq 100)":
    stock_pool = get_nasdaq100_tickers()
elif pool_choice == "✍️ 自訂輸入代號":
    stock_pool = [x.strip().upper() for x in custom_input.split(",") if x.strip()]

if len(stock_pool) == 0:
    st.warning("⚠️ 股票池目前為空，請輸入有效的股票代號。")
    st.stop()

if st.button("🚀 啟動引擎開始掃描個股", type="primary", use_container_width=True):
    
    results = []
    
    with st.status("系統正在與市場數據庫連線並執行演算法...", expanded=True) as status:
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
                
                if market_cap is None or market_cap < min_market_cap:
                    continue 
                    
                df = stock.history(period="1y")
                if df.empty or len(df) < 200: 
                    continue
                df.index = df.index.tz_localize(None)
                
                df['MA50'] = df['Close'].rolling(window=50).mean()
                df['MA200'] = df['Close'].rolling(window=200).mean()
                df['Vol_MA20'] = df['Volume'].rolling(window=20).mean()
                
                # --- 策略 A: 箱體突破 ---
                df['BoxTop'] = df['High'].rolling(window=20).max()
                df['BoxBot'] = df['Low'].rolling(window=20).min()
                is_breakout = df['Close'].iloc[-1] > df['BoxTop'].iloc[-2]
                
                if use_trend and (df['Close'].iloc[-1] < df['MA200'].iloc[-1]): is_breakout = False 
                if use_volume and (df['Volume'].iloc[-1] < df['Vol_MA20'].iloc[-1] * 1.5): is_breakout = False 
                
                # --- 策略 B: 神奇九轉 ---
                df['B1'] = df['Close'] < df['Close'].shift(4)
                df['NT0'] = df['B1'].groupby((~df['B1']).cumsum()).cumcount() + 1
                df.loc[~df['B1'], 'NT0'] = 0
                
                if nine_turn_mode == "標準版 (當日必須是9)":
                    is_9_buy = (df['NT0'].iloc[-1] == 9)
                    nine_signal_name = "🟣 九轉(標準版)"
                else:
                    is_9_buy = (df['NT0'].iloc[-1] == 9) or (df['NT0'].iloc[-2] == 9) or (df['NT0'].iloc[-3] == 9)
                    nine_signal_name = "🟣 九轉(近期醞釀)"
                
                if use_trend and (df['Close'].iloc[-1] < df['MA50'].iloc[-1]): is_9_buy = False 
                
                # --- 綜合判斷 ---
                is_match = False
                if strategy_choice == "同時符合兩者": is_match = is_breakout and is_9_buy
                elif strategy_choice == "只找箱體突破": is_match = is_breakout
                elif strategy_choice == "只找神奇九轉": is_match = is_9_buy
                else: is_match = is_breakout or is_9_buy
                
                # [核心優化]：只有當確定這檔股票「符合條件」要被印出時，才執行翻譯！
                if is_match:
                    signal_type = []
                    stop_loss_price = ""
                    if is_breakout: 
                        signal_type.append("📈 爆量突破")
                        stop_loss_price = f"${df['BoxBot'].iloc[-1]:.2f}"
                    if is_9_buy: 
                        signal_type.append(nine_signal_name)
                        stop_loss_price = f"${df['Low'].iloc[-3:].min():.2f}"
                    if is_breakout and is_9_buy:
                        stop_loss_price = f"${min(df['BoxBot'].iloc[-1], df['Low'].iloc[-3:].min()):.2f}"
                    
                    # 抓取英文簡介並執行翻譯
                    summary_en = info.get('longBusinessSummary', '')
                    if summary_en:
                        try:
                            # 即時呼叫 Google 翻譯轉為繁體中文
                            summary_zh = GoogleTranslator(source='auto', target='zh-TW').translate(summary_en)
                        except Exception:
                            summary_zh = summary_en # 萬一網路連線失敗，退回顯示英文
                    else:
                        summary_zh = "暫無該公司介紹資料。"

                    results.append({
                        "板塊 (Sector)": sector,
                        "股票代號": ticker,
                        "最新收盤價": f"${df['Close'].iloc[-1]:.2f}",
                        "靜態 P/E": f"{trailing_pe:.1f}" if trailing_pe else "N/A",
                        "動態 P/E": f"{forward_pe:.1f}" if forward_pe else "N/A",
                        "建議停損價": stop_loss_price,  
                        "市值 (十億)": f"${market_cap / 1000000000:.1f}B" if market_cap > 0 else "N/A",
                        "觸發訊號": " + ".join(signal_type),
                        "公司簡介": summary_zh # 儲存中文翻譯結果
                    })
                    
                time.sleep(0.1)
                
            except Exception as e:
                pass 
                
        status.update(label="✅ 掃描完成！數據已更新。", state="complete", expanded=False)

    # ==========================================
    # 6. 結果呈現區
    # ==========================================
    st.markdown("### 📊 個股掃描報告")
    
    col1, col2, col3 = st.columns(3)
    col1.metric("總掃描標的", f"{len(stock_pool)} 檔")
    col2.metric("符合條件數量", f"{len(results)} 檔", f"策略: {strategy_choice}")
    
    if results:
        results_df = pd.DataFrame(results)
        results_df = results_df.sort_values(by=["板塊 (Sector)", "股票代號"]).reset_index(drop=True)
        
        top_sector = results_df["板塊 (Sector)"].mode()[0]
        col3.metric("🔥 今日資金熱點板塊", top_sector)
        
        st.markdown("<br>", unsafe_allow_html=True) 
        
        # UI 更新：將標題改回中文
        st.dataframe(
            results_df, 
            use_container_width=True, 
            height=400,
            hide_index=True,
            column_config={
                "公司簡介": st.column_config.TextColumn("📝 公司簡介 (點擊展開)", width="medium"),
                "靜態 P/E": st.column_config.TextColumn("靜態 P/E"),
                "動態 P/E": st.column_config.TextColumn("動態 P/E")
            }
        )
    else:
        col3.metric("🔥 今日資金熱點板塊", "無明顯熱點")
        st.warning("📉 沒有股票通過篩選。請參考上方大盤晴雨表確認當前市場位階！")