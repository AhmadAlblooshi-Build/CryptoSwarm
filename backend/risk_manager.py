"""
Risk Management Layer
EVERY trade must pass through this before execution.
If any check fails, trade is REJECTED. No exceptions.

Checks in order:
1. Daily loss limit: if today's P&L < -(capital * MAX_DAILY_LOSS_PCT) → REJECT all new trades
2. Drawdown limit: if (peak_capital - current_capital) / peak_capital > MAX_DRAWDOWN_PCT → STOP EVERYTHING
3. Position sizing: calculate position size based on capital, never exceed MAX_POSITION_SIZE_PCT
4. Minimum confidence: reject if confidence < MIN_SIGNAL_CONFIDENCE
5. Existing position: don't open a trade if already in a position for this pair
6. Volatility check: if ATR > 3% of price → market too volatile → HOLD (wait for stability)
7. Time filter: avoid trading in the 5 minutes before and after major economic events (optional, implement later)

Position sizing formula:
  risk_per_trade = current_capital * 0.01  (risk 1% per trade)
  distance_to_stop = entry_price * STOP_LOSS_PCT
  position_size_usd = risk_per_trade / distance_to_stop * entry_price
  position_size_usd = min(position_size_usd, current_capital * MAX_POSITION_SIZE_PCT)

Returns:
{
    "approved": bool,
    "position_size_usd": float,
    "stop_loss_price": float,
    "take_profit_price": float,
    "rejection_reason": str | None
}
"""

