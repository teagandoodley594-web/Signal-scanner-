
import asyncio, os
from metaapi_cloud_sdk import MetaApi
from supabase import create_client

METAAPI_TOKEN = os.environ.get("METAAPI_TOKEN")
ACCOUNT_ID = os.environ.get("ACCOUNT_ID")
SUPABASE_URL = os.environ.get("SUPABASE_URL")
SUPABASE_KEY = os.environ.get("SUPABASE_KEY")

PAIRS = ["EURUSD", "GBPUSD", "XAUUSD", "US30", "USDZAR", "NAS100"]

supabase = create_client(SUPABASE_URL, SUPABASE_KEY)
api = MetaApi(METAAPI_TOKEN)

def ema(prices, period):
    k = 2 / (period + 1)
    e = prices[0]
    for p in prices[1:]:
        e = p * k + e * (1 - k)
    return e

def rsi(prices, period=14):
    gains, losses = [], []
    for i in range(1, len(prices)):
        diff = prices[i] - prices[i-1]
        gains.append(max(diff, 0))
        losses.append(max(-diff, 0))
    avg_gain = sum(gains[-period:]) / period
    avg_loss = sum(losses[-period:]) / period
    if avg_loss == 0: return 100
    rs = avg_gain / avg_loss
    return 100 - (100 / (1 + rs))

async def scan_pair(connection, pair):
    h1 = await connection.get_historical_candles(pair, "1h", None, 100)
    m5 = await connection.get_historical_candles(pair, "5m", None, 100)
    h1_close = [c['close'] for c in h1]
    m5_close = [c['close'] for c in m5]
    ema50 = ema(h1_close, 50)
    ema200 = ema(h1_close, 200)
    current_rsi = rsi(m5_close)
    last = m5[-1]

    signal = None
    if h1_close[-1] > ema50 > ema200 and current_rsi < 40 and last['close'] > last['open']:
        signal = "BUY"
    elif h1_close[-1] < ema50 < ema200 and current_rsi > 60 and last['close'] < last['open']:
        signal = "SELL"

    if signal:
        entry = last['close']
        if pair == "XAUUSD": risk = 2.0
        elif pair in ["US30", "NAS100"]: risk = 40
        else: risk = 0.0020

        if signal == "BUY":
            sl, tp1, tp2 = entry - risk, entry + (risk*2), entry + (risk*3)
        else:
            sl, tp1, tp2 = entry + risk, entry - (risk*2), entry - (risk*3)

        print(f"SIGNAL: {pair} {signal} @ {entry}")
        supabase.table("signals").insert({
            "pair": pair, "direction": signal, "entry": entry,
            "sl": sl, "tp1": tp1, "tp2": tp2, "strength": 82,
            "reason": f"H1 Trend + Zone + M5 Rejection | RSI {round(current_rsi)}",
            "timeframe": "M5", "status": "ACTIVE"
        }).execute()

async def main():
    account = await api.metatrader_account_api.get_account(ACCOUNT_ID)
    connection = account.get_streaming_connection()
    await connection.connect()
    await connection.wait_synchronized()
    print("Connected!")
    while True:
        for pair in PAIRS:
            try: await scan_pair(connection, pair)
            except Exception as e: print(f"{pair} error: {e}")
        print("Scan done, waiting 60s...")
        await asyncio.sleep(60)

asyncio.run(main())
