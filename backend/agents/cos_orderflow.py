"""
COS Order Flow Reader
Reads real-time executed trades from Binance for the first 60 seconds of each candle.
This is the core signal for the Candle Opening Strategy.

Uses Binance recent trades endpoint — fetches last 500 trades every 5 seconds.
Aggregates buy vs sell volume to determine institutional direction.
"""

import time
import threading
from collections import deque
from datetime import datetime


class COSOrderFlowReader:
    def __init__(self, client, pair: str = 'BTCUSDT'):
        self.client = client
        self.pair = pair
        self.trade_buffer = deque(maxlen=5000)  # Rolling buffer of recent trades
        self.running = False
        self._lock = threading.Lock()

    def start(self):
        """Start background thread that continuously fetches recent trades"""
        self.running = True
        thread = threading.Thread(target=self._fetch_loop, daemon=True)
        thread.start()
        print(f"[COS] Order flow reader started for {self.pair}")

    def stop(self):
        self.running = False

    def _fetch_loop(self):
        """Fetch recent trades every 5 seconds"""
        last_trade_id = None
        while self.running:
            try:
                trades = self.client.get_recent_trades(symbol=self.pair, limit=500)
                with self._lock:
                    for trade in trades:
                        trade_id = trade['id']
                        if last_trade_id is None or trade_id > last_trade_id:
                            self.trade_buffer.append({
                                'id': trade_id,
                                'price': float(trade['price']),
                                'qty': float(trade['qty']),
                                'is_buyer_maker': trade['isBuyerMaker'],
                                'time': trade['time']
                            })
                    if trades:
                        last_trade_id = max(t['id'] for t in trades)
                time.sleep(5)
            except Exception as e:
                print(f"[COS] Order flow fetch error: {e}")
                time.sleep(10)

    def get_flow_since(self, since_timestamp_ms: int) -> dict:
        """
        Get buy/sell flow since a specific timestamp.
        Used to analyze first 30, 60, 75 seconds of a candle.
        """
        with self._lock:
            relevant = [
                t for t in self.trade_buffer
                if t['time'] >= since_timestamp_ms
            ]

        if not relevant:
            return {
                'buy_volume': 0,
                'sell_volume': 0,
                'buy_ratio': 0.5,
                'trade_count': 0,
                'large_buys': 0,
                'large_sells': 0,
                'avg_trade_size': 0
            }

        buy_volume = sum(t['qty'] for t in relevant if not t['is_buyer_maker'])
        sell_volume = sum(t['qty'] for t in relevant if t['is_buyer_maker'])
        total_volume = buy_volume + sell_volume

        avg_size = total_volume / len(relevant) if relevant else 0
        large_buys = sum(1 for t in relevant if not t['is_buyer_maker'] and t['qty'] > avg_size * 3)
        large_sells = sum(1 for t in relevant if t['is_buyer_maker'] and t['qty'] > avg_size * 3)

        return {
            'buy_volume': round(buy_volume, 6),
            'sell_volume': round(sell_volume, 6),
            'buy_ratio': round(buy_volume / (total_volume + 0.0001), 4),
            'trade_count': len(relevant),
            'large_buys': large_buys,
            'large_sells': large_sells,
            'avg_trade_size': round(avg_size, 6)
        }
