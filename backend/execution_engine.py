"""
Execution Engine
Handles order placement on Binance.
Only called after RiskManager approves.

Functions:
1. place_market_order(pair, direction, quantity) → order_id
2. place_stop_loss(pair, direction, stop_price, quantity) → order_id
3. place_take_profit(pair, direction, tp_price, quantity) → order_id
4. cancel_order(pair, order_id)
5. get_open_positions() → list
6. get_account_balance() → float (USDT balance)
7. close_position(pair, reason) → pnl

Use python-binance library.
For SPOT trading: use client.order_market_buy / client.order_market_sell
For stop loss: use client.order_oco_sell (One-Cancels-the-Other)

Error handling:
- Catch ALL Binance API exceptions
- Log every order attempt (success or fail) to DB
- If order fails, do NOT retry more than once
- Alert via console + log if any critical error

Binance API rate limits:
- Max 1200 requests per minute weight
- Use client.get_exchange_info() to check rate limit headers
- Add 0.1s delay between rapid API calls
"""

from binance.client import Client
from binance.exceptions import BinanceAPIException, BinanceOrderException
import logging
import time
from typing import Dict, Optional

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class ExecutionEngine:
    def __init__(self, config, db):
        self.config = config
        self.db = db
        self.client = Client(
            config.BINANCE_API_KEY,
            config.BINANCE_API_SECRET,
            testnet=config.BINANCE_TESTNET
        )

    def place_long(self, pair: str, size_usd: float, stop_loss: float, take_profit: float,
                   entry_price: float, confidence: int) -> dict:
        """
        Place a LONG position (BUY)

        Args:
            pair: Trading pair (e.g., BTCUSDT)
            size_usd: Position size in USD
            stop_loss: Stop loss price
            take_profit: Take profit price
            entry_price: Current market price
            confidence: Signal confidence

        Returns:
            Dict with order details
        """
        try:
            # Calculate quantity
            quantity = size_usd / entry_price

            # Round quantity to appropriate precision for the pair
            quantity = self._round_quantity(pair, quantity)

            logger.info(f"[EXECUTION] Placing LONG order: {pair} | Qty: {quantity} | Size: ${size_usd:.2f}")

            # Place market buy order
            buy_order = self.client.order_market_buy(
                symbol=pair,
                quantity=quantity
            )

            # Get actual fill price
            fill_price = self._get_fill_price(buy_order)

            # Create trade in database
            trade_id = self.db.create_trade(
                mode="LIVE",
                pair=pair,
                direction="LONG",
                entry_price=fill_price,
                quantity=quantity,
                stop_loss=stop_loss,
                take_profit=take_profit,
                confidence_score=confidence
            )

            # Place OCO (One-Cancels-Other) order for stop loss and take profit
            try:
                oco_order = self.client.order_oco_sell(
                    symbol=pair,
                    quantity=quantity,
                    price=self._round_price(pair, take_profit),  # Take profit limit price
                    stopPrice=self._round_price(pair, stop_loss * 1.001),  # Stop trigger
                    stopLimitPrice=self._round_price(pair, stop_loss),  # Stop limit price
                    stopLimitTimeInForce='GTC'
                )

                logger.info(f"[EXECUTION] ✓ LONG {pair} opened | Trade ID: {trade_id} | "
                           f"Entry: ${fill_price:.2f} | SL: ${stop_loss:.2f} | TP: ${take_profit:.2f}")

            except Exception as e:
                logger.error(f"[EXECUTION] Failed to place OCO order: {e}")
                # Continue anyway, position is open

            # Update capital
            bot_state = self.db.get_bot_state()
            new_capital = bot_state['current_capital'] - size_usd
            self.db.update_capital(new_capital)

            return {
                "success": True,
                "trade_id": trade_id,
                "order_id": buy_order['orderId'],
                "entry_price": fill_price,
                "quantity": quantity,
                "pair": pair
            }

        except BinanceAPIException as e:
            logger.error(f"[EXECUTION] Binance API Error placing LONG {pair}: {e}")
            return {"success": False, "error": str(e)}
        except Exception as e:
            logger.error(f"[EXECUTION] Error placing LONG {pair}: {e}")
            return {"success": False, "error": str(e)}

    def place_short(self, pair: str, size_usd: float, stop_loss: float, take_profit: float,
                    entry_price: float, confidence: int) -> dict:
        """
        Place a SHORT position (SELL then BUY back)

        Note: For SPOT trading, shorting requires margin account.
        This is a simplified version. For futures, use futures_create_order.

        Args:
            pair: Trading pair
            size_usd: Position size in USD
            stop_loss: Stop loss price
            take_profit: Take profit price
            entry_price: Current market price
            confidence: Signal confidence

        Returns:
            Dict with order details
        """
        try:
            # For shorting on spot, you need a margin account
            # This is a placeholder - adjust based on whether using spot margin or futures

            logger.warning(f"[EXECUTION] SHORT orders require futures or margin account. "
                          f"Implement based on your account type.")

            # PLACEHOLDER: If using futures:
            # quantity = size_usd / entry_price
            # order = self.client.futures_create_order(
            #     symbol=pair,
            #     side='SELL',
            #     type='MARKET',
            #     quantity=quantity
            # )

            return {
                "success": False,
                "error": "SHORT not implemented for SPOT account. Use futures account or implement margin trading."
            }

        except Exception as e:
            logger.error(f"[EXECUTION] Error placing SHORT {pair}: {e}")
            return {"success": False, "error": str(e)}

    def close_position(self, trade_id: int, current_price: float, reason: str) -> dict:
        """
        Close an open position

        Args:
            trade_id: Database trade ID
            current_price: Current market price
            reason: Reason for closing (SL_HIT, TP_HIT, MANUAL, SIGNAL_EXIT)

        Returns:
            Dict with P&L details
        """
        try:
            # Get trade from database
            open_trades = self.db.get_open_trades(mode="LIVE")
            trade = next((t for t in open_trades if t['id'] == trade_id), None)

            if not trade:
                logger.error(f"[EXECUTION] Trade {trade_id} not found")
                return {"success": False, "error": "Trade not found"}

            pair = trade['pair']
            quantity = trade['quantity']
            direction = trade['direction']

            logger.info(f"[EXECUTION] Closing {direction} {pair} | Reason: {reason}")

            # Place market sell order to close LONG
            if direction == 'LONG':
                order = self.client.order_market_sell(
                    symbol=pair,
                    quantity=quantity
                )
            else:  # SHORT
                # For futures: BUY to close SHORT
                logger.warning("[EXECUTION] SHORT close not implemented for SPOT")
                return {"success": False, "error": "SHORT close not implemented"}

            # Get fill price
            fill_price = self._get_fill_price(order)

            # Close trade in database (calculates P&L)
            pnl_result = self.db.close_trade(trade_id, fill_price, reason)

            # Update capital
            exit_value = quantity * fill_price
            bot_state = self.db.get_bot_state()
            new_capital = bot_state['current_capital'] + exit_value
            new_daily_pnl = bot_state['daily_pnl'] + pnl_result['pnl_usd']
            self.db.update_capital(new_capital, new_daily_pnl)

            logger.info(f"[EXECUTION] ✓ Closed {direction} {pair} | "
                       f"P&L: ${pnl_result['pnl_usd']:.2f} ({pnl_result['pnl_pct']:.2f}%) | "
                       f"New Capital: ${new_capital:.2f}")

            return {
                "success": True,
                "pnl_usd": pnl_result['pnl_usd'],
                "pnl_pct": pnl_result['pnl_pct'],
                "exit_price": fill_price
            }

        except BinanceAPIException as e:
            logger.error(f"[EXECUTION] Binance API Error closing position: {e}")
            return {"success": False, "error": str(e)}
        except Exception as e:
            logger.error(f"[EXECUTION] Error closing position: {e}")
            return {"success": False, "error": str(e)}

    def get_account_balance(self) -> float:
        """Get USDT balance"""
        try:
            account = self.client.get_account()
            balances = {b['asset']: float(b['free']) for b in account['balances']}
            usdt_balance = balances.get('USDT', 0.0)
            return usdt_balance
        except Exception as e:
            logger.error(f"[EXECUTION] Error fetching balance: {e}")
            return 0.0

    def get_current_price(self, pair: str) -> float:
        """Get current price for a pair"""
        try:
            ticker = self.client.get_symbol_ticker(symbol=pair)
            return float(ticker['price'])
        except Exception as e:
            logger.error(f"[EXECUTION] Error fetching price for {pair}: {e}")
            return 0.0

    def _get_fill_price(self, order: dict) -> float:
        """Extract average fill price from order"""
        try:
            if 'fills' in order:
                total_qty = 0
                total_cost = 0
                for fill in order['fills']:
                    qty = float(fill['qty'])
                    price = float(fill['price'])
                    total_qty += qty
                    total_cost += qty * price
                return total_cost / total_qty if total_qty > 0 else 0.0
            else:
                return float(order.get('price', 0))
        except Exception as e:
            logger.error(f"[EXECUTION] Error parsing fill price: {e}")
            return 0.0

    def _round_quantity(self, pair: str, quantity: float) -> float:
        """Round quantity to appropriate precision for the pair"""
        try:
            info = self.client.get_symbol_info(pair)
            for f in info['filters']:
                if f['filterType'] == 'LOT_SIZE':
                    step_size = float(f['stepSize'])
                    precision = len(str(step_size).rstrip('0').split('.')[-1])
                    return round(quantity - (quantity % step_size), precision)
            return quantity
        except Exception as e:
            logger.warning(f"[EXECUTION] Could not get precision for {pair}, using default")
            return round(quantity, 6)

    def _round_price(self, pair: str, price: float) -> float:
        """Round price to appropriate precision for the pair"""
        try:
            info = self.client.get_symbol_info(pair)
            for f in info['filters']:
                if f['filterType'] == 'PRICE_FILTER':
                    tick_size = float(f['tickSize'])
                    precision = len(str(tick_size).rstrip('0').split('.')[-1])
                    return round(price - (price % tick_size), precision)
            return price
        except Exception as e:
            logger.warning(f"[EXECUTION] Could not get price precision for {pair}, using default")
            return round(price, 2)

    def check_open_positions(self, current_prices: dict):
        """Check open positions and close if SL/TP hit"""
        open_trades = self.db.get_open_trades(mode="LIVE")

        for trade in open_trades:
            pair = trade['pair']
            if pair not in current_prices:
                continue

            current_price = current_prices[pair]
            direction = trade['direction']
            stop_loss = trade['stop_loss']
            take_profit = trade['take_profit']

            # Check LONG
            if direction == 'LONG':
                if current_price <= stop_loss:
                    self.close_position(trade['id'], current_price, "SL_HIT")
                elif current_price >= take_profit:
                    self.close_position(trade['id'], current_price, "TP_HIT")

            # Check SHORT
            elif direction == 'SHORT':
                if current_price >= stop_loss:
                    self.close_position(trade['id'], current_price, "SL_HIT")
                elif current_price <= take_profit:
                    self.close_position(trade['id'], current_price, "TP_HIT")
