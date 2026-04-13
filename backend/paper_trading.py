"""
Paper Trading Engine
Simulates EXACT same logic as live trading but with fake money.
Maintains simulated portfolio in database.
Simulates slippage (0.1%) and Binance fees (0.1% per side = 0.2% round trip).
"""

from datetime import datetime, timedelta
from typing import Dict
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class PaperTradingEngine:
    def __init__(self, config, db):
        self.config = config
        self.db = db
        self.SLIPPAGE = 0.001  # 0.1% slippage
        self.FEE = 0.001       # 0.1% fee per trade

    def place_long(self, pair: str, size_usd: float, stop_loss: float, take_profit: float,
                   entry_price: float, confidence: int) -> dict:
        """
        Place a simulated LONG position

        Args:
            pair: Trading pair (e.g., BTCUSDT)
            size_usd: Position size in USD
            stop_loss: Stop loss price
            take_profit: Take profit price
            entry_price: Current market price
            confidence: Signal confidence score

        Returns:
            Dict with trade_id and execution details
        """
        try:
            # Apply slippage (buy at slightly higher price)
            actual_entry = entry_price * (1 + self.SLIPPAGE)

            # Apply entry fee
            fee = size_usd * self.FEE
            effective_size = size_usd - fee

            # Calculate quantity
            quantity = effective_size / actual_entry

            # Create trade in database
            trade_id = self.db.open_trade(
                mode="PAPER",
                bot_pair=pair,
                direction="LONG",
                entry_price=actual_entry,
                quantity=quantity,
                position_size_usd=size_usd,
                stop_loss=stop_loss,
                take_profit=take_profit,
                confidence=confidence
            )

            # Note: Capital tracking is handled by bot_instance, not here

            logger.info(f"[PAPER] LONG {pair} | Entry: ${actual_entry:.2f} | Size: ${size_usd:.2f} | "
                       f"Qty: {quantity:.6f} | SL: ${stop_loss:.2f} | TP: ${take_profit:.2f} | "
                       f"Confidence: {confidence}")

            return {
                "success": True,
                "trade_id": trade_id,
                "entry_price": actual_entry,
                "quantity": quantity,
                "size_usd": size_usd,
                "fee": fee,
                "stop_loss": stop_loss,
                "take_profit": take_profit
            }

        except Exception as e:
            logger.error(f"[PAPER] Failed to place LONG {pair}: {e}")
            return {"success": False, "error": str(e)}

    def place_short(self, pair: str, size_usd: float, stop_loss: float, take_profit: float,
                    entry_price: float, confidence: int) -> dict:
        """
        Place a simulated SHORT position

        Args:
            pair: Trading pair
            size_usd: Position size in USD
            stop_loss: Stop loss price
            take_profit: Take profit price
            entry_price: Current market price
            confidence: Signal confidence score

        Returns:
            Dict with trade_id and execution details
        """
        try:
            # Apply slippage (sell at slightly lower price)
            actual_entry = entry_price * (1 - self.SLIPPAGE)

            # Apply entry fee
            fee = size_usd * self.FEE
            effective_size = size_usd - fee

            # Calculate quantity
            quantity = effective_size / actual_entry

            # Create trade in database
            trade_id = self.db.open_trade(
                mode="PAPER",
                bot_pair=pair,
                direction="SHORT",
                entry_price=actual_entry,
                quantity=quantity,
                position_size_usd=size_usd,
                stop_loss=stop_loss,
                take_profit=take_profit,
                confidence=confidence
            )

            # Note: Capital tracking is handled by bot_instance, not here

            logger.info(f"[PAPER] SHORT {pair} | Entry: ${actual_entry:.2f} | Size: ${size_usd:.2f} | "
                       f"Qty: {quantity:.6f} | SL: ${stop_loss:.2f} | TP: ${take_profit:.2f} | "
                       f"Confidence: {confidence}")

            return {
                "success": True,
                "trade_id": trade_id,
                "entry_price": actual_entry,
                "quantity": quantity,
                "size_usd": size_usd,
                "fee": fee,
                "stop_loss": stop_loss,
                "take_profit": take_profit
            }

        except Exception as e:
            logger.error(f"[PAPER] Failed to place SHORT {pair}: {e}")
            return {"success": False, "error": str(e)}

    def check_open_positions(self, current_prices: Dict[str, float]):
        """
        Check all open paper positions against current prices.
        Close positions if they hit maximum hold time, stop loss, or take profit.

        Args:
            current_prices: Dict of {pair: current_price}
        """
        open_trades = self.db.get_open_trades(mode="PAPER")

        for trade in open_trades:
            pair = trade['pair']
            if pair not in current_prices:
                continue

            current_price = current_prices[pair]
            trade_id = trade['id']
            direction = trade['direction']
            stop_loss = trade['stop_loss']
            take_profit = trade['take_profit']

            # Check maximum hold time (SCALPING MODE)
            if 'timestamp_open' in trade and trade['timestamp_open']:
                open_time = datetime.fromisoformat(trade['timestamp_open'])
                hold_minutes = (datetime.now() - open_time).total_seconds() / 60

                if hold_minutes >= self.config.MAX_HOLD_MINUTES:
                    # Time exit — close at current price regardless
                    self.close_position(trade_id, current_price, 'TIME_EXIT')
                    logger.info(f"[PAPER] {pair} {direction} TIME_EXIT @ ${current_price:.4f} (held {hold_minutes:.1f} min)")
                    continue

            # Check LONG position
            if direction == 'LONG':
                if current_price <= stop_loss:
                    # Stop loss hit
                    self.close_position(trade_id, stop_loss, "SL_HIT")
                    logger.info(f"[PAPER] LONG {pair} stopped out at ${stop_loss:.2f}")

                elif current_price >= take_profit:
                    # Take profit hit
                    self.close_position(trade_id, take_profit, "TP_HIT")
                    logger.info(f"[PAPER] LONG {pair} took profit at ${take_profit:.2f}")

            # Check SHORT position
            elif direction == 'SHORT':
                if current_price >= stop_loss:
                    # Stop loss hit (price went up, bad for short)
                    self.close_position(trade_id, stop_loss, "SL_HIT")
                    logger.info(f"[PAPER] SHORT {pair} stopped out at ${stop_loss:.2f}")

                elif current_price <= take_profit:
                    # Take profit hit (price went down, good for short)
                    self.close_position(trade_id, take_profit, "TP_HIT")
                    logger.info(f"[PAPER] SHORT {pair} took profit at ${take_profit:.2f}")

    def close_position(self, trade_id: int, exit_price: float, reason: str) -> dict:
        """
        Close a paper trade position

        Args:
            trade_id: ID of the trade to close
            exit_price: Price at which to close
            reason: Reason for closing (SL_HIT, TP_HIT, SIGNAL_EXIT, MANUAL)

        Returns:
            Dict with P&L details
        """
        try:
            # Get trade details
            trade = self.db.get_trade_by_id(trade_id)

            if not trade:
                logger.error(f"[PAPER] Trade {trade_id} not found or already closed")
                return {"success": False, "error": "Trade not found"}

            entry = trade['entry_price']
            size = trade['position_size_usd']

            if trade['direction'] == 'LONG':
                # LONG: profit when price rises
                pnl_pct = (exit_price - entry) / entry
            elif trade['direction'] == 'SHORT':
                # SHORT: profit when price falls
                pnl_pct = (entry - exit_price) / entry
            else:
                pnl_pct = 0

            # Deduct fees (0.2% round trip)
            pnl_pct -= 0.002
            pnl_usd = round(size * pnl_pct, 2)
            pnl_pct_display = round(pnl_pct * 100, 2)

            self.db.close_trade(trade_id, exit_price, pnl_usd, pnl_pct_display, reason)
            emoji = "✅" if pnl_usd > 0 else "❌"
            logger.info(f"[PAPER] {trade['bot_pair']} {trade['direction']} {reason} @ {exit_price:.4f} | PnL: ${pnl_usd:.2f} {emoji}")

            return {
                "success": True,
                "pnl_usd": pnl_usd,
                "pnl_pct": pnl_pct_display
            }

        except Exception as e:
            logger.error(f"[PAPER] Failed to close trade {trade_id}: {e}")
            return {"success": False, "error": str(e)}

    def get_current_pnl(self, current_prices: Dict[str, float]) -> dict:
        """
        Calculate current unrealized P&L for all open positions

        Args:
            current_prices: Dict of {pair: current_price}

        Returns:
            Dict with total unrealized P&L and per-position breakdown
        """
        open_trades = self.db.get_open_trades(mode="PAPER")
        total_unrealized_pnl = 0.0
        positions = []

        for trade in open_trades:
            pair = trade['pair']
            if pair not in current_prices:
                continue

            current_price = current_prices[pair]
            entry_price = trade['entry_price']
            quantity = trade['quantity']
            direction = trade['direction']

            # Calculate unrealized P&L
            if direction == 'LONG':
                pnl_pct = ((current_price - entry_price) / entry_price) * 100
            else:  # SHORT
                pnl_pct = ((entry_price - current_price) / entry_price) * 100

            pnl_usd = (quantity * entry_price) * (pnl_pct / 100)
            total_unrealized_pnl += pnl_usd

            positions.append({
                "trade_id": trade['id'],
                "pair": pair,
                "direction": direction,
                "entry_price": entry_price,
                "current_price": current_price,
                "quantity": quantity,
                "pnl_usd": pnl_usd,
                "pnl_pct": pnl_pct
            })

        return {
            "total_unrealized_pnl": total_unrealized_pnl,
            "positions": positions,
            "num_positions": len(positions)
        }

    def get_account_balance(self) -> float:
        """Get current paper trading capital"""
        bot_state = self.db.get_bot_state()
        return bot_state['current_capital']

    def manual_close(self, trade_id: int, current_price: float) -> dict:
        """Manually close a position (for testing or manual override)"""
        return self.close_position(trade_id, current_price, "MANUAL")
