import streamlit as st
import requests
import pandas as pd
import numpy as np
import plotly.graph_objects as go
from datetime import datetime
import time
import os
import re
from concurrent.futures import ThreadPoolExecutor, as_completed

st.set_page_config(page_title="💎 Gem Hunter", page_icon="💎", layout="wide", initial_sidebar_state="collapsed")

COINGECKO_BASE = "https://api.coingecko.com/api/v3"
CG_KEY = os.environ.get("COINGECKO_API_KEY", "")
CG_HEADERS = {"x-cg-demo-api-key": CG_KEY} if CG_KEY else {}
CMC_KEY = os.environ.get("CMC_API_KEY", "")
CMC_HEADERS = {"X-CMC_PRO_API_KEY": CMC_KEY, "Accept": "application/json"}
CMC_BASE = "https://pro-api.coinmarketcap.com/v1"

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap');
html,body,[class*="css"]{font-family:'Inter',sans-serif;}
.stApp{background:#0d1117;color:#e6edf3;}
#MainMenu,footer,header{visibility:hidden;}
.main-header{background:linear-gradient(135deg,#1a1f2e,#0d1117);border:1px solid #21262d;border-radius:16px;padding:28px;margin-bottom:20px;text-align:center;}
.main-title{font-size:2.2rem;font-weight:700;background:linear-gradient(135deg,#58a6ff,#a371f7,#f78166);-webkit-background-clip:text;-webkit-text-fill-color:transparent;margin:0;}
.card{background:#161b22;border:1px solid #21262d;border-radius:12px;padding:18px;text-align:center;}
.flag-green{background:#0d2818;border-left:3px solid #3fb950;color:#7ee787;padding:10px 14px;border-radius:8px;margin-bottom:8px;font-size:0.88rem;}
.flag-red{background:#2d1212;border-left:3px solid #f85149;color:#ff7b72;padding:10px 14px;border-radius:8px;margin-bottom:8px;font-size:0.88rem;}
.flag-yellow{background:#2d2208;border-left:3px solid #d29922;color:#e3b341;padding:10px 14px;border-radius:8px;margin-bottom:8px;font-size:0.88rem;}
.sec{font-size:0.85rem;font-weight:600;color:#8b949e;text-transform:uppercase;letter-spacing:0.08em;margin-bottom:12px;padding-bottom:6px;border-bottom:1px solid #21262d;}
.token-hdr{background:#161b22;border:1px solid #21262d;border-radius:12px;padding:20px;margin-bottom:16px;}
.badge{display:inline-block;padding:2px 8px;border-radius:4px;font-size:0.72rem;font-weight:600;}
.badge-blue{background:#0d2137;color:#58a6ff;}
.badge-purple{background:#1e1037;color:#a371f7;}
.badge-green{background:#0d2818;color:#3fb950;}
.badge-red{background:#2d1212;color:#f85149;}
.badge-yellow{background:#2d2208;color:#e3b341;}
.badge-mexc{background:#1a2433;color:#58a6ff;}
.badge-gate{background:#0d2b2b;color:#2dd4bf;}
.badge-binance{background:#2b2212;color:#f0b90b;}
.gem-row{background:#161b22;border:1px solid #21262d;border-radius:8px;padding:12px 16px;margin-bottom:6px;}
.gem-row:hover{border-color:#58a6ff;}
.warning{background:#2d1a00;border:1px solid #d29922;border-radius:10px;padding:12px 16px;font-size:0.82rem;color:#e3b341;margin-top:12px;}
.stTextInput input{background:#161b22!important;border:1px solid #30363d!important;border-radius:10px!important;color:#e6edf3!important;font-size:1rem!important;padding:12px 16px!important;}
.stTextInput input:focus{border-color:#58a6ff!important;}
.stButton button{background:linear-gradient(135deg,#1f6feb,#388bfd)!important;color:white!important;border:none!important;border-radius:10px!important;font-weight:600!important;width:100%;}
</style>
""", unsafe_allow_html=True)

# ─── HELPERS ──────────────────────────────────────────────────────────────────
def fmt_usd(v):
    if not v: return "N/A"
    if v>=1e9: return f"${v/1e9:.2f}B"
    if v>=1e6: return f"${v/1e6:.2f}M"
    if v>=1e3: return f"${v/1e3:.1f}K"
    return f"${v:.4f}"

def fmt_price(v):
    if not v: return "N/A"
    if v>=1: return f"${v:,.4f}"
    if v>=0.001: return f"${v:.6f}"
    return f"${v:.8f}"

def pct_color(v): return "#3fb950" if (v or 0)>=0 else "#f85149"
def pct_str(v): return "N/A" if v is None else f"{'+'if v>=0 else''}{v:.2f}%"

# ─── CG API ───────────────────────────────────────────────────────────────────
@st.cache_data(ttl=60)
def search_token(q):
    try:
        r = requests.get(f"{COINGECKO_BASE}/search", params={"query":q}, headers=CG_HEADERS, timeout=10)
        if r.status_code==200: return r.json().get("coins",[])
    except: pass
    return []

@st.cache_data(ttl=60)
def get_token_data(cid):
    try:
        r = requests.get(f"{COINGECKO_BASE}/coins/{cid}",
            params={"localization":"false","tickers":"true","market_data":"true","community_data":"true","developer_data":"false"},
            headers=CG_HEADERS, timeout=15)
        if r.status_code==200: return r.json()
        if r.status_code==429: return {"error":"rate_limit"}
    except Exception as e: return {"error":str(e)}
    return None

@st.cache_data(ttl=300)
def get_trending():
    try:
        r = requests.get(f"{COINGECKO_BASE}/search/trending", headers=CG_HEADERS, timeout=10)
        if r.status_code==200: return r.json().get("coins",[])
    except: pass
    return []

@st.cache_data(ttl=120)
def get_microcap():
    try:
        r = requests.get(f"{COINGECKO_BASE}/coins/markets",
            params={"vs_currency":"usd","order":"volume_desc","per_page":250,"page":1,"sparkline":"false","price_change_percentage":"24h"},
            headers=CG_HEADERS, timeout=15)
        if r.status_code==200:
            return [c for c in r.json() if c.get("market_cap") and 100_000<c["market_cap"]<5_000_000 and c.get("total_volume",0)>10_000][:20]
    except: pass
    return []

# ─── CMC API ──────────────────────────────────────────────────────────────────
@st.cache_data(ttl=1800)
def get_top_gainers_cmc():
    if not CMC_KEY: return None, "no_key"
    try:
        r = requests.get(f"{CMC_BASE}/cryptocurrency/listings/latest",
            headers=CMC_HEADERS,
            params={"limit":200,"sort":"percent_change_7d","sort_dir":"desc","market_cap_max":10_000_000,"convert":"USD"},
            timeout=15)
        if r.status_code==200:
            gainers=[]
            for c in r.json().get("data",[]):
                q=c.get("quote",{}).get("USD",{})
                change=q.get("percent_change_7d",0) or 0
                mcap=q.get("market_cap",0) or 0
                vol=q.get("volume_24h",0) or 0
                if change>=30 and 100_000<mcap<5_000_000 and vol>10_000:
                    gainers.append({
                        "name":c.get("name"),"symbol":c.get("symbol"),
                        "tags":c.get("tags",[]),
                        "price":q.get("price",0),"change_24h":q.get("percent_change_24h",0),
                        "change_7d":change,"market_cap":mcap,"volume":vol,
                    })
            return sorted(gainers,key=lambda x:x["change_7d"],reverse=True)[:30], None
        return None, f"API error {r.status_code}"
    except Exception as e: return None, str(e)

@st.cache_data(ttl=1800)
def get_gems_by_tags(search_tags):
    if not CMC_KEY: return []
    try:
        r = requests.get(f"{CMC_BASE}/cryptocurrency/listings/latest",
            headers=CMC_HEADERS,
            params={"limit":500,"sort":"volume_24h","sort_dir":"desc","market_cap_max":1_000_000,"convert":"USD"},
            timeout=15)
        if r.status_code==200:
            gems=[]
            for c in r.json().get("data",[]):
                q=c.get("quote",{}).get("USD",{})
                change_7d=q.get("percent_change_7d",0) or 0
                change_24h=q.get("percent_change_24h",0) or 0
                mcap=q.get("market_cap",0) or 0
                vol=q.get("volume_24h",0) or 0
                if change_7d>80 or change_24h>50: continue
                if mcap<50_000 or vol<5_000: continue
                tags=[t.lower() for t in c.get("tags",[])]
                if any(st_ in " ".join(tags) for st_ in search_tags):
                    gems.append({
                        "name":c.get("name"),"symbol":c.get("symbol"),
                        "tags":c.get("tags",[])[:3],
                        "price":q.get("price",0),"change_24h":change_24h,
                        "change_7d":change_7d,"market_cap":mcap,"volume":vol,
                        "vol_mcap":vol/mcap if mcap>0 else 0,
                    })
            return sorted(gems,key=lambda x:x["vol_mcap"],reverse=True)[:20]
    except: pass
    return []

# ═══════════════════════════════════════════════════════════════════════════════
# BINANCE — nguồn thứ ba (13/12). api.binance.com bị chặn theo khu vực ở một số
# server (Streamlit Cloud chạy ở US) → thử data-api.binance.vision (mirror công
# khai của Binance, cùng schema) trước, api.binance.com sau; giữ base ping được.
BINANCE_BASES = ["https://data-api.binance.vision", "https://api.binance.com"]
_BINANCE_BASE_OK = None

def _binance_base():
    global _BINANCE_BASE_OK
    if _BINANCE_BASE_OK:
        return _BINANCE_BASE_OK
    for b in BINANCE_BASES:
        try:
            if requests.get(f"{b}/api/v3/ping", timeout=6).status_code == 200:
                _BINANCE_BASE_OK = b
                return b
        except Exception:
            pass
    return BINANCE_BASES[0]

# ═══════════════════════════════════════════════════════════════════════════════
# RANGE BOT SCANNER — DATA SOURCE: MEXC + GATE.IO
# ═══════════════════════════════════════════════════════════════════════════════
MEXC_BASE  = "https://api.mexc.com/api/v3"
GATE_BASE  = "https://api.gateio.ws/api/v4"

SKIP_COINS = {"USDC","BUSD","USDD","TUSD","FDUSD","DAI","WBTC","WETH","STETH",
              "USDP","AEUR","USD1","XUSD","USDS","EURT","PAXG","XAUT"}

# Phí round-trip (mua + bán) theo sàn, % — dùng taker chuẩn (an toàn)
# MEXC: taker 0.05% × 2 = 0.1%. Gate spot: taker 0.2% × 2 = 0.4% (theo field "fee":"0.2" trong currency_pairs).
# ⚠️ Đây là số THAM KHẢO — Kevin cần tự verify lại theo tier phí thật (GT/VIP có discount) trước khi tin cột Net%.
FEE_ROUNDTRIP = {"MEXC": 0.1, "Gate": 0.4}

# Số luồng song song mỗi sàn. MEXC 300 weight/10s → 6 ok.
# Gate public market data rate limit ~200 req/10s → 5 an toàn.
# ⚠️ Nếu thấy lỗi 429 / rate limit khi scan thật, hạ số này xuống và báo lại.
WORKERS_MEXC    = 6
WORKERS_GATE    = 5
WORKERS_BINANCE = 6   # Binance weight 1200/phút — klines weight 2 → 6 luồng an toàn

def _base_asset(symbol):
    """'BTCUSDT'->'BTC' (MEXC dạng liền). 'BTC_USDT'->'BTC' (Gate dạng gạch dưới)."""
    if "_" in symbol: return symbol.split("_")[0]
    if symbol.endswith("USDT"): return symbol[:-4]
    return symbol

def _is_leveraged(symbol):
    """True nếu là leveraged ETF token (…3L/3S/4L/5L…) → range giả, cần loại."""
    return bool(re.search(r"\d+[LS]$", _base_asset(symbol)))

def _wl_hit(symbol, wl):
    """Match watchlist bỏ qua gạch dưới: 'KOMA_USDT' (Gate) hay 'KOMAUSDT' (MEXC) đều khớp 'KOMAUSDT'."""
    return symbol.replace("_", "").upper() in wl

# ─── MEXC ─────────────────────────────────────────────────────────────────────
@st.cache_data(ttl=300)
def get_mexc_usdt_pairs():
    """Spot pairs USDT trên MEXC. Symbol dạng 'BTCUSDT'."""
    try:
        r = requests.get(f"{MEXC_BASE}/exchangeInfo", timeout=15)
        if r.status_code == 200:
            symbols = r.json().get("symbols", [])
            return [s["symbol"] for s in symbols
                    if s.get("quoteAsset") == "USDT"
                    and s.get("status") == "1"
                    and s.get("isSpotTradingAllowed", True)]
    except:
        pass
    return []

@st.cache_data(ttl=300)
def get_mexc_volumes():
    """1 call → dict {symbol: quoteVolume 24h} để xếp hạng pair theo thanh khoản."""
    try:
        r = requests.get(f"{MEXC_BASE}/ticker/24hr", timeout=20)
        if r.status_code == 200:
            out = {}
            for t in r.json():
                s = t.get("symbol", "")
                if s.endswith("USDT"):
                    try:
                        out[s] = float(t.get("quoteVolume", 0) or 0)
                    except (TypeError, ValueError):
                        out[s] = 0.0
            return out
    except:
        pass
    return {}

def get_mexc_klines(symbol, interval="60m", limit=72):
    """
    Nến MEXC. interval dạng '60m' (H1), '15m' (M15). Data: cũ→mới.
    PLAIN function (không cache) để gọi an toàn từ nhiều thread.
    """
    try:
        r = requests.get(f"{MEXC_BASE}/klines",
            params={"symbol": symbol, "interval": interval, "limit": limit},
            timeout=8)
        if r.status_code == 200:
            data = r.json()
            if not data or len(data) < 20:
                return None
            highs   = [float(c[2]) for c in data]
            lows    = [float(c[3]) for c in data]
            closes  = [float(c[4]) for c in data]
            volumes = [float(c[5]) for c in data]
            return {"highs": highs, "lows": lows, "closes": closes, "volumes": volumes}
    except:
        pass
    return None

# ─── GATE.IO ──────────────────────────────────────────────────────────────────
@st.cache_data(ttl=300)
def get_gate_usdt_pairs():
    """Spot pairs USDT trên Gate.io. Symbol dạng 'BTC_USDT' (CÓ gạch dưới). ~2000+ pair."""
    try:
        r = requests.get(f"{GATE_BASE}/spot/currency_pairs", timeout=20)
        if r.status_code == 200:
            return [s["id"] for s in r.json()
                    if s.get("quote") == "USDT"
                    and s.get("trade_status") == "tradable"]
    except:
        pass
    return []

@st.cache_data(ttl=300)
def get_gate_volumes():
    """1 call → dict {symbol: quote_volume 24h} để xếp hạng pair theo thanh khoản."""
    try:
        r = requests.get(f"{GATE_BASE}/spot/tickers", timeout=20)
        if r.status_code == 200:
            out = {}
            for t in r.json():
                s = t.get("currency_pair", "")
                if s.endswith("_USDT"):
                    try:
                        out[s] = float(t.get("quote_volume", 0) or 0)
                    except (TypeError, ValueError):
                        out[s] = 0.0
            return out
    except:
        pass
    return {}

def get_gate_klines(symbol, interval="15m", limit=72):
    """
    Nến Gate.io v4 spot. interval dạng '5m','15m','1h' (H1 = '1h', KHÔNG phải '60m' như MEXC).
    ⚠️ Cột Gate KHÁC MEXC/Bybit: [ts, quote_vol, CLOSE, HIGH, LOW, OPEN, base_vol, closed]. Data cũ→mới.
    PLAIN function (không cache) để gọi an toàn từ nhiều thread.
    """
    try:
        r = requests.get(f"{GATE_BASE}/spot/candlesticks",
            params={"currency_pair": symbol, "interval": interval, "limit": limit},
            timeout=8)
        if r.status_code == 200:
            data = r.json()
            if not data or len(data) < 20:
                return None
            data = sorted(data, key=lambda c: int(c[0]))  # cũ → mới
            highs   = [float(c[3]) for c in data]   # HIGH  = cột 3
            lows    = [float(c[4]) for c in data]   # LOW   = cột 4
            closes  = [float(c[2]) for c in data]   # CLOSE = cột 2
            volumes = [float(c[1]) for c in data]   # quote volume = cột 1 (luôn có)
            return {"highs": highs, "lows": lows, "closes": closes, "volumes": volumes}
    except:
        pass
    return None

# ─── BINANCE ──────────────────────────────────────────────────────────────────
@st.cache_data(ttl=300)
def get_binance_usdt_pairs():
    """Spot pairs USDT trên Binance. Symbol dạng 'BTCUSDT' (dạng liền, như MEXC)."""
    try:
        r = requests.get(f"{_binance_base()}/api/v3/exchangeInfo", timeout=20)
        if r.status_code == 200:
            return [s["symbol"] for s in r.json().get("symbols", [])
                    if s.get("quoteAsset") == "USDT" and s.get("status") == "TRADING"]
    except Exception:
        pass
    return []

@st.cache_data(ttl=300)
def get_binance_volumes():
    """1 call → dict {symbol: quoteVolume 24h} để xếp hạng thanh khoản."""
    try:
        r = requests.get(f"{_binance_base()}/api/v3/ticker/24hr", timeout=25)
        if r.status_code == 200:
            out = {}
            for t in r.json():
                s = t.get("symbol", "")
                if s.endswith("USDT"):
                    try:
                        out[s] = float(t.get("quoteVolume", 0) or 0)
                    except (TypeError, ValueError):
                        out[s] = 0.0
            return out
    except Exception:
        pass
    return {}

def get_binance_klines(symbol, interval="1h", limit=300):
    """Nến Binance spot: [[ts, o, h, l, c, v], …] cũ→mới. interval '1h','4h','1d' chuẩn Binance.
    PLAIN function (không cache) để gọi an toàn từ nhiều thread."""
    try:
        r = requests.get(f"{_binance_base()}/api/v3/klines",
            params={"symbol": symbol, "interval": interval, "limit": limit}, timeout=10)
        if r.status_code == 200:
            d = r.json()
            return [[int(c[0]), float(c[1]), float(c[2]), float(c[3]), float(c[4]), float(c[5])] for c in d]
    except Exception:
        pass
    return None

# ─── ANALYZE RANGE BOT v2 (siết logic, loại false positive) ─────────────────────
def analyze_range_bot(kdata, min_osc=4, min_range_pct=0.5, force=False):
    # force=True (watchlist): không loại, chỉ ghi warnings filter nào fail
    highs   = kdata["highs"]
    lows    = kdata["lows"]
    closes  = kdata["closes"]
    volumes = kdata["volumes"]
    n = len(closes)
    if n < 20:
        return None

    h_max = max(highs)
    l_min = min(lows)
    if l_min <= 0:
        return None
    span = h_max - l_min
    if span <= 0:
        return None

    warnings = []

    # 1. Range trong khoảng [min_range_pct, 40%]
    range_pct = span / l_min * 100
    if range_pct > 40:
        if not force: return None
        warnings.append("range >40%")
    if range_pct < min_range_pct:
        if not force: return None
        warnings.append(f"range <{min_range_pct}%")

    # 2. TREND FILTER — loại token đang trend (range bot phải đi ngang)
    xs = list(range(n))
    mean_x = sum(xs) / n
    mean_y = sum(closes) / n
    cov   = sum((xs[i] - mean_x) * (closes[i] - mean_y) for i in range(n))
    var_x = sum((xs[i] - mean_x) ** 2 for i in range(n))
    slope = cov / var_x if var_x > 0 else 0
    trend_move  = abs(slope) * (n - 1)
    trend_ratio = trend_move / span
    if trend_ratio > 0.4:
        if not force: return None
        warnings.append("đang trend")

    # 3. OSCILLATION đúng nghĩa — chạm xen kẽ 2 biên
    upper_zone = l_min + span * 0.75
    lower_zone = l_min + span * 0.25
    touches = []
    for i in range(n):
        if highs[i] >= upper_zone:
            if not touches or touches[-1] != 1:
                touches.append(1)
        elif lows[i] <= lower_zone:
            if not touches or touches[-1] != -1:
                touches.append(-1)
    real_osc = len(touches) - 1 if len(touches) > 1 else 0
    if real_osc < min_osc:
        if not force: return None
        warnings.append(f"osc {real_osc}<{min_osc}")

    # 4. VOLUME đều (CV ≤ 0.85)
    vol_mean = sum(volumes) / n if volumes else 0
    if vol_mean == 0:
        return None
    vol_std = (sum((v - vol_mean) ** 2 for v in volumes) / n) ** 0.5
    vol_cv  = vol_std / vol_mean
    if vol_cv > 0.85:
        if not force: return None
        warnings.append("volume loạn")

    # 5. NẾN đều (candle CV < 0.9)
    candle_ranges = [(highs[i] - lows[i]) / lows[i] * 100 for i in range(n) if lows[i] > 0]
    avg_candle = sum(candle_ranges) / len(candle_ranges) if candle_ranges else 0
    candle_std = (sum((c - avg_candle) ** 2 for c in candle_ranges) / len(candle_ranges)) ** 0.5 if candle_ranges else 999
    candle_cv  = candle_std / avg_candle if avg_candle > 0 else 999
    if candle_cv > 0.9:
        if not force: return None
        warnings.append("nến loạn")

    # SCORE
    score = 0
    score += max(0, 30 - range_pct * 1.2)
    score += min(20, real_osc * 2)
    score += max(0, 20 - vol_cv * 25)
    score += max(0, 15 - candle_cv * 12)
    score += max(0, 15 - trend_ratio * 30)

    current_price = closes[-1]
    pos_in_range  = (current_price - l_min) / span * 100

    if pos_in_range <= 30:
        signal, signal_color = "🟢 BUY ZONE", "#3fb950"
    elif pos_in_range >= 70:
        signal, signal_color = "🔴 SELL ZONE", "#f85149"
    else:
        signal, signal_color = "⚪ MID RANGE", "#8b949e"

    return {
        "range_pct": range_pct,
        "range_high": h_max,
        "range_low": l_min,
        "midpoint": (h_max + l_min) / 2,
        "current_price": current_price,
        "pos_in_range": pos_in_range,
        "oscillations": real_osc,
        "vol_cv": vol_cv,
        "candle_cv": candle_cv,
        "trend_ratio": trend_ratio,
        "score": round(score, 1),
        "signal": signal,
        "signal_color": signal_color,
        "warnings": warnings,
        "is_clean": len(warnings) == 0,
    }

# ─── SCAN 1 SÀN (song song) ─────────────────────────────────────────────────────
def _scan_exchange(pairs, fetch_fn, exchange_name, fee, wl, workers, min_range_pct):
    """Quét 1 list pairs song song bằng ThreadPool. fetch_fn(symbol)->kdata|None."""
    out = []
    if not pairs:
        return out
    with ThreadPoolExecutor(max_workers=workers) as ex:
        fut_map = {ex.submit(fetch_fn, sym): sym for sym in pairs}
        for fut in as_completed(fut_map):
            sym = fut_map[fut]
            try:
                kdata = fut.result()
            except Exception:
                continue
            if not kdata:
                continue
            res = analyze_range_bot(kdata, min_range_pct=min_range_pct, force=_wl_hit(sym, wl))
            if res:
                res["symbol"]   = sym
                res["exchange"] = exchange_name
                res["net_edge"] = round(res["range_pct"] - fee, 2)
                res["watched"]  = _wl_hit(sym, wl)
                out.append(res)
    return out

# ─── SCAN MULTI-SÀN (MEXC + GATE.IO) ────────────────────────────────────────────
@st.cache_data(ttl=300)
def scan_range_bots(rank_start=100, rank_end=600, tf_minutes=60, scan_mexc=True, scan_gate=True, min_range_pct=0.5, watchlist=()):
    """
    Quét range bot MEXC + Gate.io (song song).
    Chọn pair theo DẢI HẠNG volume [rank_start:rank_end] — né top (coin lớn không có range bot),
    nhắm vùng lowcap để tìm mô hình sideway. watchlist luôn scan đầu tiên, không bị cắt.
    """
    results = []
    any_pairs = False
    wl = set(s.strip().upper().replace("_", "") for s in watchlist if s.strip())

    # MEXC interval string theo phút ('60m' cho H1)
    mexc_interval = f"{tf_minutes}m" if tf_minutes < 60 else "60m" if tf_minutes == 60 else "4h"
    # Gate interval string: '5m'/'15m'/'1h' (H1 = '1h', KHÁC MEXC dùng '60m')
    gate_interval = f"{tf_minutes}m" if tf_minutes < 60 else "1h" if tf_minutes == 60 else "4h"

    # ---- MEXC ----
    if scan_mexc:
        pairs = get_mexc_usdt_pairs()
        if pairs:
            any_pairs = True
            pairs = [p for p in pairs if not any(s in p for s in SKIP_COINS) and not _is_leveraged(p)]
            # Xếp hạng theo volume 24h: watchlist lên đầu (không cắt), phần còn lại lấy DẢI HẠNG lowcap
            vols  = get_mexc_volumes()
            wl_p  = [p for p in pairs if _wl_hit(p, wl)]
            rest  = [p for p in pairs if not _wl_hit(p, wl)]
            if vols:
                rest.sort(key=lambda s: vols.get(s, 0.0), reverse=True)
            rest  = rest[rank_start:rank_end]
            pairs = wl_p + rest
            fetch = lambda s: get_mexc_klines(s, interval=mexc_interval)
            results += _scan_exchange(pairs, fetch, "MEXC", FEE_ROUNDTRIP["MEXC"], wl, WORKERS_MEXC, min_range_pct)

    # ---- GATE.IO ----
    if scan_gate:
        pairs = get_gate_usdt_pairs()
        if pairs:
            any_pairs = True
            pairs = [p for p in pairs if not any(s in p for s in SKIP_COINS) and not _is_leveraged(p)]
            vols  = get_gate_volumes()
            wl_p  = [p for p in pairs if _wl_hit(p, wl)]
            rest  = [p for p in pairs if not _wl_hit(p, wl)]
            if vols:
                rest.sort(key=lambda s: vols.get(s, 0.0), reverse=True)
            rest  = rest[rank_start:rank_end]
            pairs = wl_p + rest
            fetch = lambda s: get_gate_klines(s, interval=gate_interval)
            results += _scan_exchange(pairs, fetch, "Gate", FEE_ROUNDTRIP["Gate"], wl, WORKERS_GATE, min_range_pct)

    if not any_pairs:
        return [], "Không lấy được danh sách pairs từ sàn nào (kiểm tra mạng/API)."

    # watchlist lên đầu, còn lại sort theo score
    results.sort(key=lambda x: (not x.get("watched", False), -x["score"]))
    return results[:80], None

# ═══════════════════════════════════════════════════════════════════════════════
# 🎣 CÂU RÂU (WICK HUNTER) — coin đi ngang hay bị RÂU DÀI quét xuống rồi RÚT lên
# ═══════════════════════════════════════════════════════════════════════════════
def analyze_wick_hunter(kdata, min_wick_pct=3.0, min_wick_count=4, force=False):
    """Tìm coin ĐI NGANG hay bị RÂU quét HAI CHIỀU rồi giá RÚT lại (mẫu ARC Kevin 13/12).
       râu DƯỚI: low quét sâu ≥ min_wick_pct dưới close nến trước → close rút lại ≥ -1.5%.
       râu TRÊN: high bắn ≥ min_wick_pct trên close nến trước → close rơi lại ≤ +1.5%.
       Loại coin đang DUMP thật (trend xuống mạnh — râu ở đó không rút). LIỆT KÊ, không dự báo."""
    highs = kdata["highs"]; lows = kdata["lows"]; closes = kdata["closes"]; vols = kdata["volumes"]
    n = len(closes)
    if n < 30:
        return None
    warnings = []

    # Trend filter — né coin đang dump thật (râu = dao rơi, không rút)
    xs = list(range(n)); mx = sum(xs) / n; my = sum(closes) / n
    cov = sum((xs[i] - mx) * (closes[i] - my) for i in range(n))
    varx = sum((xs[i] - mx) ** 2 for i in range(n))
    slope = cov / varx if varx > 0 else 0
    span = max(highs) - min(lows)
    trend_ratio = abs(slope) * (n - 1) / span if span > 0 else 0
    if slope < 0 and trend_ratio > 0.4:
        if not force:
            return None
        warnings.append("đang dump (trend xuống)")

    # Đếm event câu râu HAI CHIỀU (mẫu ARC 13/12: râu XUỐNG quét lặp rồi rút · râu TRÊN bắn rồi dập)
    events, events_du = [], []
    du = tren = 0
    for i in range(1, n):
        ref = closes[i - 1]
        if ref <= 0:
            continue
        wick_du = (ref - lows[i]) / ref * 100        # low quét bao nhiêu % dưới close trước
        wick_tren = (highs[i] - ref) / ref * 100     # high bắn bao nhiêu % trên close trước
        if wick_du >= min_wick_pct and closes[i] >= ref * 0.985:      # rút lại ≥ -1.5%
            events.append(wick_du); events_du.append(wick_du); du += 1
        if wick_tren >= min_wick_pct and closes[i] <= ref * 1.015:    # dập lại ≤ +1.5%
            events.append(wick_tren); tren += 1
    count = len(events)
    if count < min_wick_count:
        if not force:
            return None
        warnings.append(f"chỉ {count} râu")

    avg_wick = sum(events) / count if count else 0
    max_wick = max(events) if events else 0
    cur = closes[-1]
    avg_du = sum(events_du) / len(events_du) if events_du else 0
    max_du = max(events_du) if events_du else 0
    limit_lo = cur * (1 - (avg_du or avg_wick) / 100)    # limit NÔNG (hay trúng) — đo từ râu DƯỚI
    limit_hi = cur * (1 - (max_du or max_wick) / 100)    # limit SÂU (trúng khi wick lớn)

    score = (min(35, count * 5)                      # tần suất râu
             + min(25, avg_wick * 2.5)               # độ sâu TB
             + min(15, (max_wick - avg_wick))        # có cú sâu bonus
             + max(0, 25 - trend_ratio * 40))        # càng đi ngang càng tốt

    return {"count": count, "du": du, "tren": tren, "avg_wick": round(avg_wick, 1),
            "max_wick": round(max_wick, 1),
            "current_price": cur, "limit_lo": limit_lo, "limit_hi": limit_hi,
            "trend_ratio": round(trend_ratio, 2), "warnings": warnings,
            "score": round(score, 1), "is_clean": len(warnings) == 0}


def _scan_exchange_wick(pairs, fetch_fn, exchange_name, wl, workers, min_wick_pct):
    out = []
    if not pairs:
        return out
    with ThreadPoolExecutor(max_workers=workers) as ex:
        fut_map = {ex.submit(fetch_fn, sym): sym for sym in pairs}
        for fut in as_completed(fut_map):
            sym = fut_map[fut]
            try:
                kdata = fut.result()
            except Exception:
                continue
            if not kdata:
                continue
            res = analyze_wick_hunter(kdata, min_wick_pct=min_wick_pct, force=_wl_hit(sym, wl))
            if res:
                res["symbol"] = sym
                res["exchange"] = exchange_name
                res["watched"] = _wl_hit(sym, wl)
                out.append(res)
    return out


@st.cache_data(ttl=300)
def scan_wick_hunter(rank_start=100, rank_end=600, tf_minutes=60, scan_mexc=True, scan_gate=True,
                     scan_binance=False, min_wick_pct=3.0, watchlist=()):
    """Quét câu-râu MEXC + Gate (song song). Dùng lại infra pairs/rank/volume của range bot."""
    results = []
    any_pairs = False
    wl = set(s.strip().upper().replace("_", "") for s in watchlist if s.strip())
    mexc_interval = f"{tf_minutes}m" if tf_minutes < 60 else "60m" if tf_minutes == 60 else "4h"
    gate_interval = f"{tf_minutes}m" if tf_minutes < 60 else "1h" if tf_minutes == 60 else "4h"
    binance_interval = f"{tf_minutes}m" if tf_minutes < 60 else "1h" if tf_minutes == 60 else "4h"

    def _binance_kdata(sym):
        """Nến Binance → dict kdata như MEXC/Gate (analyze_wick_hunter đọc highs/lows/closes/volumes)."""
        b = _bars_binance(sym, binance_interval, 400)
        return {"highs": [x[2] for x in b], "lows": [x[3] for x in b],
                "closes": [x[4] for x in b], "volumes": [x[5] for x in b]} if b else None

    if scan_mexc:
        pairs = get_mexc_usdt_pairs()
        if pairs:
            any_pairs = True
            pairs = [p for p in pairs if not any(s in p for s in SKIP_COINS) and not _is_leveraged(p)]
            vols = get_mexc_volumes()
            wl_p = [p for p in pairs if _wl_hit(p, wl)]
            rest = [p for p in pairs if not _wl_hit(p, wl)]
            if vols:
                rest.sort(key=lambda s: vols.get(s, 0.0), reverse=True)
            rest = rest[rank_start:rank_end]
            pairs = wl_p + rest
            fetch = lambda s: get_mexc_klines(s, interval=mexc_interval, limit=400)
            results += _scan_exchange_wick(pairs, fetch, "MEXC", wl, WORKERS_MEXC, min_wick_pct)

    if scan_gate:
        pairs = get_gate_usdt_pairs()
        if pairs:
            any_pairs = True
            pairs = [p for p in pairs if not any(s in p for s in SKIP_COINS) and not _is_leveraged(p)]
            vols = get_gate_volumes()
            wl_p = [p for p in pairs if _wl_hit(p, wl)]
            rest = [p for p in pairs if not _wl_hit(p, wl)]
            if vols:
                rest.sort(key=lambda s: vols.get(s, 0.0), reverse=True)
            rest = rest[rank_start:rank_end]
            pairs = wl_p + rest
            fetch = lambda s: get_gate_klines(s, interval=gate_interval, limit=400)
            results += _scan_exchange_wick(pairs, fetch, "Gate", wl, WORKERS_GATE, min_wick_pct)

    if scan_binance:
        pairs = get_binance_usdt_pairs()
        if pairs:
            any_pairs = True
            pairs = [p for p in pairs if not any(s in p for s in SKIP_COINS) and not _is_leveraged(p)]
            vols = get_binance_volumes()
            wl_p = [p for p in pairs if _wl_hit(p, wl)]
            rest = [p for p in pairs if not _wl_hit(p, wl)]
            if vols:
                rest.sort(key=lambda s: vols.get(s, 0.0), reverse=True)
            rest = rest[rank_start:rank_end]
            pairs = wl_p + rest
            results += _scan_exchange_wick(pairs, _binance_kdata, "Binance", wl, WORKERS_BINANCE, min_wick_pct)

    if not any_pairs:
        return [], "Không lấy được danh sách pairs từ sàn nào (kiểm tra mạng/API)."
    results.sort(key=lambda x: (not x.get("watched", False), -x["score"]))
    return results[:80], None

# ═══════════════════════════════════════════════════════════════════════════════
# 📐 MÔ HÌNH K23 — chạy ĐÚNG cổng `cong_vao()` của bot RSI (bản 21/11 ĐANG CHẠY bot Telegram)
# ═══════════════════════════════════════════════════════════════════════════════
# 4 file k23_v7 · k23_dakhung · k23_engine · tuong_quan là BẢN CHÉP NGUYÊN từ BOT RSI
# (bộ ⏪ 14/12 về 21/11: k23_v7 · k23_dakhung bản 24/11 · tuong_quan bản 08/09 · k23_engine 07/09 — còn cổng X ≥ 28 · Y ≥ 24).
# KHÔNG sửa ở đây — bot đổi luật thì chép lại cả 4 file.
# Thay tab "🚀 Trend Sắp Pump" (30/08): luật cũ "cung mở ngoài 40–60" đã bị bác 13/09 và
# Score theo độ mạnh/nở/xăng là thước sức mạnh — luật hiện tại chỉ LIỆT KÊ, không chấm điểm.
try:
    import k23_v7 as K23
    import k23_dakhung as K23D   # rsi · EMA9 · WMA45 · gộp nến · KC/HT — dùng cho 🌊 Sóng 2 (11/10)
    K23_LOI = None
except Exception as _e:          # thiếu file chép -> tab báo lỗi, các tab khác vẫn chạy
    K23, K23D, K23_LOI = None, None, str(_e)

K23_SO_NEN = 400   # số nến MỘT khung — trùng bot (400); đủ cho cổng X ≥ 28 · Y ≥ 24 (engine 21/11) + cú A trước cung

def _bars_mexc(symbol, interval, limit=K23_SO_NEN):
    """Nến MEXC spot dạng bot: [[ts, o, h, l, c, v], …] cũ→mới. Plain (gọi được từ thread)."""
    try:
        r = requests.get(f"{MEXC_BASE}/klines",
                         params={"symbol": symbol, "interval": interval, "limit": limit}, timeout=8)
        if r.status_code == 200:
            d = r.json()
            return [[int(c[0]), float(c[1]), float(c[2]), float(c[3]), float(c[4]), float(c[5])] for c in d]
    except Exception:
        pass
    return None

def _bars_gate(symbol, interval, limit=K23_SO_NEN):
    """Nến Gate spot dạng bot. ⚠️ Cột Gate: [ts, quote_vol, CLOSE, HIGH, LOW, OPEN, base_vol, closed]."""
    try:
        r = requests.get(f"{GATE_BASE}/spot/candlesticks",
                         params={"currency_pair": symbol, "interval": interval, "limit": limit}, timeout=8)
        if r.status_code == 200:
            d = sorted(r.json(), key=lambda c: int(c[0]))
            return [[int(c[0]) * 1000, float(c[5]), float(c[3]), float(c[4]), float(c[2]), float(c[1])] for c in d]
    except Exception:
        pass
    return None

def _bars_binance(symbol, interval, limit=K23_SO_NEN):
    """Nến Binance spot dạng bot: [[ts, o, h, l, c, v], …] cũ→mới. Plain (gọi được từ thread)."""
    return get_binance_klines(symbol, interval, limit)

def _bars_gop(fetch, symbol, interval, n, limit):
    """Nến khung lớn sàn spot không có sẵn (H8 · H12) = gộp n nến nguồn. Nến gộp CUỐI chứa nến nguồn
    đang chạy → để nguyên làm 'nến đang chạy' (bên gọi tự bỏ nến cuối như mọi khung khác)."""
    b = fetch(symbol, interval, limit)
    return K23D.gop_nen(b, n) if (b and n > 1) else b

# ─── LỌC TRADFI (11/10, Kevin CODE ĐI) ───────────────────────────────────────────
# Cổ phiếu · ETF · vàng · bạc token hoá (Ondo · xStock · PAX Gold…) KHÔNG phải crypto → lọc theo TÊN ĐẦY ĐỦ
# sàn tự ghi (MEXC `fullName` · Gate `base_name`), không dùng danh sách tay. Cố ý KHÔNG lọc chữ "Trust"
# (trúng Trust Wallet Token — crypto); quỹ iShares đã bắt bằng chữ "iShares". Cũng KHÔNG lọc chữ "Gold" trần —
# trúng token game crypto (Adventure Gold · RuneScape Gold · Alaska Gold Rush); vàng/bạc token hoá chỉ là
# PAX Gold · Tether Gold · KAG "SILVER" (quỹ vàng còn lại đã dính iShares · SPDR · xStock · ETF). Soát tên thật 11/10.
TRADFI_TEN = re.compile(r"\(Ondo\)|Ondo Tokenized|xStock|\bETF\b|\biShares\b|\bSPDR\b|\b(?:PAX|Tether)\s+Gold\b|^\s*SILVER\s*$"
                        r"|,\s*Inc\.?|\bSpaceX\b|\bOpenAI\b|\bAnthropic\b|\bDatabricks\b", re.I)   # + cổ phiếu chưa niêm yết của Gate
TRADFI_FIAT = {"BRL", "BRZ", "EUR", "EURC", "EURT", "EURI", "TRY", "GBP", "JPY", "AUD", "CAD", "CHF", "IDR", "NGN", "ARS", "MXN", "ZAR"}
TRADFI_DUOI = ("ON", "X", "G")   # hậu tố token cổ phiếu: Ondo · xStock · Gate

@st.cache_data(ttl=3600)
def get_tradfi_symbols():
    """Tập symbol TradFi của cả hai sàn: {'AAPLONUSDT', 'PAXG_USDT', …}.
    Lượt 1 theo tên. Lượt 2 theo MÃ GỐC: sàn có lúc ghi thiếu (METAON chỉ ghi "Meta Platforms") — mã gốc META đã có
    METAX là xStock thì mọi biến thể META+ON/X/G đều là TradFi. Mã gốc phải ≥ 3 ký tự để khỏi trúng coin ngắn."""
    ten, nhan = {}, set()
    try:
        r = requests.get(f"{MEXC_BASE}/exchangeInfo", timeout=15)
        if r.status_code == 200:
            for s in r.json().get("symbols", []):
                ten[s["symbol"]] = s.get("fullName") or ""
                if "Tokenized Stocks" in (s.get("conceptPlates") or []):   # nhãn MEXC tự gắn — nguồn chuẩn nhất
                    nhan.add(s["symbol"])                                   # (~60 mã Ondo tên không ghi "(Ondo)")
    except Exception:
        pass
    try:
        r = requests.get(f"{GATE_BASE}/spot/currency_pairs", timeout=20)
        if r.status_code == 200:
            ten.update({s["id"]: s.get("base_name") or "" for s in r.json()})
    except Exception:
        pass
    out = nhan | {s for s, t in ten.items() if TRADFI_TEN.search(t) or _base_asset(s).upper() in TRADFI_FIAT}
    goc = set()
    for s in out:
        b = _base_asset(s).upper()
        for d in TRADFI_DUOI:
            if b.endswith(d) and len(b) - len(d) >= 3:
                goc.add(b[:-len(d)])
    # chỉ sinh biến thể ON · G: xStock hai sàn luôn ghi chữ "xStock" (lượt 1 đã bắt), còn sinh "+X" thì
    # trúng crypto trùng mã cổ phiếu (WMTX World Mobile Token · NETX) — soát tên thật 11/10
    bien_the = {g + d for g in goc for d in ("ON", "G")}
    out |= {s for s in ten if _base_asset(s).upper() in bien_the}
    return out

def _gop_san(results):
    """Một coin có mô hình ở CẢ MEXC lẫn Gate → giữ MỘT dòng (dòng đến trước = MEXC), ghi thêm sàn kia."""
    giu, out = {}, []
    for r in results:
        k = (_base_asset(r["symbol"]).upper(), r.get("tf", ""))
        if k in giu:
            giu[k]["san_kia"] = r["exchange"]
            continue
        r["san_kia"] = None
        giu[k] = r
        out.append(r)
    return out

# trạng thái -> (thứ tự hiện, màu). Đọc từ ký hiệu đầu câu `ly_do` của cong_vao — không tự phán.
K23_NHOM = {"🟢": (0, "#3fb950"), "⏳": (1, "#d29922"), "🔵": (2, "#58a6ff"),
            "❌": (3, "#f85149"), "⛔": (3, "#f85149"), "⚪": (4, "#8b949e"), "⚠️": (4, "#8b949e")}

def k23_mot_coin(bars):
    """Gọi cong_vao trên nến ĐÃ ĐÓNG (bỏ nến đang chạy). Trả dict để bày, hoặc None nếu không có mô hình."""
    if not bars or len(bars) < 120:
        return None
    b = bars[:-1]
    cv = K23.cong_vao(b)
    if not cv.get("co"):
        return None
    cg = cv.get("cung") or {}
    ly = str(cv.get("ly_do") or "")
    ky = next((k for k in K23_NHOM if ly.startswith(k)), "⚪")
    f05, f618, f70 = (cv.get("fibo") or (None, None, None))[:3]
    return {"current_price": b[-1][4], "chieu": cg.get("chuan_bi"), "x": cg.get("dai"),
            "y": cg.get("bien_y"), "tuoi": len(b) - 1 - cg.get("i_cuoi", len(b) - 1),
            "ly_do": ly, "ky": ky, "thu_tu": K23_NHOM[ky][0], "mau": K23_NHOM[ky][1],
            "f05": f05, "f618": f618, "f70": f70, "vao": bool(cv.get("vao"))}

# ═══════════════════════════════════════════════════════════════════════════════
# ⚡ QUÁN TÍNH M5 (Kevin 30/12) — thay bảng 📐 Mô hình K23 cũ. Chỉ LIỆT KÊ, không chấm điểm.
# ═══════════════════════════════════════════════════════════════════════════════
# "quét token đang có quán tính trên m5 hoàn thành tạo thành quán tính mới… m15 mình tự soi bằng mắt"
#   quán tính = một CỤM nến RSI đóng ≥ 75 (có ≥ 2 nến ≥ 70). RSI rời vùng ≥ 2 nến rồi vào lại = cụm MỚI (Kevin khoanh MAGMA M5 27/12
#               10:00 và 11:00: hai đường chưa cắt nhau vẫn là hai lần) — "2 nến rời vùng" là số mình đặt
#   chuỗi     = cụm trước → nghỉ, RSI không thủng 40 (b42 0:06:28), giá hồi không quá 0.7 cú A → giá qua đỉnh cũ VÀ ra cụm mới (b4 0:42:56 → 0:44:44)
#   cú A      = đo trên THÂN NẾN (Kevin 30/12): từ đáy nhịp nghỉ tới đỉnh của cụm · hồi tới 0.5 còn mạnh, quá 0.7 thì không hiện (b10 2:40:36)
QT_KHUNG, QT_ROI, QT_THUNG, QT_LUI = "5m", 2, 40.0, 45     # QT_LUI: cụm đầu tìm chân cú A lùi tối đa một WMA45

def _qt_cum(r):
    """Các cụm quán tính trên dãy RSI: [(nến đầu, nến cuối ≥ 75)], cũ → mới."""
    ra = []
    for i, v in enumerate(r):
        if v is None or v < K23.QT_T:
            continue
        if ra and i - ra[-1][1] <= QT_ROI:
            ra[-1][1] = i
        else:
            ra.append([i, i])
    return [(a, z) for a, z in ra if sum(v is not None and v >= K23.CHAM_T for v in r[max(0, a - 1):z + 2]) >= 2]

def quan_tinh_mot_coin(bars):
    """Coin vừa ra quán tính MỚI sau khi hoàn thành quán tính cũ, sóng còn hiệu lực → dict để bày. Không thì None."""
    if not bars or len(bars) < 120:
        return None
    b = bars[:-1]                                      # chỉ nến ĐÓNG (b4 0:37:03)
    r = K23D.rsi([x[4] for x in b], 14)
    cum = _qt_cum(r)
    if len(cum) < 2:
        return None
    cao, thap = [max(x[1], x[4]) for x in b], [min(x[1], x[4]) for x in b]
    a = []                                             # mỗi cụm: chân cú A, đỉnh cú A
    for k, (i, z) in enumerate(cum):
        dinh = max(cao[i:z + 2])
        a.append((min(thap[max(cum[k - 1][1] if k else 0, i - QT_LUI):i + 1]), dinh))
    def hoi(k, den):                                   # sau cụm k tới nến `den`: giá hồi mấy phần cú A; None = lực đã hỏng
        i = cum[k][1]
        if min(r[i:den + 1]) < QT_THUNG or a[k][1] <= a[k][0]:
            return None
        h = (a[k][1] - min(thap[i + 1:den + 1], default=a[k][1])) / (a[k][1] - a[k][0])      # chưa có nến nghỉ = chưa hồi
        return h if h <= 0.7 else None
    noi = lambda k: a[k][1] > a[k - 1][1] and hoi(k - 1, cum[k][0]) is not None      # cụm k nối tiếp được cụm k − 1
    m = len(cum) - 1
    h = hoi(m, len(b) - 1)
    if h is None or not noi(m):
        return None
    lan = 2
    while m - lan + 1 > 0 and noi(m - lan + 1):
        lan += 1
    tuoi = len(b) - 1 - cum[m][1]
    b15 = K23D.gop_nen(bars, 3)[:-1]                   # M15 gộp từ M5, bỏ nến đang chạy
    tu = b[cum[m - lan + 1][0]][0]
    r15 = [v for v, x in zip(K23D.rsi([x[4] for x in b15], 14), b15) if v is not None and x[0] + 900000 > tu]
    return {"gia": b[-1][4], "gd": 2 if tuoi < QT_ROI else 3, "lan": lan, "hoi": round(h * 100), "tuoi": tuoi,
            "rsi_moi": round(max(r[cum[m][0]:cum[m][1] + 1])),
            "a_moi": (a[m][1] / a[m][0] - 1) * 100,
            "m15": bool(_qt_cum(r15)), "rsi15": round(r15[-1]) if r15 else None}

def _scan_exchange_qt(pairs, fetch_fn, exchange_name, wl, workers):
    out = []
    if not pairs:
        return out
    with ThreadPoolExecutor(max_workers=workers) as ex:
        fut_map = {ex.submit(fetch_fn, sym): sym for sym in pairs}
        for fut in as_completed(fut_map):
            sym = fut_map[fut]
            try:
                res = quan_tinh_mot_coin(fut.result())
            except Exception:
                continue
            if res:
                res["symbol"], res["exchange"], res["watched"] = sym, exchange_name, _wl_hit(sym, wl)
                out.append(res)
    return out

@st.cache_data(ttl=300)
def scan_quan_tinh(rank_start=0, rank_end=500, scan_mexc=True, scan_gate=True, scan_binance=False, watchlist=()):
    """LIỆT KÊ coin vừa ra quán tính mới trên M5. Xếp theo quán tính mới nhất, không chấm điểm."""
    if K23 is None:
        return [], f"Thiếu 4 file k23 trong repo: {K23_LOI}"
    results, any_pairs = [], False
    wl = set(s.strip().upper().replace("_", "") for s in watchlist if s.strip())
    tradfi = get_tradfi_symbols()
    for bat, lay_pairs, lay_vol, bars, ten, workers in (
            (scan_mexc, get_mexc_usdt_pairs, get_mexc_volumes, _bars_mexc, "MEXC", WORKERS_MEXC),
            (scan_gate, get_gate_usdt_pairs, get_gate_volumes, _bars_gate, "Gate", WORKERS_GATE),
            (scan_binance, get_binance_usdt_pairs, get_binance_volumes, _bars_binance, "Binance", WORKERS_BINANCE)):
        if not bat:
            continue
        pairs = lay_pairs()
        if not pairs:
            continue
        any_pairs = True
        pairs = [x for x in pairs if not any(s in x for s in SKIP_COINS) and not _is_leveraged(x) and x not in tradfi]
        vols = lay_vol()
        wl_p = [x for x in pairs if _wl_hit(x, wl)]
        rest = [x for x in pairs if not _wl_hit(x, wl)]
        if vols:
            rest.sort(key=lambda s: vols.get(s, 0.0), reverse=True)
        results += _scan_exchange_qt(wl_p + rest[rank_start:rank_end], lambda s: bars(s, QT_KHUNG), ten, wl, workers)
    if not any_pairs:
        return [], "Không lấy được danh sách pairs từ sàn nào (kiểm tra mạng/API)."
    results = _gop_san(results)   # MEXC quét trước nên dòng MEXC được giữ, Gate ghi vào "san_kia"
    results.sort(key=lambda x: (not x["watched"], x["tuoi"]))
    return results, None          # trả ĐỦ — đếm trạng thái trên toàn bộ, chỉ cắt lúc HIỆN

# ═══════════════════════════════════════════════════════════════════════════════
# 🌊 SÓNG 2 — LỰC MUA TẠM NGHỈ (Kevin chốt 11/10 · CODE ĐI · luật đủ ở vault note 52 mục "KEVIN CHỐT 11/10")
# ═══════════════════════════════════════════════════════════════════════════════
# Kevin: "nó đi sóng 1, chính là cú A, thì mình chờ B điều chỉnh để có C là entry ăn sóng 2" · kiểu 1–2 lệnh/tháng.
#   cú A = đoạn EMA9 TRÊN WMA45 của RSI: cắt lên → cắt xuống (b10 0:40:31) · đỉnh RSI ≥ 80 = quán tính,
#          lực mua áp đảo → "sóng B sẽ không điều chỉnh quá sâu" (b4 0:22:37 · b8 0:17:23)
#   B    = từ cắt xuống tới cắt lên kế tiếp · RSI KHÔNG thủng 50 — LUÔN, cả sau C (Kevin 11/10 · b43 0:58:50)
#          giá đi ngang = "sự tạm nghỉ của lực mua… không hề có sự tham gia của lực bán" (b2 2:32:34)
#          ⚠️ KHÔNG qua cong_vao: cổng Y ≥ 24 loại đúng B nông nhất (NEAR 1D chart ghi "✕ X39 Y19") — Kevin chốt đường riêng
#   giá B = fibo trên cú A: ≤ 0.5 bậc 1 "rất đẹp" (b8 0:18:12) · ≤ 0.618 bậc 2 · ≤ 0.7 bậc 3 "đã rất yếu" (b10 0:40:55) · thủng 0.7 loại
#   C    = EMA9 cắt lại lên WMA45 (b15 1:23:25) · giá vượt đỉnh A sau C = đã chạy, lỡ (D4, Kevin 03/10)
#   công tắc = các khung TRÊN khung cú A trong cụm 1D·2D·3D·1W (b7 0:44:44). KHÔNG dùng cụm 1H·4H·1D của bot:
#          B của cú A 1D làm 1D ▼ → bot ra KỲ VỌNG− oan. Đồng thuận ▼ thì bỏ (b36 0:02:28 chiều ngược)
#   TP1 = đỉnh A ("ít nhất về đỉnh cũ", b15) · đích = KC khung cú A phía trên đỉnh (b9 3:17) · R:R từ giữa vùng 0.5–0.618, SL 0.7
SONG2_SO_NEN = 1000   # trần một lần gọi của cả hai sàn: 4H → 333 nến 12H · ngày → 142 tuần cho cụm 2D·3D

def _song2_mot_khung(b, tf):
    """Một khung, nến ĐÃ ĐÓNG. Trả dict trạng thái của cú A gần nhất có quán tính, hoặc None."""
    c = [x[4] for x in b]
    r = K23D.rsi(c, 14); f = K23D._ema(r, 9); s = K23D._wma(r, 45)
    n = len(b); gia = b[-1][4]
    cat = [i for i in range(1, n) if None not in (f[i - 1], s[i - 1], f[i], s[i]) and (f[i - 1] - s[i - 1]) * (f[i] - s[i]) < 0]
    xuong = [i for i in cat if f[i] < s[i]]
    for idn in reversed(xuong[-3:]):                  # lần cắt xuống mở B, xét lùi tối đa 3 đoạn (số mình đặt)
        iu = max((i for i in cat if i < idn and f[i] > s[i]), default=None)
        if iu is None:
            continue
        if max(x for x in r[iu:idn + 1] if x is not None) < 80:
            continue                                   # cú A chưa có quán tính → xét đoạn trước
        ic = min((i for i in cat if i > idn and f[i] > s[i]), default=None)
        het_b = ic if ic is not None else n - 1
        if min(r[idn:]) < 50:
            return {"tf": tf, "loai": "RSI_THUNG_50"}
        a0 = min(x[3] for x in b[max(0, iu - 3):idn + 1])
        ih = max(range(iu, min(n, idn + 3)), key=lambda i: b[i][2]); a1 = b[ih][2]
        A = a1 - a0
        if A <= 0:
            return None
        day_b = min(x[3] for x in b[ih:het_b + 1])
        sau = (a1 - day_b) / A * 100
        f5, f618, f7 = a1 - .5 * A, a1 - .618 * A, a1 - .7 * A
        if min(x[3] for x in b[ih:]) <= f7:
            return {"tf": tf, "loai": "THUNG_07"}
        if ic is not None and max(x[2] for x in b[ic:]) > a1:
            return {"tf": tf, "loai": "D4_DA_CHAY"}
        mid = (f5 + f618) / 2
        kc = [m["muc"] for m in K23D.cac_muc(b, 1) if m["muc"] > a1 * 1.002][:1]   # 0.2% = dung sai mình đặt
        dich = kc[0] if kc else None
        return {"tf": tf, "loai": "C_ROI" if ic is not None else "B_CHAY",
                "ngay_c": (datetime.fromtimestamp(b[ic][0] / 1000).strftime("%d/%m") if ic is not None else None),
                "nen_b": het_b - idn, "rsi_dinh_a": round(max(x for x in r[iu:idn + 1] if x is not None), 1),
                "rsi_min_b": round(min(r[idn:]), 1), "a0": a0, "a1": a1, "a_pct": round(A / a0 * 100),
                "b_sau": round(sau), "bac": 1 if sau <= 50 else (2 if sau <= 61.8 else 3), "gia": gia,
                "f05": f5, "f618": f618, "f70": f7, "dich": dich, "rr1": round((a1 - mid) / (mid - f7), 1),
                "rr_dich": (round((dich - mid) / (mid - f7), 1) if dich else None)}
    return None

def _song2_doc(bb):
    d = K23D.doc_khung([x[4] for x in bb]) if bb and len(bb) >= 60 else None
    return d if (d and d.get("ema") is not None and d.get("wma") is not None) else None

def song2_mot_coin(fetch, sym, itv4, itvd, itvw):
    """Một coin: cú A ở 4H · 8H · 12H · 1D (8H/12H gộp từ 4H) → chỉ trả các khung còn sống (C rồi / B đang chạy)."""
    b4a = fetch(sym, itv4, SONG2_SO_NEN)
    bda = fetch(sym, itvd, SONG2_SO_NEN)
    if not b4a or not bda or len(b4a) < 200:
        return []
    khung = {"4h": b4a[:-1], "8h": K23D.gop_nen(b4a, 2)[:-1], "12h": K23D.gop_nen(b4a, 3)[:-1], "1d": bda[:-1]}
    kq = []
    for tf, b in khung.items():
        if len(b) < 120:
            continue
        x = _song2_mot_khung(b, tf)
        if x and x["loai"] in ("C_ROI", "B_CHAY"):
            kq.append(x)
    if not kq:
        return []
    bwa = fetch(sym, itvw, 200) or []                 # tuần lấy THẲNG nến tuần của sàn, không gộp từ ngày
    bang = {}
    for t, bb in (("1d", bda[:-1]), ("2d", K23D.gop_nen(bda, 2)[:-1]), ("3d", K23D.gop_nen(bda, 3)[:-1]), ("1w", bwa[:-1])):
        d = _song2_doc(bb)
        if d:
            bang[t] = d
    out = []
    for x in kq:
        ks = [k for k in ("1d", "2d", "3d", "1w") if k in bang and not (x["tf"] == "1d" and k == "1d")]
        h = ["▲" if bang[k]["ema"] > bang[k]["wma"] else "▼" for k in ks]
        x["ct"] = ("THIẾU" if not h else "KỲ VỌNG+" if all(v == "▲" for v in h)
                   else "KỲ VỌNG−" if all(v == "▼" for v in h) else "CẨN TRỌNG")
        x["ct_txt"] = " ".join(f"{k.upper()}{v}" for k, v in zip(ks, h))
        if x["ct"] != "KỲ VỌNG−":
            out.append(x)
    return out

@st.cache_data(ttl=300)
def scan_song2(rank_start=0, rank_end=500, scan_mexc=True, scan_gate=True, scan_binance=False, watchlist=()):
    """LIỆT KÊ coin đang ở sóng B sau cú A quán tính (luật Kevin 11/10). Không chấm điểm — xếp theo C rồi → R:R."""
    if K23D is None:
        return [], f"Thiếu file k23 trong repo: {K23_LOI}"
    results, any_pairs = [], False
    wl = set(s.strip().upper().replace("_", "") for s in watchlist if s.strip())
    tradfi = get_tradfi_symbols()
    for bat, lay_pairs, lay_vol, fetch, itvs, ten, workers in (
            (scan_mexc, get_mexc_usdt_pairs, get_mexc_volumes, _bars_mexc, ("4h", "1d", "1W"), "MEXC", WORKERS_MEXC),
            (scan_gate, get_gate_usdt_pairs, get_gate_volumes, _bars_gate, ("4h", "1d", "7d"), "Gate", WORKERS_GATE),
            (scan_binance, get_binance_usdt_pairs, get_binance_volumes, _bars_binance, ("4h", "1d", "1w"), "Binance", WORKERS_BINANCE)):
        if not bat:
            continue
        pairs = lay_pairs()
        if not pairs:
            continue
        any_pairs = True
        pairs = [x for x in pairs if not any(s in x for s in SKIP_COINS) and not _is_leveraged(x) and x not in tradfi]
        vols = lay_vol()
        wl_p = [x for x in pairs if _wl_hit(x, wl)]
        rest = [x for x in pairs if not _wl_hit(x, wl)]
        if vols:
            rest.sort(key=lambda s: vols.get(s, 0.0), reverse=True)
        with ThreadPoolExecutor(max_workers=workers) as ex:
            fut_map = {ex.submit(song2_mot_coin, fetch, sym, *itvs): sym for sym in wl_p + rest[rank_start:rank_end]}
            for fut in as_completed(fut_map):
                sym = fut_map[fut]
                try:
                    rows = fut.result()
                except Exception:
                    continue
                for x in rows:
                    x["symbol"], x["exchange"], x["watched"] = sym, ten, _wl_hit(sym, wl)
                    results.append(x)
    if not any_pairs:
        return [], "Không lấy được danh sách pairs từ sàn nào (kiểm tra mạng/API)."
    results = _gop_san(results)
    results.sort(key=lambda x: (not x["watched"], x["loai"] != "C_ROI", x["bac"],
                                -(x["rr_dich"] if x["rr_dich"] is not None else x["rr1"])))
    return results, None

# ═══════════════════════════════════════════════════════════════════════════════
# ⚠️ TÍN HIỆU SỚM Ở ĐỈNH — KC TEST FAIL (Kevin CODE ĐI 12/10 · memory tin-hieu-som-tai-dinh) · CHỈ BÀY, không cổng
# ═══════════════════════════════════════════════════════════════════════════════
# Kevin 12/10: "tín hiệu sớm khung h1 và h4 đã giảm… cứ chờ rsi rớt mới chịu thì giá đã nát bét".
#   mỗi lần test = ĐỈNH MỘT CON SÓNG TĂNG (đoạn EMA9 > WMA45) lấy từ day_dinh_song — râu không phải đỉnh (b26 0:10:52)
#   FAIL quán tính = lần đầu RSI ≥ 80, các lần test sau không lên lại 80, "RSI nó chớm vùng 70 thôi" (b4 0:44:30 · 0:46:04)
#        = chế độ ① của fail_quan_tinh · chưa có quán tính thì không có gì để fail (b23 0:23:33)
#        sóng test cuối còn chạy mà RSI chưa quay đầu ≥ 5 điểm → CHƯA kết luận (y điều kiện da_quay của fail_quan_tinh)
#   đỉnh thấp dần = mô hình suy yếu / cụm đỉnh / khu vực phân phối (b27 0:41:19 · b15 1:15:46 · 1:16:02)
#   khung nhỏ sóng giảm = EMA9 < WMA45 + cấu trúc giảm còn giữ (b20 1:11:13 · cau_truc_gia)
#   test nhiều lần không phá thì vùng đó có giá trị (b37) — đọc KÈM RSI từng lần: RSI yếu dần → giữ; RSI vẫn mạnh → mòn (note 54)
# SỐ MÌNH ĐẶT: sóng sau hồi ≥ 80% đoạn rơi từ đỉnh mới gọi là "test lại" · chỉ xét sóng trong 150 nến gần nhất.
DF_TEST_HOI = 0.80
DF_NHIN = 150
DF_KHUNG = {"H4": (("4h", "4h", "4h"), ("60m", "1h", "1h"), "H1"),
            "D": (("1d", "1d", "1d"), ("4h", "4h", "4h"), "H4")}

def _df_song_tang(b):
    """Các con sóng TĂNG trong b (nến đã đóng): [(i0, i1, i_dinh, gia_dinh, rsi_dinh)] + mảng RSI."""
    r = K23D.rsi([x[4] for x in b], 14); f = K23D._ema(r, 9); s = K23D._wma(r, 45)
    ra = []
    for i0, i1, _ in K23.day_dinh_song(b, -1):
        giua = (i0 + i1) // 2
        if f[giua] is None or s[giua] is None or f[giua] <= s[giua]:
            continue
        i_d = max(range(i0, i1 + 1), key=lambda j: b[j][2])
        rr = [x for x in r[i0:i1 + 1] if x is not None]
        ra.append((i0, i1, i_d, b[i_d][2], round(max(rr), 1) if rr else None))
    return ra, r

def dinh_fail_mot(b, b_nho):
    """b = khung đọc đỉnh, b_nho = khung nhỏ hơn (đều đã bỏ nến đang chạy). Trả dict hoặc None."""
    ups, r = _df_song_tang(b)
    n = len(b)
    ups = [u for u in ups if u[2] >= n - DF_NHIN]
    if len(ups) < 2:
        return None
    k0 = max(range(len(ups)), key=lambda k: ups[k][3])          # đỉnh cao nhất vùng xét = KC
    T0 = ups[k0]
    tests = [T0]
    for u in ups[k0 + 1:]:
        day_giua = min(x[3] for x in b[tests[-1][2]:u[2] + 1])
        roi = T0[3] - day_giua
        if roi > 0 and (u[3] - day_giua) / roi >= DF_TEST_HOI and u[3] <= T0[3]:
            tests.append(u)
    gia = b[-1][4]
    if len(tests) < 2 or gia > T0[3]:
        return None
    rsi_ds = [t[4] for t in tests]
    cuoi = tests[-1]
    dang_test = cuoi[1] >= n - 1 and r[-1] is not None and cuoi[4] is not None and r[-1] > cuoi[4] - 5
    co_qt = rsi_ds[0] is not None and rsi_ds[0] >= K23.QT_T
    fail = (not dang_test and co_qt and all(x is not None and x < K23.QT_T for x in rsi_ds[1:]))
    thap_dan = all(tests[k][3] <= tests[k - 1][3] for k in range(1, len(tests)))
    rn = K23D.rsi([x[4] for x in b_nho], 14); fn = K23D._ema(rn, 9); sn = K23D._wma(rn, 45)
    nho_giam = (fn[-1] is not None and sn[-1] is not None and fn[-1] < sn[-1]) and bool(K23.cau_truc_gia(b_nho, -1)[0])
    t_T0 = b[T0[2]][0]
    ups_n, _ = _df_song_tang(b_nho)
    day_tu = min((x[3] for x in b_nho if x[0] >= t_T0), default=None)
    test_nho = 0
    if day_tu is not None and T0[3] > day_tu and b_nho and b_nho[0][0] <= t_T0:
        test_nho = sum(1 for u in ups_n if b_nho[u[2]][0] >= t_T0
                       and (u[3] - day_tu) / (T0[3] - day_tu) >= DF_TEST_HOI and u[3] <= T0[3] * 1.003)
    return {"kc": T0[3], "so_test": len(tests), "test_nho": test_nho or None, "gia_test": [t[3] for t in tests],
            "rsi_test": rsi_ds, "co_qt": co_qt, "dang_test": dang_test, "fail": fail, "thap_dan": thap_dan,
            "nho_giam": nho_giam, "rsi_nho": (round(rn[-1], 1) if rn[-1] is not None else None),
            "gia": gia, "cach": round((gia / T0[3] - 1) * 100, 1), "nen_tu_test": n - 1 - cuoi[2]}

def _df_mot_coin(fetch, sym, itv, itv_nho):
    b = fetch(sym, itv, 400)
    bn = fetch(sym, itv_nho, 1000)                    # khung nhỏ phải phủ được tới lúc có đỉnh KC
    if not b or not bn or len(b) < 120 or len(bn) < 120:
        return None
    return dinh_fail_mot(b[:-1], bn[:-1])

@st.cache_data(ttl=300)
def scan_dinh_fail(rank_start=0, rank_end=500, khung="H4", scan_mexc=True, scan_gate=True, scan_binance=False, watchlist=()):
    """LIỆT KÊ coin có đỉnh bị test ≥ 2 lần mà chưa phá — kèm RSI từng lần, FAIL quán tính, khung nhỏ. Không chấm điểm."""
    if K23 is None or K23D is None:
        return [], f"Thiếu file k23 trong repo: {K23_LOI}"
    (itv_m, itv_g, itv_b), (itvn_m, itvn_g, itvn_b), _ = DF_KHUNG[khung]
    results, any_pairs = [], False
    wl = set(s.strip().upper().replace("_", "") for s in watchlist if s.strip())
    tradfi = get_tradfi_symbols()
    for bat, lay_pairs, lay_vol, fetch, iv, ivn, ten, workers in (
            (scan_mexc, get_mexc_usdt_pairs, get_mexc_volumes, _bars_mexc, itv_m, itvn_m, "MEXC", WORKERS_MEXC),
            (scan_gate, get_gate_usdt_pairs, get_gate_volumes, _bars_gate, itv_g, itvn_g, "Gate", WORKERS_GATE),
            (scan_binance, get_binance_usdt_pairs, get_binance_volumes, _bars_binance, itv_b, itvn_b, "Binance", WORKERS_BINANCE)):
        if not bat:
            continue
        pairs = lay_pairs()
        if not pairs:
            continue
        any_pairs = True
        pairs = [x for x in pairs if not any(s in x for s in SKIP_COINS) and not _is_leveraged(x) and x not in tradfi]
        vols = lay_vol()
        wl_p = [x for x in pairs if _wl_hit(x, wl)]
        rest = [x for x in pairs if not _wl_hit(x, wl)]
        if vols:
            rest.sort(key=lambda s: vols.get(s, 0.0), reverse=True)
        with ThreadPoolExecutor(max_workers=workers) as ex:
            fut_map = {ex.submit(_df_mot_coin, fetch, sym, iv, ivn): sym for sym in wl_p + rest[rank_start:rank_end]}
            for fut in as_completed(fut_map):
                sym = fut_map[fut]
                try:
                    x = fut.result()
                except Exception:
                    continue
                if x:
                    x["symbol"], x["exchange"], x["watched"] = sym, ten, _wl_hit(sym, wl)
                    results.append(x)
    if not any_pairs:
        return [], "Không lấy được danh sách pairs từ sàn nào (kiểm tra mạng/API)."
    results = _gop_san(results)
    # xếp theo TRẠNG THÁI: FAIL + khung nhỏ đã giảm → FAIL → đỉnh thấp dần → còn lại; trong nhóm: lần test gần nhất lên trước
    results.sort(key=lambda x: (not x["watched"], not (x["fail"] and x["nho_giam"]), not x["fail"], not x["thap_dan"], x["nen_tu_test"]))
    return results, None

# ═══════════════════════════════════════════════════════════════════════════════
# 🚀 TOP 100 BINANCE — máy BÀY trạng thái K23, KHÔNG dự báo (13/12)
# ═══════════════════════════════════════════════════════════════════════════════
# Kevin 13/12: "quét top 100 coin… cảnh báo những con sắp pump". Máy KHÔNG nói được
# "sắp pump" — không dự đoán, phản ứng với cái nhìn thấy — b7 0:01:45 · note 65:137); máy chỉ LIỆT KÊ sự
# kiện đo được, cấm chấm điểm (22/09). Việc máy làm: với 100 coin thanh khoản nhất
# Binance, liệt kê coin nào CÓ MÔ HÌNH K23 (cùng cổng cong_vao với bot) ở các khung
# mô hình M30·H1·H2·H4, kèm PHA khung trên H8·1D (b5.1 0:45:14: sóng khung nhỏ chạy
# được phải được khung lớn lân cận CHO PHÉP và khung nhỏ hơn ỦNG HỘ — chỉ bày).
TOP100_SO_COIN = 100
TOP100_KHUNG = {"M30": ("30m", 1), "H1": ("1h", 1), "H2": ("1h", 2), "H4": ("4h", 1)}   # (interval, gộp n)
TOP100_KHUNG_TREN = {"8h": ("4h", 2), "1d": ("1d", 1)}                                   # pha khung trên — bày

TOP100_STABLE = {"USDC", "FDUSD", "TUSD", "USDP", "USDD", "BUSD", "DAI", "AEUR", "EUR",
                 "EURI", "USD1", "XUSD", "USDS", "UST", "PAXG", "XAUT"}

def _binance_top100_symbols():
    """100 pair USDT thanh khoản nhất (bỏ stable · vàng token hoá · leveraged)."""
    vols = get_binance_volumes()
    if not vols:
        return []
    c = [(s, v) for s, v in vols.items() if s.endswith("USDT")
         and s[:-4].upper() not in TOP100_STABLE and not _is_leveraged(s)]
    c.sort(key=lambda x: -x[1])
    return [s for s, _ in c[:TOP100_SO_COIN]]

def _top100_mot_coin(sym):
    """Một coin Top 100: 4 khung mô hình (nến ĐÓNG) + pha khung trên. None nếu không có mô hình."""
    gia = None
    hang = []
    for ten, (itv, gop) in TOP100_KHUNG.items():
        b = _bars_gop(_bars_binance, sym, itv, gop, min(1000, K23_SO_NEN * gop + gop))
        if not b or len(b) < 121:
            continue
        b_dong = b[:-1]                                   # chỉ nến ĐÓNG (b4 0:37:03)
        r = K23D.rsi([x[4] for x in b_dong], 14)
        rsi = round(r[-1], 1) if r and r[-1] is not None else None
        d = K23D.doc_khung([x[4] for x in b_dong])
        pha = ("▲" if d["ema"] > d["wma"] else "▼" if d["ema"] < d["wma"] else "–") if d and d.get("ema") is not None else "–"
        m = k23_mot_coin(b)                               # hàm tự bỏ nến đang chạy
        if gia is None:
            gia = b_dong[-1][4]
        if m:
            hang.append({"khung": ten, "rsi": rsi, "pha": pha, **m})
    if not hang:
        return None
    pha_tren = {}
    for tf, (itv, gop) in TOP100_KHUNG_TREN.items():
        bb = _bars_gop(_bars_binance, sym, itv, gop, 400)
        if bb and len(bb) >= 61:
            d = K23D.doc_khung([x[4] for x in bb[:-1]])
            pha_tren[tf] = ("▲" if d["ema"] > d["wma"] else "▼" if d["ema"] < d["wma"] else "–") if d and d.get("ema") is not None else "–"
        else:
            pha_tren[tf] = "–"
    thu_tu = min(h["thu_tu"] for h in hang)
    ky = {0: "🟢", 1: "⏳", 2: "🔵", 3: "❌"}.get(thu_tu, "⚪")
    return {"symbol": sym, "exchange": "Binance", "gia": gia, "hang": hang,
            "ky": ky, "thu_tu": thu_tu, "mau": K23_NHOM.get(ky, K23_NHOM["⚪"])[1],
            "pha_tren": " ".join(f"{tf.upper()}{v}" for tf, v in pha_tren.items())}

@st.cache_data(ttl=300)
def scan_top100():
    """LIỆT KÊ coin CÓ MÔ HÌNH K23 trong Top 100 thanh khoản Binance. Không chấm điểm."""
    if K23 is None:
        return [], f"Thiếu file k23: {K23_LOI}", 0
    syms = _binance_top100_symbols()
    if not syms:
        return [], "Không lấy được ticker 24h Binance (kiểm tra mạng/API).", 0
    results = []
    with ThreadPoolExecutor(max_workers=WORKERS_BINANCE) as ex:
        for res in ex.map(_top100_mot_coin, syms):
            if res:
                results.append(res)
    results.sort(key=lambda x: x["thu_tu"])     # sort ổn định — trong nhóm giữ thứ hạng volume
    return results, None, len(syms)

def analyze_narrative(gainers):
    nmap={"artificial-intelligence":"🤖 AI / Agent","ai":"🤖 AI / Agent","agent":"🤖 AI / Agent",
          "real-world-assets":"🏦 RWA","rwa":"🏦 RWA",
          "depin":"📡 DePIN","decentralized-physical":"📡 DePIN",
          "gaming":"🎮 GameFi","play-to-earn":"🎮 GameFi",
          "defi":"💰 DeFi","decentralized-finance":"💰 DeFi",
          "memes":"🐸 Meme","sports":"⚽ Sports","nft":"🖼️ NFT",
          "layer-2":"⚡ Layer 2","metaverse":"🌐 Metaverse"}
    counts,tokens={},{}
    for t in gainers:
        matched=set()
        for tag in t.get("tags",[]):
            tl=tag.lower().replace(" ","-")
            for k,n in nmap.items():
                if k in tl and n not in matched:
                    matched.add(n)
                    counts[n]=counts.get(n,0)+1
                    tokens.setdefault(n,[]).append(t)
        if not matched:
            counts["🔮 Other"]=counts.get("🔮 Other",0)+1
            tokens.setdefault("🔮 Other",[]).append(t)
    return dict(sorted(counts.items(),key=lambda x:x[1],reverse=True)), tokens

# ─── SCORING ──────────────────────────────────────────────────────────────────
def score_token(data):
    score=0; fg,fr,fy=[],[],[]
    bd={}
    md=data.get("market_data",{})
    mcap=md.get("market_cap",{}).get("usd") or 0
    fdv=md.get("fully_diluted_valuation",{}).get("usd") or 0
    circ=md.get("circulating_supply") or 0
    maxs=md.get("max_supply") or md.get("total_supply") or circ
    vol=md.get("total_volume",{}).get("usd") or 0
    ath_c=md.get("ath_change_percentage",{}).get("usd") or 0
    c24=md.get("price_change_percentage_24h") or 0
    c7=md.get("price_change_percentage_7d") or 0

    if 0<mcap<1e6: s=25;fg.append("🎯 Market cap < $1M — micro-cap, tiềm năng x lớn")
    elif mcap<5e6: s=18;fg.append("✅ Market cap < $5M — low-cap")
    elif mcap<20e6: s=10;fy.append("⚠️ Market cap $5M–$20M")
    elif mcap<100e6: s=4;fy.append("⚠️ Market cap $20M–$100M")
    else: s=0;fr.append("❌ Market cap > $100M — upside hạn chế")
    score+=s;bd["Market Cap"]=s

    ratio=fdv/mcap if fdv>0 and mcap>0 else 0
    if ratio==0: s=10;fy.append("⚠️ Không có data FDV")
    elif ratio<3: s=20;fg.append(f"✅ FDV/Mcap = {ratio:.1f}x — lành mạnh")
    elif ratio<7: s=12;fy.append(f"⚠️ FDV/Mcap = {ratio:.1f}x — dilution trung bình")
    elif ratio<15: s=5;fr.append(f"🚨 FDV/Mcap = {ratio:.1f}x — dilution cao")
    else: s=0;fr.append(f"❌ FDV/Mcap = {ratio:.1f}x — NGUY HIỂM")
    score+=s;bd["FDV/Mcap"]=s

    cp=(circ/maxs*100) if maxs>0 and circ>0 else 0
    if cp==0: s=5;fy.append("⚠️ Không có data supply")
    elif cp<15: s=20;fg.append(f"🚀 Circ supply {cp:.1f}% — rất thấp, dễ pump")
    elif cp<30: s=15;fg.append(f"✅ Circ supply {cp:.1f}%")
    elif cp<60: s=8;fy.append(f"⚠️ Circ supply {cp:.1f}%")
    else: s=3;fy.append(f"⚠️ Circ supply {cp:.1f}% — phần lớn unlocked")
    score+=s;bd["Circ Supply"]=s

    vr=vol/mcap if mcap>0 and vol>0 else 0
    if vr==0: s=0;fr.append("❌ Không có volume")
    elif 0.1<vr<1.0: s=15;fg.append(f"✅ Vol/Mcap = {vr:.2f} — liquidity tốt")
    elif vr>=1.0: s=8;fy.append(f"⚠️ Vol/Mcap = {vr:.2f} — volume rất cao")
    elif vr>0.02: s=8;fy.append(f"⚠️ Vol/Mcap = {vr:.2f} — volume thấp")
    else: s=2;fr.append("❌ Volume gần chết")
    score+=s;bd["Volume/Mcap"]=s

    if ath_c<-90: s=10;fg.append(f"💀 -{abs(ath_c):.0f}% từ ATH — đáy sâu")
    elif ath_c<-75: s=8;fg.append(f"📉 -{abs(ath_c):.0f}% từ ATH")
    elif ath_c<-50: s=5;fy.append(f"⚠️ -{abs(ath_c):.0f}% từ ATH")
    elif ath_c<-20: s=2;fy.append(f"⚠️ -{abs(ath_c):.0f}% từ ATH — gần ATH")
    else: s=0;fr.append("❌ Near ATH — rủi ro cao")
    score+=s;bd["ATH Dist"]=s

    comm=data.get("community_data",{})
    soc=(comm.get("twitter_followers") or 0)+(comm.get("telegram_channel_user_count") or 0)
    if 1000<soc<50000: s=10;fg.append(f"✅ Community nhỏ ({soc:,}) — còn early")
    elif soc<=1000: s=6;fy.append(f"⚠️ Community rất nhỏ ({soc:,})")
    elif soc<200000: s=5;fy.append(f"⚠️ Community trung bình ({soc:,})")
    else: s=2;fy.append(f"⚠️ Community lớn ({soc:,})")
    score+=s;bd["Community"]=s

    if score>=80: g,gc,gl="S","#a371f7","CỰC CAO"
    elif score>=65: g,gc,gl="A","#3fb950","CAO"
    elif score>=50: g,gc,gl="B","#58a6ff","TRUNG BÌNH"
    elif score>=35: g,gc,gl="C","#d29922","THẤP"
    else: g,gc,gl="D","#f85149","RẤT THẤP"
    return {"score":score,"grade":g,"grade_color":gc,"grade_label":gl,
            "fg":fg,"fr":fr,"fy":fy,"bd":bd,
            "mcap":mcap,"fdv":fdv,"ratio":ratio,"cp":cp,"vr":vr,
            "c24":c24,"c7":c7,"ath_c":ath_c}

# ─── HEADER ───────────────────────────────────────────────────────────────────
st.markdown("""
<div class="main-header">
    <p class="main-title">💎 Gem Hunter</p>
    <p style="color:#8b949e;font-size:0.9rem;margin-top:8px;">Quán tính M5 · Top 100 Binance · Narrative Scanner · Câu Râu · Range Bot · Dữ liệu realtime</p>
</div>
""", unsafe_allow_html=True)

ci, cb = st.columns([4,1])
with ci:
    query = st.text_input("", placeholder="🔍  Nhập tên token, symbol... (vd: AIA, LAB, COAI)", key="q", label_visibility="collapsed")
with cb:
    search_btn = st.button("Phân tích", use_container_width=True)

st.markdown("")

# ─── SEARCH RESULT ────────────────────────────────────────────────────────────
if search_btn and query:
    with st.spinner("🔍 Đang tìm..."):
        results = search_token(query)
    if not results:
        st.error("Không tìm thấy token.")
    else:
        coin_id = results[0]["id"]
        with st.spinner("📊 Đang load data..."):
            data = get_token_data(coin_id)

        if not data or data.get("error")=="rate_limit":
            st.warning("⏳ Rate limit. Chờ 60 giây rồi thử lại.")
        elif data.get("error"):
            st.error(f"Lỗi: {data['error']}")
        else:
            r = score_token(data)
            md = data.get("market_data",{})
            price = md.get("current_price",{}).get("usd",0)
            ath = md.get("ath",{}).get("usd",0)
            vol = md.get("total_volume",{}).get("usd",0)
            cats = data.get("categories",[])[:3]
            cat_html = " ".join([f'<span class="badge badge-blue">{c}</span>' for c in cats if c])

            st.markdown(f"""
            <div class="token-hdr">
                <div style="display:flex;align-items:center;gap:12px;margin-bottom:12px;">
                    <img src="{data.get('image',{}).get('small','')}" width="44" style="border-radius:50%;">
                    <div>
                        <span style="font-size:1.6rem;font-weight:700;">{data.get('name','')}</span>
                        <span style="background:#21262d;color:#58a6ff;padding:3px 10px;border-radius:6px;font-size:0.82rem;font-weight:600;margin-left:8px;">{data.get('symbol','').upper()}</span>
                    </div>
                </div>
                <div style="display:flex;align-items:baseline;gap:14px;flex-wrap:wrap;">
                    <span style="font-size:2rem;font-weight:700;">{fmt_price(price)}</span>
                    <span style="color:{pct_color(r['c24'])};font-size:1rem;font-weight:600;">{pct_str(r['c24'])} (24h)</span>
                    <span style="color:{pct_color(r['c7'])};font-size:0.9rem;">{pct_str(r['c7'])} (7d)</span>
                </div>
                <div style="margin-top:8px;">{cat_html}</div>
            </div>
            """, unsafe_allow_html=True)

            c1,c2,c3,c4 = st.columns(4)
            with c1: st.markdown(f'<div class="card"><div style="font-size:2.8rem;font-weight:700;color:{r["grade_color"]}">{r["grade"]}</div><div style="font-size:1.3rem;font-weight:600;color:{r["grade_color"]}">{r["score"]}/100</div><div style="color:#8b949e;font-size:0.78rem;margin-top:4px;text-transform:uppercase;">Tiềm năng {r["grade_label"]}</div></div>', unsafe_allow_html=True)
            with c2: st.markdown(f'<div class="card"><div style="font-size:1.6rem;font-weight:700;color:#58a6ff">{fmt_usd(r["mcap"])}</div><div style="color:#8b949e;font-size:0.75rem;text-transform:uppercase;margin-top:4px;">Market Cap</div><div style="color:#8b949e;font-size:0.78rem;margin-top:6px;">FDV: {fmt_usd(r["fdv"])}</div></div>', unsafe_allow_html=True)
            with c3: st.markdown(f'<div class="card"><div style="font-size:1.6rem;font-weight:700;color:#d29922">{r["ratio"]:.1f}x</div><div style="color:#8b949e;font-size:0.75rem;text-transform:uppercase;margin-top:4px;">FDV / Mcap</div><div style="color:#8b949e;font-size:0.78rem;margin-top:6px;">Circ: {r["cp"]:.1f}%</div></div>', unsafe_allow_html=True)
            with c4: st.markdown(f'<div class="card"><div style="font-size:1.6rem;font-weight:700;color:#f85149">{pct_str(r["ath_c"])}</div><div style="color:#8b949e;font-size:0.75rem;text-transform:uppercase;margin-top:4px;">Từ ATH ({fmt_price(ath)})</div><div style="color:#8b949e;font-size:0.78rem;margin-top:6px;">Vol: {fmt_usd(vol)}</div></div>', unsafe_allow_html=True)

            st.markdown("<br>", unsafe_allow_html=True)
            cl, cr = st.columns(2)
            with cl:
                st.markdown('<div class="sec">🚦 Phân tích Tokenomics</div>', unsafe_allow_html=True)
                for f in r["fg"]: st.markdown(f'<div class="flag-green">{f}</div>', unsafe_allow_html=True)
                for f in r["fy"]: st.markdown(f'<div class="flag-yellow">{f}</div>', unsafe_allow_html=True)
                for f in r["fr"]: st.markdown(f'<div class="flag-red">{f}</div>', unsafe_allow_html=True)
            with cr:
                st.markdown('<div class="sec">📊 Score Breakdown</div>', unsafe_allow_html=True)
                max_s={"Market Cap":25,"FDV/Mcap":20,"Circ Supply":20,"Volume/Mcap":15,"ATH Dist":10,"Community":10}
                fig=go.Figure()
                fig.add_trace(go.Bar(y=list(r["bd"].keys()),x=[max_s[k] for k in r["bd"]],orientation='h',marker_color='#21262d'))
                fig.add_trace(go.Bar(y=list(r["bd"].keys()),x=list(r["bd"].values()),orientation='h',
                    marker_color=r["grade_color"],
                    text=[f"{v}/{max_s[k]}" for k,v in r["bd"].items()],textposition='outside',
                    textfont=dict(color='#e6edf3',size=11)))
                fig.update_layout(barmode='overlay',paper_bgcolor='rgba(0,0,0,0)',plot_bgcolor='rgba(0,0,0,0)',
                    font=dict(color='#8b949e',family='Inter'),showlegend=False,height=250,
                    margin=dict(l=0,r=60,t=0,b=0),
                    xaxis=dict(showgrid=False,showticklabels=False,zeroline=False),
                    yaxis=dict(showgrid=False,tickfont=dict(color='#e6edf3',size=11)))
                st.plotly_chart(fig,use_container_width=True)

            tickers=data.get("tickers",[])[:3]
            if tickers:
                st.markdown("<br>", unsafe_allow_html=True)
                st.markdown('<div class="sec">🏦 Đang giao dịch trên</div>', unsafe_allow_html=True)
                ecols=st.columns(3)
                for i,t in enumerate(tickers):
                    with ecols[i]:
                        st.markdown(f'<div class="card" style="text-align:left;"><div style="font-weight:600;">{t.get("market",{}).get("name","")}</div><div style="color:#58a6ff;font-size:0.85rem;">{t.get("base","")}/{t.get("target","")}</div><div style="color:#8b949e;font-size:0.78rem;margin-top:4px;">Vol: {fmt_usd(t.get("converted_volume",{}).get("usd",0))}</div></div>', unsafe_allow_html=True)

            desc=data.get("description",{}).get("en","")
            if desc:
                st.markdown("<br>", unsafe_allow_html=True)
                st.markdown('<div class="sec">📝 Mô tả</div>', unsafe_allow_html=True)
                st.markdown(f'<div style="color:#8b949e;font-size:0.85rem;line-height:1.6;">{desc[:400]}{"..."if len(desc)>400 else""}</div>', unsafe_allow_html=True)

            st.markdown('<div class="warning">⚠️ <strong>Disclaimer:</strong> Chỉ hỗ trợ phân tích dữ liệu, KHÔNG phải lời khuyên đầu tư. Luôn verify thủ công trước khi vào lệnh.</div>', unsafe_allow_html=True)

# ─── TABS ─────────────────────────────────────────────────────────────────────
st.markdown("<br><hr style='border-color:#21262d;'><br>", unsafe_allow_html=True)
tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs(["🔥 Trending", "💎 Micro-cap <$5M", "🔍 Narrative Scanner", "🎣 Câu Râu", "⚡ Quán tính M5", "🚀 Top 100"])

with tab1:
    trending=get_trending()
    if trending:
        hcols=st.columns([0.4,2,1.2,1.2,1.2,1.5])
        for col,h in zip(hcols,["#","Token","Giá","24h","Mcap","Signal"]):
            col.markdown(f'<div style="color:#8b949e;font-size:0.72rem;text-transform:uppercase;padding-bottom:8px;">{h}</div>',unsafe_allow_html=True)
        for i,item in enumerate(trending[:10]):
            c=item.get("item",{}); d=c.get("data",{})
            pu=d.get("price",0); ch=d.get("price_change_percentage_24h",{}).get("usd",0)
            rank=c.get("market_cap_rank",9999)
            sig="🔥 Early" if rank>500 else "👀 Watch" if rank>200 else "📊 Big"
            cols=st.columns([0.4,2,1.2,1.2,1.2,1.5])
            cols[0].markdown(f'<div style="color:#8b949e;padding-top:10px;">{i+1}</div>',unsafe_allow_html=True)
            cols[1].markdown(f'<div style="display:flex;align-items:center;gap:8px;padding-top:6px;"><img src="{c.get("small","")}" width="22" style="border-radius:50%;"><span style="font-weight:500;">{c.get("name","")}</span> <span style="color:#8b949e;font-size:0.78rem;">{c.get("symbol","")}</span></div>',unsafe_allow_html=True)
            cols[2].markdown(f'<div style="padding-top:10px;">{fmt_price(pu) if pu else "N/A"}</div>',unsafe_allow_html=True)
            cols[3].markdown(f'<div style="color:{pct_color(ch)};padding-top:10px;">{pct_str(ch)}</div>',unsafe_allow_html=True)
            cols[4].markdown(f'<div style="color:#8b949e;padding-top:10px;">{d.get("market_cap","N/A")}</div>',unsafe_allow_html=True)
            cols[5].markdown(f'<div style="padding-top:10px;">{sig}</div>',unsafe_allow_html=True)
    else:
        st.info("Đang tải...")

with tab2:
    st.markdown('<div style="color:#8b949e;font-size:0.82rem;margin-bottom:12px;">Market cap $100K–$5M · Volume đáng chú ý · Refresh mỗi 2 phút</div>',unsafe_allow_html=True)
    lc=get_microcap()
    if lc:
        hcols=st.columns([2,1.2,1.2,1.2,1.2,1.2])
        for col,h in zip(hcols,["Token","Giá","24h","Mcap","Volume","FDV"]):
            col.markdown(f'<div style="color:#8b949e;font-size:0.72rem;text-transform:uppercase;padding-bottom:8px;">{h}</div>',unsafe_allow_html=True)
        for coin in lc:
            ch=coin.get("price_change_percentage_24h",0)
            cols=st.columns([2,1.2,1.2,1.2,1.2,1.2])
            cols[0].markdown(f'<div style="display:flex;align-items:center;gap:8px;padding-top:6px;"><img src="{coin.get("image","")}" width="22" style="border-radius:50%;"><span style="font-weight:500;font-size:0.88rem;">{coin.get("name","")}</span> <span style="color:#8b949e;font-size:0.72rem;">{coin.get("symbol","").upper()}</span></div>',unsafe_allow_html=True)
            cols[1].markdown(f'<div style="padding-top:10px;font-size:0.88rem;">{fmt_price(coin.get("current_price",0))}</div>',unsafe_allow_html=True)
            cols[2].markdown(f'<div style="color:{pct_color(ch)};padding-top:10px;font-size:0.88rem;">{pct_str(ch)}</div>',unsafe_allow_html=True)
            cols[3].markdown(f'<div style="padding-top:10px;font-size:0.88rem;">{fmt_usd(coin.get("market_cap",0))}</div>',unsafe_allow_html=True)
            cols[4].markdown(f'<div style="padding-top:10px;font-size:0.88rem;color:#8b949e;">{fmt_usd(coin.get("total_volume",0))}</div>',unsafe_allow_html=True)
            cols[5].markdown(f'<div style="padding-top:10px;font-size:0.88rem;color:#8b949e;">{fmt_usd(coin.get("fully_diluted_valuation",0))}</div>',unsafe_allow_html=True)
    else:
        st.info("Đang tải...")

with tab3:
    st.markdown("""
    <div style="background:#161b22;border:1px solid #21262d;border-radius:10px;padding:14px 18px;margin-bottom:16px;">
        <div style="font-weight:600;color:#e6edf3;">🔍 Narrative Scanner</div>
        <div style="color:#8b949e;font-size:0.82rem;margin-top:4px;">Phát hiện narrative đang pump → tìm gem chưa pump cùng sector · Cache 30 phút</div>
    </div>
    """, unsafe_allow_html=True)

    if st.button("🔄 Refresh / Scan ngay", use_container_width=False):
        get_top_gainers_cmc.clear()   # CHỈ xóa cache narrative, không đụng CG/Range
        get_gems_by_tags.clear()
        st.rerun()

    if not CMC_KEY:
        st.error("⚠️ Chưa cấu hình CMC_API_KEY trong Streamlit Secrets.")
    else:
        with st.spinner("📊 Đang scan top gainers 7 ngày..."):
            gainers, err = get_top_gainers_cmc()

        if err and err != "no_key":
            st.error(f"Lỗi CMC API: {err}")
        elif not gainers:
            st.info("Không tìm thấy token nào +30% trong 7 ngày với market cap < $5M. Thị trường đang sideways.")
        else:
            nc, nt = analyze_narrative(gainers)
            top_narr = list(nc.keys())[0] if nc else ""
            top_count = list(nc.values())[0] if nc else 0

            st.markdown(f"""
            <div style="background:linear-gradient(135deg,#1a2e1a,#0d1117);border:1px solid #3fb950;border-radius:12px;padding:18px;margin-bottom:16px;text-align:center;">
                <div style="color:#8b949e;font-size:0.72rem;text-transform:uppercase;letter-spacing:0.1em;">Narrative đang HOT</div>
                <div style="font-size:1.8rem;font-weight:700;color:#3fb950;margin-top:6px;">{top_narr}</div>
                <div style="color:#8b949e;font-size:0.82rem;margin-top:4px;">{top_count} token +30%+ · {len(gainers)} gainers tổng</div>
            </div>
            """, unsafe_allow_html=True)

            st.markdown('<div class="sec">📊 Phân bổ Narrative</div>', unsafe_allow_html=True)
            ncols = st.columns(min(len(nc), 4))
            for i, (narr, cnt) in enumerate(list(nc.items())[:4]):
                with ncols[i]:
                    pct = cnt/len(gainers)*100
                    st.markdown(f"""
                    <div class="card">
                        <div style="font-size:1.4rem;">{narr.split()[0]}</div>
                        <div style="font-size:1.1rem;font-weight:700;color:#58a6ff;margin-top:4px;">{cnt} tokens</div>
                        <div style="color:#8b949e;font-size:0.78rem;">{' '.join(narr.split()[1:])}</div>
                        <div style="color:#3fb950;font-size:0.72rem;margin-top:4px;">{pct:.0f}% gainers</div>
                    </div>
                    """, unsafe_allow_html=True)

            st.markdown("<br>", unsafe_allow_html=True)

            st.markdown(f'<div class="sec">🚀 Top {len(gainers)} token +30%+ (7 ngày) · Mcap < $5M</div>', unsafe_allow_html=True)
            hcols=st.columns([2,1.2,1.2,1.2,1.2,2])
            for col,h in zip(hcols,["Token","Giá","7 ngày","24h","Mcap","Narrative"]):
                col.markdown(f'<div style="color:#8b949e;font-size:0.72rem;text-transform:uppercase;padding-bottom:8px;">{h}</div>',unsafe_allow_html=True)
            for t in gainers:
                cols=st.columns([2,1.2,1.2,1.2,1.2,2])
                cols[0].markdown(f'<div style="padding-top:8px;font-weight:500;">{t["name"]} <span style="color:#8b949e;font-size:0.75rem;">{t["symbol"]}</span></div>',unsafe_allow_html=True)
                cols[1].markdown(f'<div style="padding-top:8px;font-size:0.88rem;">{fmt_price(t["price"])}</div>',unsafe_allow_html=True)
                cols[2].markdown(f'<div style="color:#3fb950;padding-top:8px;font-weight:600;">+{t["change_7d"]:.0f}%</div>',unsafe_allow_html=True)
                cols[3].markdown(f'<div style="color:{pct_color(t["change_24h"])};padding-top:8px;">{pct_str(t["change_24h"])}</div>',unsafe_allow_html=True)
                cols[4].markdown(f'<div style="padding-top:8px;color:#8b949e;font-size:0.88rem;">{fmt_usd(t["market_cap"])}</div>',unsafe_allow_html=True)
                tags_html=" ".join([f'<span class="badge badge-purple">{tg[:12]}</span>' for tg in t["tags"][:2]])
                cols[5].markdown(f'<div style="padding-top:6px;">{tags_html}</div>',unsafe_allow_html=True)

            st.markdown("<br>", unsafe_allow_html=True)
            st.markdown('<div class="sec">💎 Gem chưa pump — cùng narrative đang hot</div>', unsafe_allow_html=True)

            narr_tag_map={
                "ai":["artificial-intelligence","ai","agent","machine-learning"],
                "rwa":["real-world-assets","rwa","asset"],
                "depin":["depin","infrastructure","physical"],
                "gamefi":["gaming","play-to-earn","game","nft-gaming"],
                "defi":["defi","decentralized-finance","yield","dex"],
                "meme":["memes","meme","dog","cat"],
                "sports":["sports","fan-token","football"],
            }
            search_tags=["ai","agent"]
            if top_narr:
                tn=top_narr.lower()
                for k,tags in narr_tag_map.items():
                    if k in tn:
                        search_tags=tags; break

            with st.spinner(f"🔍 Đang tìm gem chưa pump trong {top_narr}..."):
                gems=get_gems_by_tags(search_tags)

            if gems:
                st.markdown(f'<div style="color:#8b949e;font-size:0.82rem;margin-bottom:10px;">{len(gems)} token tiềm năng · Sắp xếp theo Vol/Mcap (tín hiệu accumulation 🔥)</div>',unsafe_allow_html=True)
                hcols=st.columns([2,1.2,1.2,1.2,1.2,1.2])
                for col,h in zip(hcols,["Token","Giá","24h","7 ngày","Mcap","Vol/Mcap"]):
                    col.markdown(f'<div style="color:#8b949e;font-size:0.72rem;text-transform:uppercase;padding-bottom:8px;">{h}</div>',unsafe_allow_html=True)
                for gem in gems:
                    vr=gem["vol_mcap"]
                    sig="🔥" if vr>0.5 else "👀" if vr>0.2 else "📊"
                    cols=st.columns([2,1.2,1.2,1.2,1.2,1.2])
                    cols[0].markdown(f'<div style="padding-top:8px;font-weight:500;">{gem["name"]} <span style="color:#8b949e;font-size:0.75rem;">{gem["symbol"]}</span></div>',unsafe_allow_html=True)
                    cols[1].markdown(f'<div style="padding-top:8px;font-size:0.88rem;">{fmt_price(gem["price"])}</div>',unsafe_allow_html=True)
                    cols[2].markdown(f'<div style="color:{pct_color(gem["change_24h"])};padding-top:8px;">{pct_str(gem["change_24h"])}</div>',unsafe_allow_html=True)
                    cols[3].markdown(f'<div style="color:{pct_color(gem["change_7d"])};padding-top:8px;">{pct_str(gem["change_7d"])}</div>',unsafe_allow_html=True)
                    cols[4].markdown(f'<div style="padding-top:8px;color:#8b949e;font-size:0.88rem;">{fmt_usd(gem["market_cap"])}</div>',unsafe_allow_html=True)
                    cols[5].markdown(f'<div style="padding-top:8px;">{sig} {vr:.2f}x</div>',unsafe_allow_html=True)
            else:
                st.info("Không tìm thấy gem phù hợp trong narrative này.")

with tab4:
    st.markdown("""
    <div style="background:#161b22;border:1px solid #21262d;border-radius:10px;padding:14px 18px;margin-bottom:16px;">
        <div style="font-weight:600;color:#e6edf3;">🎣 Câu Râu — Wick Hunter</div>
        <div style="color:#8b949e;font-size:0.82rem;margin-top:4px;">
            Tìm coin có dáng như mẫu Kevin đưa 13/12 (ARC/USDT H1): sàn đi ngang kéo dài · râu XUỐNG quét lặp rồi rút ·
            râu TRÊN bắn rồi dập · sau đó giá bật khỏi sàn. Máy đếm sự kiện rồi LIỆT KÊ — KHÔNG dự báo coin nào sắp bật ·
            MEXC + Gate + Binance · Cache 5 phút
        </div>
    </div>
    """, unsafe_allow_html=True)

    cw1, cw2, cw3, cw4 = st.columns([1, 1, 1, 1.6])
    with cw1:
        w_mexc = st.checkbox("MEXC", value=True, key="w_mexc")
    with cw2:
        w_gate = st.checkbox("Gate.io", value=True, key="w_gate")
    with cw3:
        w_binance = st.checkbox("Binance", value=False, key="w_binance")
    with cw4:
        w_tf_label = st.selectbox("Khung thời gian", ["M5", "M15", "H1", "H4"], index=2, key="w_tf",
            help="H1 · H4 mới thấy đủ SÀN tích luỹ kéo dài nhiều ngày — mẫu ARC 13/12 phải đọc ở H1 (M15 chỉ thấy ~2 ngày)")
    w_tf_minutes = {"M5": 5, "M15": 15, "H1": 60, "H4": 240}[w_tf_label]

    w_wl_raw = st.text_input(
        "📌 Token ưu tiên (luôn scan — cách nhau dấu phẩy)",
        placeholder="VD: KOMAUSDT, LMGXUSDT  (gõ liền hay có gạch dưới đều được)",
        key="w_watchlist")
    w_watchlist = tuple(s.strip().upper() for s in w_wl_raw.split(",") if s.strip())

    cwa, cwb, cwc = st.columns(3)
    with cwa:
        w_min_wick = st.slider("Độ sâu râu tối thiểu (%)", 1.5, 20.0, 3.0, 0.5,
            help="Cú râu (quét dưới HOẶC bắn trên) ≥ mức này rồi giá RÚT lại mới tính — 3% là mốc đo từ mẫu ARC 13/12 (ngưỡng cũ 6% làm mất đúng mẫu đó)")
    with cwb:
        w_min_count = st.slider("Số râu tối thiểu", 2, 20, 4, 1,
            help="Coin phải có ≥ N cú râu trong 200 nến → hay bị quét, đáng câu")
    with cwc:
        w_band = st.slider("Dải hạng volume (né top)", 0, 1500, (100, 600), 50,
            help="Né top coin (thanh khoản cao = không có râu). Quét dải lowcap.")
        w_rank_start, w_rank_end = w_band

    st.markdown('<div style="color:#8b949e;font-size:0.78rem;margin-top:4px;">💡 Coin đi ngang + râu quét HAI CHIỀU liên tục rồi giá RÚT lại (dáng ARC 13/12). Cột <b>Râu trên</b> = số cú bắn rồi dập (liệt kê thêm) · <b>Vùng đặt LIMIT</b> đo từ râu DƯỚI (nông = hay trúng · sâu = trúng khi wick lớn). Chỉ chơi coin RANGING, SL ngoài range.</div>', unsafe_allow_html=True)

    cwbtn, cwinfo = st.columns([1, 3])
    with cwbtn:
        w_scan_btn = st.button("🎣 Quét câu râu", use_container_width=True, key="wick_scan_btn")
    with cwinfo:
        st.markdown('<div style="color:#8b949e;font-size:0.82rem;padding-top:10px;">⏱ Lấy 400 nến/con · ~30-60s · Cache 5 phút · Chỉ chạy khi bấm</div>', unsafe_allow_html=True)

    if w_scan_btn and (w_mexc or w_gate or w_binance):
        scan_wick_hunter.clear()
        with st.spinner(f"🎣 Đang quét râu · {w_tf_label} · hạng {w_rank_start}–{w_rank_end}..."):
            w_res, w_err = scan_wick_hunter(
                rank_start=w_rank_start, rank_end=w_rank_end, tf_minutes=w_tf_minutes,
                scan_mexc=w_mexc, scan_gate=w_gate, scan_binance=w_binance,
                min_wick_pct=w_min_wick, watchlist=w_watchlist)
        st.session_state["w_results"] = w_res
        st.session_state["w_err"] = w_err
        st.session_state["w_loaded"] = True

    if not w_mexc and not w_gate and not w_binance:
        st.warning("⚠️ Chọn ít nhất 1 sàn để quét.")
    elif not st.session_state.get("w_loaded"):
        st.info("Bấm **Quét câu râu** để tìm coin hay bị râu quét. (Chỉ chạy khi bấm.)")
    else:
        w_results = st.session_state.get("w_results", [])
        w_err = st.session_state.get("w_err")
        if w_err:
            st.error(f"Lỗi: {w_err}")
        elif not w_results:
            st.info("Không thấy coin nào đủ râu. Hạ 'độ sâu' / 'số râu' tối thiểu, hoặc mở rộng dải hạng rồi quét lại.")
        else:
            w_disp = [r for r in w_results if r.get("watched") or r["count"] >= w_min_count]
            mw1, mw2, mw3 = st.columns(3)
            mw1.markdown(f'<div class="card"><div style="font-size:2rem;font-weight:700;color:#a371f7">{len(w_disp)}</div><div style="color:#8b949e;font-size:0.75rem;margin-top:4px;">COIN HAY BỊ RÂU</div></div>', unsafe_allow_html=True)
            _deep = [r for r in w_disp if r["max_wick"] >= 12]
            _many = [r for r in w_disp if r["count"] >= 8]
            mw2.markdown(f'<div class="card"><div style="font-size:2rem;font-weight:700;color:#f85149">{len(_deep)}</div><div style="color:#8b949e;font-size:0.75rem;margin-top:4px;">RÂU SÂU ≥12%</div></div>', unsafe_allow_html=True)
            mw3.markdown(f'<div class="card"><div style="font-size:2rem;font-weight:700;color:#3fb950">{len(_many)}</div><div style="color:#8b949e;font-size:0.75rem;margin-top:4px;">QUÉT NHIỀU ≥8 lần</div></div>', unsafe_allow_html=True)
            st.markdown("<br>", unsafe_allow_html=True)
            st.markdown(f'<div style="color:#8b949e;font-size:0.82rem;margin-bottom:10px;">{len(w_disp)} coin · Sắp xếp theo Score (nhiều râu + sâu + đi ngang)</div>', unsafe_allow_html=True)

            hc = st.columns([1, 1.7, 1.0, 0.8, 0.9, 0.9, 0.8, 2.2, 0.9])
            for col, h in zip(hc, ["Sàn", "Symbol", "Giá", "Số râu", "Sâu TB", "Sâu nhất", "Râu trên", "Vùng đặt LIMIT", "Score"]):
                col.markdown(f'<div style="color:#8b949e;font-size:0.72rem;text-transform:uppercase;padding-bottom:8px;">{h}</div>', unsafe_allow_html=True)

            def _fpw(v):
                return f"${v:.6f}" if v < 0.01 else f"${v:.4f}" if v < 1 else f"${v:.2f}"

            for it in w_disp:
                cols = st.columns([1, 1.7, 1.0, 0.8, 0.9, 0.9, 0.8, 2.2, 0.9])
                ex = it.get("exchange", "")
                exb = {"MEXC": "badge-mexc", "Gate": "badge-gate", "Binance": "badge-binance"}.get(ex, "badge-gate")
                cols[0].markdown(f'<div style="padding-top:8px;"><span class="badge {exb}">{ex}</span></div>', unsafe_allow_html=True)
                star = "📌 " if it.get("watched") else ""
                wn = it.get("warnings", [])
                wh = f'<div style="color:#e3b341;font-size:0.65rem;margin-top:2px;">⚠️ {", ".join(wn)}</div>' if (it.get("watched") and wn) else ""
                cols[1].markdown(f'<div style="padding-top:8px;font-weight:600;color:#58a6ff;">{star}{it["symbol"]}{wh}</div>', unsafe_allow_html=True)
                cols[2].markdown(f'<div style="padding-top:8px;font-size:0.85rem;">{_fpw(it["current_price"])}</div>', unsafe_allow_html=True)
                cols[3].markdown(f'<div style="padding-top:8px;font-weight:700;color:#a371f7;">{it["count"]}</div>', unsafe_allow_html=True)
                cols[4].markdown(f'<div style="padding-top:8px;color:#d29922;font-size:0.85rem;">{it["avg_wick"]}%</div>', unsafe_allow_html=True)
                cols[5].markdown(f'<div style="padding-top:8px;color:#f85149;font-size:0.85rem;">{it["max_wick"]}%</div>', unsafe_allow_html=True)
                cols[6].markdown(f'<div style="padding-top:8px;font-size:0.8rem;color:#8b949e;">{it["tren"]} cú</div>', unsafe_allow_html=True)
                cols[7].markdown(f'<div style="padding-top:8px;font-size:0.8rem;color:#3fb950;">{_fpw(it["limit_lo"])} <span style="color:#8b949e;">→</span> {_fpw(it["limit_hi"])}</div>', unsafe_allow_html=True)
                sc = it["score"]
                scc = "#3fb950" if sc >= 60 else "#d29922" if sc >= 40 else "#8b949e"
                cols[8].markdown(f'<div style="padding-top:8px;font-weight:700;color:{scc};">{sc}</div>', unsafe_allow_html=True)

            st.markdown('<div class="warning">⚠️ RỦI RO: "râu quét rồi rút" ≠ "dump thật gãy range". Nếu coin GÃY range → limit trúng vào dao rơi. → Chỉ đặt trên coin ĐI NGANG xác nhận · <b>stagger</b> limit nhiều mức (nông→sâu) · <b>size NHỎ</b> mỗi mức · có <b>SL</b> cắt khi gãy range dứt khoát. KHÔNG "trung bình giá" khi gãy.</div>', unsafe_allow_html=True)

def _fp(v):
    if v is None: return "—"
    return f"{v:.4g}" if v < 0.01 else f"{v:.6g}"

with tab5:
    # ── điều khiển DÙNG CHUNG cho ba khối ──
    ce1, ce2, ce3, ce4 = st.columns([1, 1, 1, 3])
    with ce1:
        tp_mexc = st.checkbox("MEXC", value=True, key="k23_mexc")
    with ce2:
        tp_gate = st.checkbox("Gate.io", value=True, key="k23_gate")
    with ce3:
        tp_binance = st.checkbox("Binance", value=False, key="k23_binance")
    with ce4:
        tp_wl_raw = st.text_input("📌 Token ưu tiên (luôn scan — cách nhau dấu phẩy)",
                                  placeholder="VD: GRAMUSDT, UNI_USDT", key="k23_watchlist")
    tp_watchlist = tuple(s.strip().upper() for s in tp_wl_raw.split(",") if s.strip())

    # ════════════════ ⚡ QUÁN TÍNH M5 (Kevin 30/12) — thay bảng 📐 Mô hình K23 ════════════════
    st.markdown("""
    <div style="background:#161b22;border:1px solid #3fb950;border-radius:10px;padding:14px 18px;margin:8px 0 16px;">
        <div style="font-weight:600;color:#e6edf3;">⚡ Quán tính M5 — hoàn thành quán tính cũ, vừa ra quán tính mới</div>
        <div style="color:#8b949e;font-size:0.82rem;margin-top:4px;">
            M5 có quán tính (RSI đóng ≥ 75) → nghỉ, RSI không thủng 40 → giá qua đỉnh cũ <b>và RSI ra quán tính mới</b>.
            Giá hồi đo fibo trên thân nến: tới 0.5 còn mạnh · quá 0.7 thì không hiện. Chỉ tính nến đã đóng.
            Lực mua khung nhỏ còn thì quán tính lan lên khung lớn. <b>Máy chỉ báo có quán tính, vào lệnh và SL Kevin tự canh.</b>
        </div>
    </div>
    """, unsafe_allow_html=True)
    qt_band = st.slider("Dải hạng volume", 0, 1500, (0, 500), 50, key="qt_band")
    qb1, qb2 = st.columns([1, 3])
    with qb1:
        qt_btn = st.button("⚡ Quét quán tính", use_container_width=True, key="qt_scan_btn")
    with qb2:
        st.markdown(f'<div style="color:#8b949e;font-size:0.82rem;padding-top:10px;">⏱ {K23_SO_NEN} nến M5 / con · khoảng 1–2 phút · Chỉ chạy khi bấm</div>', unsafe_allow_html=True)

    if not (tp_mexc or tp_gate or tp_binance):
        st.warning("⚠️ Chọn ít nhất 1 sàn để quét.")
    elif qt_btn:
        scan_quan_tinh.clear()
        with st.spinner(f"⚡ Đang quét quán tính M5 · hạng {qt_band[0]}–{qt_band[1]}..."):
            st.session_state["qt_results"], st.session_state["qt_err"] = scan_quan_tinh(
                rank_start=qt_band[0], rank_end=qt_band[1], scan_mexc=tp_mexc, scan_gate=tp_gate,
                scan_binance=tp_binance, watchlist=tp_watchlist)

    if "qt_results" in st.session_state:
        q_res, q_err = st.session_state["qt_results"], st.session_state["qt_err"]
        QT_GD = {2: ("⚡ Đang có quán tính", "RSI M5 đang trong vùng", "#3fb950"), 3: ("⏳ Đang nghỉ", "vừa ra quán tính, đang điều chỉnh", "#d29922")}
        if q_err:
            st.error(f"Lỗi: {q_err}")
        elif not q_res:
            st.info("Lúc này không coin nào vừa ra quán tính mới trên M5. Mở rộng dải hạng hoặc quét lại sau.")
        else:
            for col, (g, (ten, mo_ta, mau)) in zip(st.columns(2), QT_GD.items()):
                col.markdown(f'<div class="card"><div style="font-size:2rem;font-weight:700;color:{mau}">{sum(r["gd"] == g for r in q_res)}</div><div style="color:#8b949e;font-size:0.75rem;margin-top:4px;">{ten} — {mo_ta}</div></div>', unsafe_allow_html=True)
            st.markdown(f'<div style="color:#8b949e;font-size:0.82rem;margin:10px 0;">{len(q_res)} coin · quán tính mới nhất lên trước</div>', unsafe_allow_html=True)
            WQ = [1.0, 1.6, 1.7, 1.1, 1.2, 1.0, 1.0, 1.2]
            for col, h in zip(st.columns(WQ), ["Sàn", "Coin", "M5 đang", "M15 có quán tính", "Cú A mới", "Giá hồi", "Lần liên tiếp", "Quán tính cách đây"]):
                col.markdown(f'<div style="color:#8b949e;font-size:0.72rem;text-transform:uppercase;padding-bottom:8px;">{h}</div>', unsafe_allow_html=True)
            for it in q_res[:150]:
                cols = st.columns(WQ)
                ex = it["exchange"] + (f" · {it['san_kia']}" if it.get("san_kia") else "")
                ten, _, mau = QT_GD[it["gd"]]
                cols[0].markdown(f'<div style="padding-top:8px;"><span class="badge badge-{it["exchange"].lower()}">{ex}</span></div>', unsafe_allow_html=True)
                cols[1].markdown(f'<div style="padding-top:8px;font-weight:600;color:#58a6ff;">{"📌 " if it["watched"] else ""}{it["symbol"]}<br><span style="color:#8b949e;font-weight:400;font-size:0.8rem;">{_fp(it["gia"])}</span></div>', unsafe_allow_html=True)
                cols[2].markdown(f'<div style="padding-top:8px;font-size:0.85rem;font-weight:600;color:{mau};">{ten}</div>', unsafe_allow_html=True)
                cols[3].markdown(f'<div style="padding-top:8px;font-size:0.85rem;color:{"#3fb950" if it["m15"] else "#8b949e"};">{"✓ có" if it["m15"] else "chưa"}<br><span style="color:#8b949e;font-size:0.8rem;">RSI {it["rsi15"]}</span></div>', unsafe_allow_html=True)
                cols[4].markdown(f'<div style="padding-top:8px;font-size:0.8rem;">+{it["a_moi"]:.1f}%<br><span style="color:#8b949e;">RSI {it["rsi_moi"]}</span></div>', unsafe_allow_html=True)
                cols[5].markdown(f'<div style="padding-top:8px;font-size:0.85rem;color:{"#3fb950" if it["hoi"] <= 50 else "#d29922"};">{"—" if it["gd"] == 2 else str(it["hoi"]) + "%"}</div>', unsafe_allow_html=True)
                cols[6].markdown(f'<div style="padding-top:8px;font-size:0.85rem;">{it["lan"]}</div>', unsafe_allow_html=True)
                cols[7].markdown(f'<div style="padding-top:8px;font-size:0.85rem;color:#a371f7;">{it["tuoi"] * 5} phút</div>', unsafe_allow_html=True)

    # ════════════════ 🌊 SÓNG 2 — LỰC MUA TẠM NGHỈ (Kevin chốt 11/10) ════════════════
    st.markdown("""
    <div style="background:#161b22;border:1px solid #1f6feb;border-radius:10px;padding:14px 18px;margin:8px 0 16px;">
        <div style="font-weight:600;color:#e6edf3;">🌊 Sóng 2 — cú A pump mạnh · B đi ngang lực mua tạm nghỉ · C vào ăn sóng 2</div>
        <div style="color:#8b949e;font-size:0.82rem;margin-top:4px;">
            Cú A ở <b>4H · 8H · 12H · 1D</b> có quán tính (đỉnh RSI ≥ 80) · trong sóng B <b>RSI không thủng 50</b>, cả sau C ·
            giá B hồi ≤ 0.5 bậc 1 · ≤ 0.618 bậc 2 · thủng 0.7 = cú A hết hiệu lực (29/11: fibo không làm SL — SL = đáy cấu trúc khung vào) ·
            khung trên (cụm 1D·2D·3D·1W phía trên khung cú A) không đồng thuận giảm.
            <i>"Sóng điều chỉnh đi ngang là sự tạm nghỉ của lực mua, không có sự tham gia của lực bán"</i> (b2 2:32:34).
            Trước C = 0 lệnh. Kiểu 1–2 lệnh/tháng.
        </div>
    </div>
    """, unsafe_allow_html=True)

    sa1, sa2 = st.columns([2, 3])
    with sa1:
        s2_bac = st.radio("Độ sâu sóng B", ["Bậc 1 (≤ 0.5)", "Bậc 1 + 2 (≤ 0.618)", "Mọi bậc còn sống"],
                          index=0, horizontal=True, key="s2_bac",
                          help="Bậc 1 = quán tính + hồi ≤ 50% → 'rất đẹp' (b8). 0.6–0.7 'đã rất yếu' (b10).")
    with sa2:
        s2_band = st.slider("Dải hạng volume", 0, 1500, (0, 500), 50, key="s2_band",
                            help="Sóng 2 cần cả coin lớn (NEAR, SAND…) nên mặc định KHÔNG né top.")

    sb1, sb2 = st.columns([1, 3])
    with sb1:
        s2_btn = st.button("🌊 Quét sóng 2", use_container_width=True, key="s2_scan_btn")
    with sb2:
        st.markdown('<div style="color:#8b949e;font-size:0.82rem;padding-top:10px;">⏱ 1000 nến 4H + 1000 nến ngày / con · ~2-4 phút · Cache 5 phút · Chỉ chạy khi bấm</div>', unsafe_allow_html=True)

    if s2_btn and (tp_mexc or tp_gate or tp_binance):
        scan_song2.clear()
        with st.spinner(f"🌊 Đang dò cú A · 4H·8H·12H·1D · hạng {s2_band[0]}–{s2_band[1]}..."):
            s_res, s_err = scan_song2(rank_start=s2_band[0], rank_end=s2_band[1],
                                      scan_mexc=tp_mexc, scan_gate=tp_gate, scan_binance=tp_binance,
                                      watchlist=tp_watchlist)
        st.session_state["s2_results"], st.session_state["s2_err"] = s_res, s_err
        st.session_state["s2_loaded"] = True

    if st.session_state.get("s2_loaded"):
        s_res = st.session_state.get("s2_results", [])
        s_err = st.session_state.get("s2_err")
        bac_max = 1 if s2_bac.startswith("Bậc 1 (") else (2 if s2_bac.startswith("Bậc 1 +") else 3)
        s_res = [r for r in s_res if r["bac"] <= bac_max]
        if s_err:
            st.error(f"Lỗi: {s_err}")
        elif not s_res:
            st.info("Không coin nào đạt luật sóng 2 ở bậc này. Nới bậc hoặc mở rộng dải hạng rồi quét lại.")
        else:
            n_c = sum(1 for r in s_res if r["loai"] == "C_ROI")
            m1, m2 = st.columns(2)
            m1.markdown(f'<div class="card"><div style="font-size:2rem;font-weight:700;color:#3fb950">{n_c}</div><div style="color:#8b949e;font-size:0.75rem;margin-top:4px;">🟢 C RỒI — xuống khung nhỏ tìm entry</div></div>', unsafe_allow_html=True)
            m2.markdown(f'<div class="card"><div style="font-size:2rem;font-weight:700;color:#d29922">{len(s_res) - n_c}</div><div style="color:#8b949e;font-size:0.75rem;margin-top:4px;">⏳ B ĐANG CHẠY — chờ C</div></div>', unsafe_allow_html=True)
            st.markdown('<div style="color:#8b949e;font-size:0.82rem;margin:10px 0;">xếp: C rồi lên trước · trong nhóm theo R:R tới đích (vị thế, b32) — không chấm điểm</div>', unsafe_allow_html=True)
            W2 = [0.8, 1.3, 0.6, 1.1, 0.9, 0.8, 1.4, 1.5, 1.6, 1.2]
            for col, h in zip(st.columns(W2), ["Sàn", "Coin", "Khung", "Cú A", "B hồi", "RSI B thấp nhất",
                                               "Trạng thái", "Vùng 0.5 → 0.618 · 0.7 = hết hiệu lực", "TP1 → đích · R:R", "Khung trên"]):
                col.markdown(f'<div style="color:#8b949e;font-size:0.72rem;text-transform:uppercase;padding-bottom:8px;">{h}</div>', unsafe_allow_html=True)
            for it in s_res[:150]:
                cols = st.columns(W2)
                ex = it["exchange"] + (f" · {it['san_kia']}" if it.get("san_kia") else "")
                cols[0].markdown(f'<div style="padding-top:8px;"><span class="badge {"badge-mexc" if it["exchange"] == "MEXC" else "badge-gate"}">{ex}</span></div>', unsafe_allow_html=True)
                cols[1].markdown(f'<div style="padding-top:8px;font-weight:600;color:#58a6ff;">{"📌 " if it["watched"] else ""}{it["symbol"]}<br><span style="color:#8b949e;font-weight:400;font-size:0.8rem;">{_fp(it["gia"])}</span></div>', unsafe_allow_html=True)
                cols[2].markdown(f'<div style="padding-top:8px;font-size:0.85rem;font-weight:600;">{it["tf"].upper()}</div>', unsafe_allow_html=True)
                cols[3].markdown(f'<div style="padding-top:8px;font-size:0.8rem;">+{it["a_pct"]}%<br><span style="color:#8b949e;">RSI đỉnh {it["rsi_dinh_a"]}</span></div>', unsafe_allow_html=True)
                _mb = {1: "#3fb950", 2: "#d29922", 3: "#f85149"}[it["bac"]]
                cols[4].markdown(f'<div style="padding-top:8px;font-size:0.8rem;color:{_mb};">{it["b_sau"]}%<br>bậc {it["bac"]}</div>', unsafe_allow_html=True)
                cols[5].markdown(f'<div style="padding-top:8px;font-size:0.8rem;{"color:#d29922;" if it["rsi_min_b"] < 52 else ""}">{it["rsi_min_b"]}</div>', unsafe_allow_html=True)
                _tt = (f'<span style="color:#3fb950;">🟢 C rồi {it["ngay_c"]}</span><br><span style="color:#8b949e;">vào ở khung nhỏ · cửa RSI</span>'
                       if it["loai"] == "C_ROI" else
                       f'<span style="color:#d29922;">⏳ B đang chạy</span><br><span style="color:#8b949e;">{it["nen_b"]} nến · chờ C</span>')
                cols[6].markdown(f'<div style="padding-top:8px;font-size:0.8rem;">{_tt}</div>', unsafe_allow_html=True)
                cols[7].markdown(f'<div style="padding-top:8px;font-size:0.8rem;">{_fp(it["f05"])} → {_fp(it["f618"])}<br><span style="color:#f85149;">0.7 hết hiệu lực {_fp(it["f70"])}</span></div>', unsafe_allow_html=True)
                _dich = f'{_fp(it["dich"])} · R:R {it["rr_dich"]}' if it["dich"] is not None else f'chưa có KC trên · R:R {it["rr1"]}'
                cols[8].markdown(f'<div style="padding-top:8px;font-size:0.8rem;">{_fp(it["a1"])} →<br>{_dich}</div>', unsafe_allow_html=True)
                cols[9].markdown(f'<div style="padding-top:8px;font-size:0.75rem;color:{"#3fb950" if it["ct"] == "KỲ VỌNG+" else "#d29922"};">{it["ct"]}<br><span style="color:#8b949e;">{it["ct_txt"]}</span></div>', unsafe_allow_html=True)
            st.markdown('<div class="warning">⚠️ Danh sách CANH, không phải lệnh. Trước C = 0 lệnh. C rồi: xuống khung nhỏ — cú A có quán tính nên cửa RSI là cửa chính (RSI khung cú A về dải EMA9–WMA45), giá về vùng 0.5–0.618 càng đẹp · SL = đáy cấu trúc khung vào (b8 1:22:52 — 29/11 fibo KHÔNG làm SL; 0.7 chỉ là ranh giới hết hiệu lực của cú A) · 1% tài khoản (phòng thủ 0.5%). Trước C mà RSI thủng 50 hoặc giá thủng đáy cấu trúc = loại. RSI B thấp nhất màu vàng = sát mốc 50.</div>', unsafe_allow_html=True)

    # ════════════════ ⚠️ TÍN HIỆU SỚM Ở ĐỈNH — KC TEST FAIL (Kevin CODE ĐI 12/10) ════════════════
    st.markdown("<br>", unsafe_allow_html=True)
    st.markdown("""
    <div style="background:#161b22;border:1px solid #f85149;border-radius:10px;padding:14px 18px;margin:8px 0 16px;">
        <div style="font-weight:600;color:#e6edf3;">⚠️ Tín hiệu sớm ở đỉnh — kháng cự bị test nhiều lần mà không phá</div>
        <div style="color:#8b949e;font-size:0.82rem;margin-top:4px;">
            Đọc <b>TẠI đỉnh</b>, không chờ RSI rớt: mỗi lần test = đỉnh một con sóng tăng · lần đầu RSI ≥ 80 mà các lần sau
            <i>"chớm vùng 70 thôi"</i> = <b>FAIL quán tính</b> (b4 0:46:04) · đỉnh thấp dần = mô hình suy yếu (b15 1:16:02) ·
            khung nhỏ đã sóng giảm = khung nhỏ kéo khung lớn vào chỉnh (b20 1:11:13).
            → <b>thoát long · không mua mới · canh bán khi khung nhỏ có ∩ đóng C</b>. Chỉ bày, không phải lệnh.
            Số mình đặt: hồi ≥ 80% đoạn rơi mới gọi là test lại · xét 150 nến gần nhất.
        </div>
    </div>
    """, unsafe_allow_html=True)
    da1, da2 = st.columns([1, 3])
    with da1:
        df_khung = st.radio("Khung đọc đỉnh", list(DF_KHUNG), index=0, horizontal=True, key="df_khung",
                            help="H4: đỉnh trên 4H, khung nhỏ H1 · D: đỉnh trên ngày, khung nhỏ H4")
    with da2:
        df_band = st.slider("Dải hạng volume", 0, 1500, (0, 500), 50, key="df_band")
    db1, db2 = st.columns([1, 3])
    with db1:
        df_btn = st.button("⚠️ Quét đỉnh", use_container_width=True, key="df_scan_btn")
    with db2:
        st.markdown('<div style="color:#8b949e;font-size:0.82rem;padding-top:10px;">⏱ 400 nến khung đỉnh + 1000 nến khung nhỏ / con · ~2-4 phút · Cache 5 phút · Chỉ chạy khi bấm</div>', unsafe_allow_html=True)

    if df_btn and (tp_mexc or tp_gate or tp_binance):
        scan_dinh_fail.clear()
        with st.spinner(f"⚠️ Đang dò đỉnh bị test · {df_khung} · hạng {df_band[0]}–{df_band[1]}..."):
            d_res, d_err = scan_dinh_fail(rank_start=df_band[0], rank_end=df_band[1], khung=df_khung,
                                          scan_mexc=tp_mexc, scan_gate=tp_gate, scan_binance=tp_binance,
                                          watchlist=tp_watchlist)
        st.session_state["df_results"], st.session_state["df_err"] = d_res, d_err
        st.session_state["df_loaded"] = True
        st.session_state["df_khung_da_quet"] = df_khung

    if st.session_state.get("df_loaded"):
        d_res = st.session_state.get("df_results", [])
        d_err = st.session_state.get("df_err")
        k_nho = DF_KHUNG[st.session_state.get("df_khung_da_quet", "H4")][2]
        if d_err:
            st.error(f"Lỗi: {d_err}")
        elif not d_res:
            st.info("Không coin nào có đỉnh bị test ≥ 2 lần mà chưa phá ở khung này.")
        else:
            n_f = sum(1 for r in d_res if r["fail"])
            n_fg = sum(1 for r in d_res if r["fail"] and r["nho_giam"])
            n_t = sum(1 for r in d_res if r["dang_test"])
            mm = st.columns(3)
            for col, (so, ten, mau) in zip(mm, [(n_fg, f"🔴 FAIL + {k_nho} ĐÃ SÓNG GIẢM", "#f85149"), (n_f, "🟠 FAIL QUÁN TÍNH", "#d29922"),
                                                (n_t, "⏳ ĐANG TEST — chưa kết luận", "#58a6ff")]):
                col.markdown(f'<div class="card"><div style="font-size:2rem;font-weight:700;color:{mau}">{so}</div><div style="color:#8b949e;font-size:0.75rem;margin-top:4px;">{ten}</div></div>', unsafe_allow_html=True)
            st.markdown(f'<div style="color:#8b949e;font-size:0.82rem;margin:10px 0;">{len(d_res)} coin có đỉnh bị test ≥ 2 lần chưa phá · xếp: FAIL + khung nhỏ giảm → FAIL → đỉnh thấp dần → còn lại · trong nhóm lần test gần nhất lên trước — không chấm điểm</div>', unsafe_allow_html=True)
            W3 = [0.8, 1.3, 1.1, 1.0, 2.0, 1.4, 0.9, 1.1, 0.9]
            for col, h in zip(st.columns(W3), ["Sàn", "Coin", "Đỉnh (KC)", "Số lần test", "Đỉnh · RSI từng lần",
                                               "Quán tính", "Đỉnh thấp dần", f"{k_nho} sóng giảm", "Cách đỉnh"]):
                col.markdown(f'<div style="color:#8b949e;font-size:0.72rem;text-transform:uppercase;padding-bottom:8px;">{h}</div>', unsafe_allow_html=True)
            for it in d_res[:150]:
                cols = st.columns(W3)
                ex = it["exchange"] + (f" · {it['san_kia']}" if it.get("san_kia") else "")
                cols[0].markdown(f'<div style="padding-top:8px;"><span class="badge {"badge-mexc" if it["exchange"] == "MEXC" else "badge-gate"}">{ex}</span></div>', unsafe_allow_html=True)
                cols[1].markdown(f'<div style="padding-top:8px;font-weight:600;color:#58a6ff;">{"📌 " if it["watched"] else ""}{it["symbol"]}<br><span style="color:#8b949e;font-weight:400;font-size:0.8rem;">{_fp(it["gia"])}</span></div>', unsafe_allow_html=True)
                cols[2].markdown(f'<div style="padding-top:8px;font-size:0.85rem;">{_fp(it["kc"])}</div>', unsafe_allow_html=True)
                _nho = f'<br><span style="color:#8b949e;">{k_nho}: {it["test_nho"]} lần</span>' if it["test_nho"] else ""
                cols[3].markdown(f'<div style="padding-top:8px;font-size:0.8rem;">{it["so_test"]} lần{_nho}<br><span style="color:#8b949e;">gần nhất {it["nen_tu_test"]} nến trước</span></div>', unsafe_allow_html=True)
                _ds = " → ".join(f'{_fp(g)} <span style="color:{"#3fb950" if (r_ or 0) >= 80 else "#d29922"};">({r_})</span>' for g, r_ in zip(it["gia_test"], it["rsi_test"]))
                cols[4].markdown(f'<div style="padding-top:8px;font-size:0.78rem;">{_ds}</div>', unsafe_allow_html=True)
                if it["dang_test"]:
                    _qt = '<span style="color:#58a6ff;">⏳ đang test</span><br><span style="color:#8b949e;">RSI chưa quay đầu</span>'
                elif it["fail"]:
                    _qt = '<span style="color:#f85149;">🔴 FAIL</span><br><span style="color:#8b949e;">không lên lại 80</span>'
                elif not it["co_qt"]:
                    _qt = '<span style="color:#8b949e;">lần đầu chưa tới 80</span><br><span style="color:#8b949e;">không có gì để fail</span>'
                else:
                    _qt = '<span style="color:#3fb950;">còn quán tính</span>'
                cols[5].markdown(f'<div style="padding-top:8px;font-size:0.8rem;">{_qt}</div>', unsafe_allow_html=True)
                cols[6].markdown(f'<div style="padding-top:8px;font-size:0.85rem;">{"✅" if it["thap_dan"] else "—"}</div>', unsafe_allow_html=True)
                cols[7].markdown(f'<div style="padding-top:8px;font-size:0.8rem;">{"✅" if it["nho_giam"] else "—"}<br><span style="color:#8b949e;">RSI {it["rsi_nho"]}</span></div>', unsafe_allow_html=True)
                cols[8].markdown(f'<div style="padding-top:8px;font-size:0.8rem;">{it["cach"]}%</div>', unsafe_allow_html=True)
            st.markdown('<div class="warning">⚠️ Chỉ bày, không phải lệnh. 🔴 FAIL ở đỉnh = thoát long và không mua mới tại đó. Muốn BÁN vẫn phải có mô hình ∩ ở khung nhỏ đóng C (quy luật 1) · SL trên đỉnh KC · 0.5–1% tài khoản. RSI các lần test vẫn ≥ 80 (còn quán tính) thì đỉnh có thể bị phá — đừng bán ngược quán tính (né 4, b13).</div>', unsafe_allow_html=True)

st.markdown('<br><div style="text-align:center;color:#484f58;font-size:0.78rem;padding:16px 0;">💎 Gem Hunter · CoinGecko + CoinMarketCap + MEXC + Gate.io · Research only</div>', unsafe_allow_html=True)

# ════════════════ 🚀 TOP 100 BINANCE — máy BÀY, không dự báo (13/12) ════════════════
with tab6:
    st.markdown("""
    <div style="background:#161b22;border:1px solid #f0b90b;border-radius:10px;padding:14px 18px;margin-bottom:16px;">
        <div style="font-weight:600;color:#e6edf3;">🚀 Top 100 Binance — coin nào đang CÓ MÔ HÌNH K23</div>
        <div style="color:#8b949e;font-size:0.82rem;margin-top:4px;">
            100 coin thanh khoản nhất Binance · quét 4 khung mô hình <b>M30 · H1 · H2 · H4</b> bằng đúng cổng <code>cong_vao()</code> của bot ·
            kèm <b>pha khung trên H8 · 1D</b> (b5.1 0:45:14: sóng khung nhỏ chạy được phải có khung lớn lân cận CHO PHÉP + khung nhỏ hơn ỦNG HỘ — máy chỉ BÀY).
            Máy <b>LIỆT KÊ sự kiện đo được</b> — KHÔNG dự báo "sắp pump" (không dự đoán — phản ứng với cái nhìn thấy — b7 0:01:45; cấm chấm điểm, 22/09). Xếp theo trạng thái, không Score.
        </div>
    </div>
    """, unsafe_allow_html=True)
    t6_btn = st.button("🚀 Quét Top 100", use_container_width=True, key="t6_scan_btn")
    if "t6_loaded" not in st.session_state:
        st.info("Bấm **Quét Top 100** — 100 coin × 6 lượt nến mỗi coin (M30·H1·H2·H4 + H8·1D), chạy ~2–4 phút. Chỉ chạy khi bấm.")
    if t6_btn:
        scan_top100.clear()
        with st.spinner("🚀 Đang quét Top 100 Binance · M30·H1·H2·H4 + pha H8·1D..."):
            t_res, t_err, t_so = scan_top100()
        st.session_state["t6_results"], st.session_state["t6_err"], st.session_state["t6_so"] = t_res, t_err, t_so
        st.session_state["t6_loaded"] = True
    if st.session_state.get("t6_loaded"):
        t_res = st.session_state.get("t6_results", [])
        t_err = st.session_state.get("t6_err")
        t_so = st.session_state.get("t6_so", 0)
        if t_err:
            st.error(f"Lỗi: {t_err}")
        elif not t_res:
            st.info(f"Không coin nào trong {t_so} coin Top 100 có mô hình K23 ở 4 khung vừa quét. Máy không có gì để bày — không phải lỗi.")
        else:
            dem = {k: sum(1 for r in t_res if r["ky"] == k) for k in ("🟢", "⏳", "🔵")}
            dem["❌"] = sum(1 for r in t_res if r["ky"] in ("❌", "⛔"))
            mm = st.columns(5)
            for col, (k, ten, mau) in zip(mm, [("🟢", "TRONG VÙNG VÀO", "#3fb950"), ("⏳", "CHỜ VỀ VÙNG", "#d29922"),
                                               ("🔵", "SÓNG MỚI", "#58a6ff"), ("❌", "HỎNG", "#f85149"),
                                               ("—", "KHÔNG MÔ HÌNH", "#8b949e")]):
                _so = dem.get(k, 0) if k != "—" else t_so - len(t_res)
                col.markdown(f'<div class="card"><div style="font-size:2rem;font-weight:700;color:{mau}">{_so}</div><div style="color:#8b949e;font-size:0.75rem;margin-top:4px;">{k} {ten}</div></div>', unsafe_allow_html=True)
            st.markdown(f'<div style="color:#8b949e;font-size:0.82rem;margin:10px 0;">{len(t_res)}/{t_so} coin Top 100 có mô hình · xếp: 🟢 → ⏳ → 🔵 → ❌ · trong nhóm giữ thứ hạng volume — KHÔNG phải điểm</div>', unsafe_allow_html=True)
            WT = [1.0, 0.9, 2.2, 3.2, 1.3, 2.0]
            for col, h in zip(st.columns(WT), ["Coin", "Giá", "Khung có mô hình", "Bot nói (khung tốt nhất)", "Khung trên", "Tất cả khung"]):
                col.markdown(f'<div style="color:#8b949e;font-size:0.72rem;text-transform:uppercase;padding-bottom:8px;">{h}</div>', unsafe_allow_html=True)
            for it in t_res[:150]:
                cols = st.columns(WT)
                cols[0].markdown(f'<div style="padding-top:8px;font-weight:600;color:#f0b90b;">{it["symbol"].replace("USDT", "")}</div>', unsafe_allow_html=True)
                cols[1].markdown(f'<div style="padding-top:8px;font-size:0.85rem;">{_fp(it["gia"])}</div>', unsafe_allow_html=True)
                _mpha = {"▲": "#3fb950", "▼": "#f85149", "–": "#8b949e"}
                _kh = "<br>".join(
                    f'<span style="font-weight:600;color:#58a6ff;">{h["khung"]}</span> '
                    f'<span style="color:{_mpha.get(h["pha"], "#8b949e")};">{h["pha"]}</span> '
                    f'RSI {h["rsi"]}<br><span style="color:#8b949e;">X{h["x"]} · Y{h["y"]}</span>'
                    for h in it["hang"])
                cols[2].markdown(f'<div style="padding-top:8px;font-size:0.75rem;">{_kh}</div>', unsafe_allow_html=True)
                _best = min(it["hang"], key=lambda h: h["thu_tu"])
                cols[3].markdown(f'<div style="padding-top:8px;font-size:0.72rem;color:{_best["mau"]};">{_best["ly_do"]}</div>', unsafe_allow_html=True)
                _pt = it.get("pha_tren", "")
                _pt_mau = "#3fb950" if ("▲" in _pt and "▼" not in _pt) else ("#f85149" if ("▼" in _pt and "▲" not in _pt) else "#d29922")
                cols[4].markdown(f'<div style="padding-top:8px;font-size:0.85rem;color:{_pt_mau};">{_pt}</div>', unsafe_allow_html=True)
                _all = " ".join(f'{h["khung"]}{h["ky"]}' for h in it["hang"])
                cols[5].markdown(f'<div style="padding-top:8px;font-size:0.78rem;color:#8b949e;">{_all}</div>', unsafe_allow_html=True)
            st.markdown('<div class="warning">⚠️ Máy BÀY sự kiện, KHÔNG dự báo: "có mô hình" ≠ "sắp pump" (b7 0:01:45: không dự đoán — phản ứng với cái nhìn thấy · b8 0:33:35 "có mô hình thì vào, không có mô hình thì thôi"). 🟢 = đủ điều kiện vùng vào; cú A có quán tính thì cửa RSI (retest hai MA) là cửa chính. Hướng + đích ở khung CÓ MÔ HÌNH; vào lệnh ở khung nhỏ; SL đáy cấu trúc khung vào; 1% tài khoản. Kevin tự quyết.</div>', unsafe_allow_html=True)
