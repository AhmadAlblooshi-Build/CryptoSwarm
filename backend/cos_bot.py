"""
Candle Opening Strategy Bot
Trades BTC every 3-minute candle using order flow analysis.

Strategy:
1. Wait for new candle to open
2. Read order flow for 60-75 seconds
3. If clear direction detected -> enter trade
4. Exit at TP (0.22%), SL (0.13%), or 90-second time exit
5. Immediately prepare for next candle

Runs 96 candles per day. Skips ~15-20% with unclear signals.
~76-81 actual trades per day.

This bot is completely independent from the main swarm.
Different logic. Different speed. Same database and dashboard.
"""

import time
import threading
from datetime import datetime, timedelta
import json


class COSBot:
    def __init__(self, config, db, client, paper_engine, ws_manager):
        self.config = config
        self.db = db
        self.client = client
        self.paper_engine = paper_engine
        self.ws_manager = ws_manager

        self.pair = 'BTCUSDT'
        self.running = False
        self.current_trade_id = None
        self.candle_start_time = None
        self.candle_number = 0

        # COS specific config
        self.TAKE_PROFIT_PCT = 0.0022      # 0.22%
        self.STOP_LOSS_PCT = 0.0013        # 0.13%
        self.TIME_EXIT_SECONDS = 120       # 2 minutes max hold
        self.ENTRY_WINDOW_START = 55       # Enter between 55-75 seconds
        self.ENTRY_WINDOW_END = 75
        self.ORDER_FLOW_THRESHOLD = 0.62   # 62% buy/sell dominance to trade
        self.SKIP_THRESHOLD = 0.55         # Below 55% = skip candle
        self.CAPITAL = 500.0               # COS dedicated capital (separate from swarm)
        self.POSITION_SIZE_PCT = 0.15      # 15% of COS capital per trade

        # Performance tracking
        self.trades_today = 0
        self.wins_today = 0
        self.losses_today = 0
        self.pnl_today = 0.0
        self.consecutive_losses = 0
        self.daily_loss_limit = self.CAPITAL * 0.05  # 5% daily loss limit

        # Order flow reader
        from agents.cos_orderflow import COSOrderFlowReader
        self.flow_reader = COSOrderFlowReader(client, self.pair)

        # Time of day quality scores
        # Higher = better trading conditions
        self.TIME_QUALITY = {
            0: 0.6,   # 00:00 UTC - Asian pre-market
            1: 0.5,
            2: 0.4,   # Dead hours
            3: 0.4,
            4: 0.4,
            5: 0.5,
            6: 0.6,
            7: 0.7,
            8: 0.8,
            9: 0.9,   # European open
            10: 1.0,  # Peak European
            11: 1.0,
            12: 0.9,
            13: 1.0,  # US pre-market
            14: 1.0,  # US open - best time
            15: 1.0,
            16: 0.9,
            17: 0.8,
            18: 0.8,
            19: 0.8,
            20: 0.9,  # US evening
            21: 0.9,
            22: 0.8,
            23: 0.7,
        }

        print(f"[COS] Bot initialized | Pair: {self.pair} | Capital: ${self.CAPITAL}")

    def start(self):
        """Start the COS bot"""
        self.running = True
        self.flow_reader.start()

        # Start main loop in background thread
        thread = threading.Thread(target=self._main_loop, daemon=True)
        thread.start()
        print(f"[COS] Bot started - trading every 3-minute candle")

    def stop(self):
        """Stop the COS bot"""
        self.running = False
        self.flow_reader.stop()
        print(f"[COS] Bot stopped")

    def _get_candle_start_time(self) -> int:
        """Get the timestamp of the current 3-minute candle open in milliseconds"""
        now_ms = int(time.time() * 1000)
        candle_duration_ms = 3 * 60 * 1000  # 3 minutes in ms
        candle_start = (now_ms // candle_duration_ms) * candle_duration_ms
        return candle_start

    def _seconds_into_candle(self) -> float:
        """How many seconds into the current 3-minute candle"""
        now_ms = int(time.time() * 1000)
        candle_start = self._get_candle_start_time()
        return (now_ms - candle_start) / 1000.0

    def _seconds_until_next_candle(self) -> float:
        """Seconds until next 3-minute candle opens"""
        seconds_in = self._seconds_into_candle()
        return 180.0 - seconds_in

    def _get_current_price(self) -> float:
        """Get current BTC price"""
        try:
            ticker = self.client.get_symbol_ticker(symbol=self.pair)
            return float(ticker['price'])
        except:
            return 0.0

    def _get_previous_candle(self) -> dict:
        """Get the previous completed 3-minute candle"""
        try:
            klines = self.client.get_klines(symbol=self.pair, interval='3m', limit=2)
            prev = klines[0]
            return {
                'open': float(prev[1]),
                'high': float(prev[2]),
                'low': float(prev[3]),
                'close': float(prev[4]),
                'volume': float(prev[5]),
                'body_pct': abs(float(prev[4]) - float(prev[1])) / (float(prev[2]) - float(prev[3]) + 0.0001),
                'is_green': float(prev[4]) > float(prev[1]),
                'gap': (float(prev[4]) - float(prev[1])) / float(prev[1])
            }
        except:
            return {}

    def _get_htf_trend(self) -> str:
        """Get 15-minute trend direction"""
        try:
            klines = self.client.get_klines(symbol=self.pair, interval='15m', limit=10)
            closes = [float(k[4]) for k in klines]
            ema5 = sum(closes[-5:]) / 5
            ema10 = sum(closes) / 10
            current = closes[-1]

            if current > ema5 and ema5 > ema10:
                return "BULLISH"
            elif current < ema5 and ema5 < ema10:
                return "BEARISH"
            else:
                return "NEUTRAL"
        except:
            return "NEUTRAL"

    def _get_gap_direction(self, prev_candle: dict) -> str:
        """
        Check if current candle opened with a gap vs previous close.
        Gap up = bullish pressure. Gap down = bearish pressure.
        """
        try:
            current_price = self._get_current_price()
            prev_close = prev_candle.get('close', current_price)
            gap_pct = (current_price - prev_close) / prev_close

            if gap_pct > 0.0003:    # Gap up > 0.03%
                return "UP"
            elif gap_pct < -0.0003:  # Gap down > 0.03%
                return "DOWN"
            else:
                return "FLAT"
        except:
            return "FLAT"

    def _analyze_candle_opening(self, candle_start_ms: int) -> dict:
        """
        Core analysis: read all layers at 60-75 seconds into candle.
        Returns trade decision and confidence.
        """
        # Layer 1: Order flow (most important)
        flow = self.flow_reader.get_flow_since(candle_start_ms)
        buy_ratio = flow.get('buy_ratio', 0.5)
        large_buys = flow.get('large_buys', 0)
        large_sells = flow.get('large_sells', 0)
        trade_count = flow.get('trade_count', 0)

        # Layer 2: Previous candle context
        prev_candle = self._get_previous_candle()
        prev_is_green = prev_candle.get('is_green', True)
        prev_body_pct = prev_candle.get('body_pct', 0.5)

        # Layer 3: Gap direction
        gap = self._get_gap_direction(prev_candle)

        # Layer 4: HTF trend
        htf_trend = self._get_htf_trend()

        # Layer 5: Time of day quality
        current_hour = datetime.utcnow().hour
        time_quality = self.TIME_QUALITY.get(current_hour, 0.7)

        # Layer 6: Volume confirmation
        volume_confirmed = trade_count >= 50  # Need at least 50 trades in 60s for signal

        # ================================================================
        # Decision Logic
        # ================================================================
        bullish_signals = 0
        bearish_signals = 0
        total_signals = 0

        # Order flow (weight: 3 points)
        if buy_ratio >= self.ORDER_FLOW_THRESHOLD:
            bullish_signals += 3
        elif buy_ratio <= (1 - self.ORDER_FLOW_THRESHOLD):
            bearish_signals += 3
        total_signals += 3

        # Whale activity (weight: 2 points)
        if large_buys > large_sells * 1.5:
            bullish_signals += 2
        elif large_sells > large_buys * 1.5:
            bearish_signals += 2
        total_signals += 2

        # Previous candle momentum (weight: 1 point)
        if prev_is_green and prev_body_pct > 0.6:
            bullish_signals += 1
        elif not prev_is_green and prev_body_pct > 0.6:
            bearish_signals += 1
        total_signals += 1

        # Gap direction (weight: 1 point)
        if gap == "UP":
            bullish_signals += 1
        elif gap == "DOWN":
            bearish_signals += 1
        total_signals += 1

        # HTF trend alignment (weight: 1 point)
        if htf_trend == "BULLISH":
            bullish_signals += 1
        elif htf_trend == "BEARISH":
            bearish_signals += 1
        total_signals += 1

        # Calculate confidence
        if bullish_signals > bearish_signals:
            direction = "LONG"
            raw_confidence = bullish_signals / total_signals
        elif bearish_signals > bullish_signals:
            direction = "SHORT"
            raw_confidence = bearish_signals / total_signals
        else:
            direction = "SKIP"
            raw_confidence = 0.5

        # Apply time quality modifier
        adjusted_confidence = raw_confidence * time_quality

        # Volume must be confirmed
        if not volume_confirmed:
            adjusted_confidence *= 0.7

        # Final decision
        if adjusted_confidence >= self.ORDER_FLOW_THRESHOLD and direction != "SKIP":
            decision = direction
        elif adjusted_confidence >= self.SKIP_THRESHOLD and direction != "SKIP":
            decision = direction  # Trade but with smaller size
        else:
            decision = "SKIP"

        return {
            "decision": decision,
            "confidence": round(adjusted_confidence, 4),
            "buy_ratio": buy_ratio,
            "large_buys": large_buys,
            "large_sells": large_sells,
            "trade_count": trade_count,
            "htf_trend": htf_trend,
            "gap": gap,
            "prev_is_green": prev_is_green,
            "time_quality": time_quality,
            "bullish_signals": bullish_signals,
            "bearish_signals": bearish_signals,
            "volume_confirmed": volume_confirmed,
        }

    def _execute_trade(self, direction: str, confidence: float, analysis: dict):
        """Open a COS paper trade"""
        try:
            current_price = self._get_current_price()
            if current_price == 0:
                return None

            # Position size - reduce if lower confidence
            if confidence >= 0.70:
                size_pct = self.POSITION_SIZE_PCT
            elif confidence >= 0.62:
                size_pct = self.POSITION_SIZE_PCT * 0.75
            else:
                size_pct = self.POSITION_SIZE_PCT * 0.50

            size_usd = round(self.CAPITAL * size_pct, 2)

            # SL and TP
            if direction == 'LONG':
                sl = current_price * (1 - self.STOP_LOSS_PCT)
                tp = current_price * (1 + self.TAKE_PROFIT_PCT)
            else:
                sl = current_price * (1 + self.STOP_LOSS_PCT)
                tp = current_price * (1 - self.TAKE_PROFIT_PCT)

            # Apply slippage simulation
            entry_price = current_price * 1.0001 if direction == 'LONG' else current_price * 0.9999

            # Save to database with COS marker
            trade_id = self.db.open_trade(
                bot_pair=f"COS_{self.pair}",
                mode='PAPER',
                direction=direction,
                entry_price=round(entry_price, 2),
                quantity=round(size_usd / entry_price, 8),
                position_size_usd=size_usd,
                stop_loss=round(sl, 2),
                take_profit=round(tp, 2),
                confidence=int(confidence * 100),
                status='OPEN'
            )

            self.current_trade_id = trade_id
            self.trades_today += 1

            # Broadcast to dashboard
            self.ws_manager.broadcast_sync({
                "type": "cos_trade_opened",
                "data": {
                    "trade_id": trade_id,
                    "direction": direction,
                    "entry_price": entry_price,
                    "size_usd": size_usd,
                    "stop_loss": sl,
                    "take_profit": tp,
                    "confidence": confidence,
                    "analysis": analysis,
                    "candle_number": self.candle_number,
                    "timestamp": datetime.now().isoformat()
                }
            })

            print(f"[COS] #{self.candle_number} {direction} @ ${entry_price:.2f} | Size: ${size_usd} | Conf: {confidence:.2%} | {analysis['buy_ratio']:.2%} buy ratio")
            return trade_id

        except Exception as e:
            print(f"[COS] Trade execution error: {e}")
            return None

    def _monitor_trade(self, trade_id: int, open_time: float):
        """Monitor open trade for SL, TP, or time exit"""
        try:
            trade = self.db.get_trade_by_id(trade_id)
            if not trade:
                return

            direction = trade['direction']
            sl = trade['stop_loss']
            tp = trade['take_profit']
            entry = trade['entry_price']
            size = trade['position_size_usd']

            while self.running and self.current_trade_id == trade_id:
                current_price = self._get_current_price()
                elapsed = time.time() - open_time

                # Check time exit
                if elapsed >= self.TIME_EXIT_SECONDS:
                    self._close_trade(trade_id, current_price, 'TIME_EXIT', entry, size, direction)
                    break

                # Check SL and TP
                if direction == 'LONG':
                    if current_price <= sl:
                        self._close_trade(trade_id, current_price, 'SL_HIT', entry, size, direction)
                        break
                    elif current_price >= tp:
                        self._close_trade(trade_id, current_price, 'TP_HIT', entry, size, direction)
                        break
                elif direction == 'SHORT':
                    if current_price >= sl:
                        self._close_trade(trade_id, current_price, 'SL_HIT', entry, size, direction)
                        break
                    elif current_price <= tp:
                        self._close_trade(trade_id, current_price, 'TP_HIT', entry, size, direction)
                        break

                time.sleep(1)  # Check every second

        except Exception as e:
            print(f"[COS] Monitor error: {e}")

    def _close_trade(self, trade_id: int, exit_price: float, reason: str,
                     entry_price: float, size_usd: float, direction: str):
        """Close a COS trade and update P&L"""
        try:
            if direction == 'LONG':
                pnl_pct = (exit_price - entry_price) / entry_price
            else:
                pnl_pct = (entry_price - exit_price) / entry_price

            # Deduct fees (0.2% round trip)
            pnl_pct -= 0.002
            pnl_usd = round(size_usd * pnl_pct, 2)
            pnl_pct_display = round(pnl_pct * 100, 3)

            # Update database
            self.db.close_trade(trade_id, exit_price, pnl_usd, pnl_pct_display, reason)

            # Update COS capital
            self.CAPITAL += pnl_usd

            # Update daily stats
            self.pnl_today += pnl_usd
            if pnl_usd > 0:
                self.wins_today += 1
                self.consecutive_losses = 0
            else:
                self.losses_today += 1
                self.consecutive_losses += 1

            win_rate = self.wins_today / max(self.trades_today, 1)

            result_icon = "WIN" if pnl_usd > 0 else "LOSS"
            print(f"[COS] {reason} @ ${exit_price:.2f} | PnL: ${pnl_usd:.2f} ({pnl_pct_display}%) {result_icon} | WR: {win_rate:.1%} | Capital: ${self.CAPITAL:.2f}")

            self.current_trade_id = None

            # Broadcast to dashboard
            self.ws_manager.broadcast_sync({
                "type": "cos_trade_closed",
                "data": {
                    "trade_id": trade_id,
                    "exit_price": exit_price,
                    "pnl_usd": pnl_usd,
                    "pnl_pct": pnl_pct_display,
                    "reason": reason,
                    "wins_today": self.wins_today,
                    "losses_today": self.losses_today,
                    "win_rate": win_rate,
                    "pnl_today": self.pnl_today,
                    "capital": self.CAPITAL,
                    "timestamp": datetime.now().isoformat()
                }
            })

        except Exception as e:
            print(f"[COS] Close trade error: {e}")
        finally:
            self.current_trade_id = None

    def _check_daily_limits(self) -> bool:
        """Check if daily loss limits are hit"""
        if self.pnl_today < -self.daily_loss_limit:
            print(f"[COS] Daily loss limit hit (${self.pnl_today:.2f}). Stopping for today.")
            return False
        if self.consecutive_losses >= 10:
            print(f"[COS] 10 consecutive losses. Stopping for today.")
            return False
        return True

    def _reset_daily_stats(self):
        """Reset daily stats at midnight"""
        self.trades_today = 0
        self.wins_today = 0
        self.losses_today = 0
        self.pnl_today = 0.0
        self.consecutive_losses = 0
        self.daily_loss_limit = self.CAPITAL * 0.05
        print(f"[COS] Daily stats reset. New daily loss limit: ${self.daily_loss_limit:.2f}")

    def _main_loop(self):
        """Main COS loop - runs forever, one iteration per candle"""
        last_date = datetime.utcnow().date()
        print(f"[COS] Main loop started")

        while self.running:
            try:
                # Reset daily stats at midnight UTC
                current_date = datetime.utcnow().date()
                if current_date != last_date:
                    self._reset_daily_stats()
                    last_date = current_date

                # Check daily limits
                if not self._check_daily_limits():
                    # Wait until next day
                    time.sleep(300)
                    continue

                # If we have an open trade - wait for it to close
                if self.current_trade_id is not None:
                    time.sleep(1)
                    continue

                # Get seconds into current candle
                seconds_in = self._seconds_into_candle()
                candle_start_ms = self._get_candle_start_time()

                # Wait for entry window (55-75 seconds into candle)
                if seconds_in < self.ENTRY_WINDOW_START:
                    # Wait until entry window
                    wait_time = self.ENTRY_WINDOW_START - seconds_in
                    time.sleep(max(0.5, wait_time - 1))
                    continue

                elif seconds_in > self.ENTRY_WINDOW_END:
                    # Missed the entry window - wait for next candle
                    wait_time = self._seconds_until_next_candle() + 1
                    time.sleep(max(1, wait_time))
                    continue

                else:
                    # We're in the entry window (55-75 seconds)
                    self.candle_number += 1

                    # Analyze candle opening
                    analysis = self._analyze_candle_opening(candle_start_ms)
                    decision = analysis['decision']

                    if decision in ['LONG', 'SHORT']:
                        # Execute trade
                        trade_id = self._execute_trade(
                            decision,
                            analysis['confidence'],
                            analysis
                        )

                        if trade_id:
                            # Monitor in separate thread so we can catch next candle
                            open_time = time.time()
                            monitor_thread = threading.Thread(
                                target=self._monitor_trade,
                                args=(trade_id, open_time),
                                daemon=True
                            )
                            monitor_thread.start()
                    else:
                        print(f"[COS] #{self.candle_number} SKIP | Conf: {analysis['confidence']:.2%} | Buy ratio: {analysis['buy_ratio']:.2%}")

                        # Broadcast skip to dashboard
                        self.ws_manager.broadcast_sync({
                            "type": "cos_candle_skip",
                            "data": {
                                "candle_number": self.candle_number,
                                "reason": "LOW_CONFIDENCE",
                                "buy_ratio": analysis['buy_ratio'],
                                "confidence": analysis['confidence'],
                                "timestamp": datetime.now().isoformat()
                            }
                        })

                    # Wait for next candle
                    wait_time = self._seconds_until_next_candle() + 1
                    time.sleep(max(1, wait_time))

            except Exception as e:
                print(f"[COS] Main loop error: {e}")
                time.sleep(10)

    def get_status(self) -> dict:
        """Return current COS status for dashboard"""
        win_rate = self.wins_today / max(self.trades_today, 1)
        seconds_in = self._seconds_into_candle()
        seconds_until_next = self._seconds_until_next_candle()

        return {
            "running": self.running,
            "pair": self.pair,
            "capital": round(self.CAPITAL, 2),
            "pnl_today": round(self.pnl_today, 2),
            "trades_today": self.trades_today,
            "wins_today": self.wins_today,
            "losses_today": self.losses_today,
            "win_rate": round(win_rate, 4),
            "consecutive_losses": self.consecutive_losses,
            "current_trade_id": self.current_trade_id,
            "candle_number": self.candle_number,
            "seconds_into_candle": round(seconds_in, 1),
            "seconds_until_next_candle": round(seconds_until_next, 1),
            "in_entry_window": self.ENTRY_WINDOW_START <= seconds_in <= self.ENTRY_WINDOW_END,
        }