import logging
from typing import Dict, Optional
import pandas as pd

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class RiskManager:
    def __init__(self, config, db):
        self.config = config
        self.db = db

    def check_trade(self, decision: dict, pair: str, current_price: float, client=None) -> dict:
        """
        Main gate for all trades. Performs all risk checks.

        Args:
            decision: Master Brain decision dict with confidence and direction
            pair: Trading pair
            current_price: Current market price
            client: Binance client (optional, for volatility check)

        Returns:
            Dict with approval status and trade parameters or rejection reason
        """
        try:
            # Get current bot state
            bot_state = self.db.get_bot_state()
            current_capital = bot_state['current_capital']
            peak_capital = bot_state['peak_capital']
            daily_pnl = bot_state['daily_pnl']

            # ==================== CHECK 1: DAILY LOSS LIMIT ====================
            max_daily_loss = current_capital * self.config.MAX_DAILY_LOSS_PCT
            if daily_pnl < -max_daily_loss:
                logger.warning(f"[RISK] REJECTED - Daily loss limit hit: ${daily_pnl:.2f} / ${-max_daily_loss:.2f}")
                return {
                    "approved": False,
                    "rejection_reason": f"Daily loss limit exceeded ({daily_pnl:.2f} / {-max_daily_loss:.2f})"
                }

            # ==================== CHECK 2: DRAWDOWN LIMIT ====================
            current_drawdown = (peak_capital - current_capital) / peak_capital if peak_capital > 0 else 0
            if current_drawdown > self.config.MAX_DRAWDOWN_PCT:
                logger.error(f"[RISK] KILL SWITCH - Max drawdown exceeded: {current_drawdown*100:.2f}%")
                # Set bot to not running
                self.db.set_bot_running(False)
                return {
                    "approved": False,
                    "rejection_reason": f"MAX DRAWDOWN KILL SWITCH ({current_drawdown*100:.2f}% > {self.config.MAX_DRAWDOWN_PCT*100:.2f}%)"
                }

            # ==================== CHECK 3: MINIMUM CONFIDENCE ====================
            confidence = decision.get('confidence', 0)
            if confidence < self.config.MIN_SIGNAL_CONFIDENCE:
                logger.info(f"[RISK] REJECTED - Low confidence: {confidence} < {self.config.MIN_SIGNAL_CONFIDENCE}")
                return {
                    "approved": False,
                    "rejection_reason": f"Confidence too low ({confidence} < {self.config.MIN_SIGNAL_CONFIDENCE})"
                }

            # ==================== CHECK 4: EXISTING POSITION ====================
            mode = self.config.TRADING_MODE
            existing_position = self.db.get_open_position_for_pair(pair, mode)
            if existing_position:
                logger.info(f"[RISK] REJECTED - Already in position for {pair}")
                return {
                    "approved": False,
                    "rejection_reason": f"Already in {existing_position['direction']} position for {pair}"
                }

            # ==================== CHECK 5: VOLATILITY CHECK ====================
            if client:
                try:
                    # Calculate ATR (Average True Range) from recent candles
                    klines = client.get_klines(symbol=pair, interval='15m', limit=15)
                    df = pd.DataFrame(klines, columns=[
                        'timestamp', 'open', 'high', 'low', 'close', 'volume',
                        'close_time', 'quote_volume', 'trades', 'taker_buy_base',
                        'taker_buy_quote', 'ignore'
                    ])
                    df = df.astype({'high': float, 'low': float, 'close': float})

                    # Simple ATR calculation
                    high_low = df['high'] - df['low']
                    atr = high_low.mean()
                    atr_pct = (atr / current_price) * 100

                    # If volatility > 3%, market too volatile
                    if atr_pct > 3.0:
                        logger.warning(f"[RISK] REJECTED - High volatility: ATR {atr_pct:.2f}% > 3%")
                        return {
                            "approved": False,
                            "rejection_reason": f"Market too volatile (ATR: {atr_pct:.2f}%)"
                        }

                    logger.info(f"[RISK] Volatility check passed: ATR {atr_pct:.2f}%")

                except Exception as e:
                    logger.warning(f"[RISK] Volatility check failed: {e} (continuing anyway)")

            # ==================== CHECK 6: POSITION SIZING ====================
            direction = decision.get('decision')
            position_data = self.get_position_size(current_capital, current_price, direction)

            if not position_data['valid']:
                return {
                    "approved": False,
                    "rejection_reason": position_data.get('error', 'Invalid position size')
                }

            # ==================== ALL CHECKS PASSED ====================
            logger.info(f"[RISK] ✓ APPROVED - {direction} {pair} | Size: ${position_data['position_size_usd']:.2f} | "
                       f"SL: ${position_data['stop_loss_price']:.2f} | TP: ${position_data['take_profit_price']:.2f} | "
                       f"Confidence: {confidence}")

            return {
                "approved": True,
                "position_size_usd": position_data['position_size_usd'],
                "stop_loss_price": position_data['stop_loss_price'],
                "take_profit_price": position_data['take_profit_price'],
                "rejection_reason": None
            }

        except Exception as e:
            logger.error(f"[RISK] Error during risk check: {e}")
            return {
                "approved": False,
                "rejection_reason": f"Risk check error: {str(e)}"
            }

    def get_position_size(self, current_capital: float, entry_price: float, direction: str) -> dict:
        """
        Calculate position size based on risk management rules

        Position sizing formula:
          - Risk 1% of capital per trade
          - Position size limited to MAX_POSITION_SIZE_PCT of capital

        Args:
            current_capital: Current trading capital
            entry_price: Entry price for the trade
            direction: LONG or SHORT

        Returns:
            Dict with position_size_usd, stop_loss_price, take_profit_price
        """
        try:
            # Risk 1% of capital per trade
            risk_per_trade = current_capital * 0.01

            # Calculate stop loss and take profit prices
            if direction == "LONG":
                stop_loss_price = entry_price * (1 - self.config.STOP_LOSS_PCT)
                take_profit_price = entry_price * (1 + self.config.TAKE_PROFIT_PCT)
            else:  # SHORT
                stop_loss_price = entry_price * (1 + self.config.STOP_LOSS_PCT)
                take_profit_price = entry_price * (1 - self.config.TAKE_PROFIT_PCT)

            # Calculate distance to stop loss
            distance_to_stop = abs(entry_price - stop_loss_price)

            # Position size based on risk
            # risk_per_trade = position_size * (distance_to_stop / entry_price)
            # position_size = risk_per_trade / (distance_to_stop / entry_price)
            position_size_usd = risk_per_trade / (distance_to_stop / entry_price)

            # Cap at MAX_POSITION_SIZE_PCT of capital
            max_position_size = current_capital * self.config.MAX_POSITION_SIZE_PCT
            position_size_usd = min(position_size_usd, max_position_size)

            # Ensure minimum viable position size ($10)
            if position_size_usd < 10:
                return {
                    "valid": False,
                    "error": f"Position size too small: ${position_size_usd:.2f} < $10"
                }

            # Ensure we have enough capital
            if position_size_usd > current_capital * 0.95:
                return {
                    "valid": False,
                    "error": f"Insufficient capital: ${position_size_usd:.2f} required, ${current_capital:.2f} available"
                }

            return {
                "valid": True,
                "position_size_usd": round(position_size_usd, 2),
                "stop_loss_price": round(stop_loss_price, 2),
                "take_profit_price": round(take_profit_price, 2),
                "risk_amount": round(risk_per_trade, 2),
                "risk_pct": 1.0
            }

        except Exception as e:
            logger.error(f"[RISK] Error calculating position size: {e}")
            return {
                "valid": False,
                "error": str(e)
            }

    def check_kill_switches(self, current_capital: float, daily_pnl: float, peak_capital: float) -> dict:
        """
        Check if any kill switches should be triggered

        Returns:
            {trading_allowed: bool, reason: str}
        """
        reasons = []

        # Daily loss limit
        max_daily_loss = current_capital * self.config.MAX_DAILY_LOSS_PCT
        if daily_pnl < -max_daily_loss:
            reasons.append(f"Daily loss limit exceeded: ${daily_pnl:.2f}")

        # Drawdown limit
        current_drawdown = (peak_capital - current_capital) / peak_capital if peak_capital > 0 else 0
        if current_drawdown > self.config.MAX_DRAWDOWN_PCT:
            reasons.append(f"Max drawdown exceeded: {current_drawdown*100:.2f}%")

        # Capital too low (below 10% of starting capital)
        if current_capital < self.config.STARTING_CAPITAL * 0.1:
            reasons.append(f"Capital too low: ${current_capital:.2f}")

        if reasons:
            return {
                "trading_allowed": False,
                "reasons": reasons,
                "status": "KILL_SWITCH_ACTIVE"
            }

        return {
            "trading_allowed": True,
            "reasons": [],
            "status": "OK"
        }

    def get_risk_metrics(self) -> dict:
        """Get current risk metrics for dashboard"""
        bot_state = self.db.get_bot_state()
        current_capital = bot_state['current_capital']
        peak_capital = bot_state['peak_capital']
        daily_pnl = bot_state['daily_pnl']

        # Calculate metrics
        max_daily_loss = current_capital * self.config.MAX_DAILY_LOSS_PCT
        daily_loss_used_pct = (abs(daily_pnl) / max_daily_loss * 100) if daily_pnl < 0 else 0

        current_drawdown = (peak_capital - current_capital) / peak_capital if peak_capital > 0 else 0
        drawdown_used_pct = (current_drawdown / self.config.MAX_DRAWDOWN_PCT * 100)

        # Check kill switches
        kill_switch_status = self.check_kill_switches(current_capital, daily_pnl, peak_capital)

        return {
            "current_capital": current_capital,
            "peak_capital": peak_capital,
            "daily_pnl": daily_pnl,
            "max_daily_loss": max_daily_loss,
            "daily_loss_used_pct": round(daily_loss_used_pct, 2),
            "current_drawdown_pct": round(current_drawdown * 100, 2),
            "max_drawdown_pct": self.config.MAX_DRAWDOWN_PCT * 100,
            "drawdown_used_pct": round(drawdown_used_pct, 2),
            "kill_switch_active": not kill_switch_status['trading_allowed'],
            "kill_switch_reasons": kill_switch_status['reasons'],
            "max_position_size_pct": self.config.MAX_POSITION_SIZE_PCT * 100,
            "min_confidence": self.config.MIN_SIGNAL_CONFIDENCE
        }
