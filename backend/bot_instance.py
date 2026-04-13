"""
Bot Instance - One per trading pair
Completely self-contained. Runs its own cycle, manages its own capital, learns independently.
"""

import concurrent.futures
import json
import logging
from datetime import datetime
from leverage_manager import get_position_size, get_daily_loss_limit
from reinforcement_learner import ReinforcementLearner

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

MEME_COINS = ['PEPEUSDT', 'WIFUSDT', 'DOGEUSDT', 'BONKUSDT', 'SHIBUSDT']


class BotInstance:
    def __init__(self, pair, capital, config, db, client, paper_engine, ws_manager):
        self.pair = pair
        self.capital = capital
        self.config = config
        self.db = db
        self.client = client
        self.paper_engine = paper_engine
        self.ws_manager = ws_manager
        self.status = "RUNNING"
        self.rl_learner = None  # Will be set by swarm_manager

        # Load weights from DB or use defaults
        bot_data = db.get_bot(pair)
        if bot_data and bot_data['agent_weights']:
            self.weights = json.loads(bot_data['agent_weights'])
        else:
            self.weights = {
                "technical": 0.28,
                "orderbook": 0.12,
                "orderflow": 0.13,
                "onchain": 0.18,
                "sentiment": 0.14,
                "macro": 0.15
            }

        logger.info(f"[{self.pair}] Bot initialized | Capital: ${self.capital:.2f} | Status: {self.status}")

    def run_cycle(self):
        """Main 15-minute trading cycle"""
        if self.status != "RUNNING":
            return

        try:
            # STEP 1: Detect market regime
            from agents import regime_detector
            regime_result = regime_detector.analyze(self.pair, self.client)
            current_regime = regime_result['regime']

            # STEP 2: Run all agents in parallel (always run regardless of regime)
            with concurrent.futures.ThreadPoolExecutor(max_workers=6) as executor:
                from agents import technical_agent, orderbook_agent, orderflow_agent, onchain_agent, sentiment_agent, macro_agent, memecoin_agent, timeframe_agent

                # Route to specialist agent for meme coins
                if self.pair in MEME_COINS:
                    tech_future = executor.submit(memecoin_agent.analyze, self.pair, self.client, self.config)
                else:
                    tech_future = executor.submit(technical_agent.analyze, self.pair, self.client, self.config)

                futures = {
                    'technical': tech_future,
                    'orderbook': executor.submit(orderbook_agent.analyze, self.pair, self.client),
                    'orderflow': executor.submit(orderflow_agent.analyze, self.pair, self.client),
                    'onchain': executor.submit(onchain_agent.analyze, self.pair, self.config),
                    'sentiment': executor.submit(sentiment_agent.analyze, self.pair, self.config),
                    'macro': executor.submit(macro_agent.analyze, self.pair, self.client, self.config),
                }

                results = {}
                for key, future in futures.items():
                    try:
                        results[key] = future.result()
                    except Exception as e:
                        logger.error(f"[{self.pair}] Agent {key} failed: {e}")
                        results[key] = {"score": 0, "direction": "NEUTRAL", "error": str(e)}

            # Store results for RL context recording
            self._last_results = results

            # STEP 3: Aggregate signals
            decision = self.aggregate_signals(results)

            # STEP 4: Apply regime modifier to confidence
            if decision['decision'] in ['LONG', 'SHORT']:
                original_conf = decision['confidence']
                regime_modified_conf = original_conf + regime_result['confidence_modifier']
                regime_modified_conf = max(0, min(100, regime_modified_conf))
                decision['confidence'] = regime_modified_conf
                decision['regime'] = current_regime

                # If regime strongly suggests trend direction conflicts with trade:
                # e.g. TRENDING_DOWN but we want LONG — reduce confidence significantly
                if current_regime == 'TRENDING_DOWN' and decision['decision'] == 'LONG':
                    decision['confidence'] = max(0, decision['confidence'] - 20)
                elif current_regime == 'TRENDING_UP' and decision['decision'] == 'SHORT':
                    decision['confidence'] = max(0, decision['confidence'] - 20)

                # Re-check threshold after regime modification
                if decision['confidence'] < self.config.MIN_SIGNAL_CONFIDENCE:
                    decision['decision'] = 'HOLD'
                    decision['hold_reason'] = 'REGIME_CONFIDENCE_TOO_LOW'

            # STEP 5: MULTI-TIMEFRAME CONFLUENCE CHECK
            # Only run if we have a LONG or SHORT decision (not HOLD)
            if decision['decision'] in ['LONG', 'SHORT']:
                tf_result = timeframe_agent.analyze(
                    self.pair,
                    self.client,
                    decision['decision']
                )

                # Apply confidence modifier
                original_confidence = decision['confidence']
                modified_confidence = original_confidence + tf_result['confidence_modifier']
                modified_confidence = max(0, min(100, modified_confidence))

                decision['confidence'] = modified_confidence
                decision['confluence'] = tf_result['confluence']
                decision['tf_15m'] = tf_result['tf_15m_direction']
                decision['tf_1h'] = tf_result['tf_1h_direction']

                # If strong conflict — override to HOLD (with meme coin exception)
                if tf_result['confluence'] == 'CONFLICT':
                    if self.pair in MEME_COINS:
                        # Meme coins: reduce confidence but don't override
                        decision['confidence'] = max(0, original_confidence - 15)
                    else:
                        # Standard pairs: full conflict override
                        decision['decision'] = 'HOLD'
                        decision['hold_reason'] = 'TIMEFRAME_CONFLICT'

                # If modified confidence drops below threshold — HOLD
                if modified_confidence < self.config.MIN_SIGNAL_CONFIDENCE:
                    decision['decision'] = 'HOLD'
                    decision['hold_reason'] = 'LOW_CONFLUENCE_CONFIDENCE'

            # Save signal to DB
            self.db.save_signal(
                bot_pair=self.pair,
                technical_score=results.get('technical', {}).get('score', 0),
                orderbook_score=results.get('orderbook', {}).get('score', 0),
                onchain_score=results.get('onchain', {}).get('score', 0),
                sentiment_score=results.get('sentiment', {}).get('score', 0),
                macro_score=results.get('macro', {}).get('score', 0),
                master_score=decision['master_score'],
                confidence=decision['confidence'],
                decision=decision['decision'],
                raw_data=json.dumps(results)
            )

            # Get current price from technical agent's raw data
            current_price = results.get('technical', {}).get('raw', {}).get('current_price', 0)
            if current_price > 0:
                # Check existing positions
                self.check_open_positions(current_price)

                # Try to open new position if signal is strong
                if decision['decision'] in ['LONG', 'SHORT']:
                    self.open_position(decision['decision'], current_price, decision['confidence'])

            # Update bot status in DB
            self.db.update_bot(
                self.pair,
                current_signal=decision['decision'],
                current_confidence=decision['confidence'],
                last_active=datetime.now().isoformat()
            )

            # Note: WebSocket broadcast removed - dashboard polls API instead
            # (Can't call async broadcast_bot_update from sync context without warnings)

            logger.info(f"[{self.pair}] Cycle complete | Decision: {decision['decision']} | "
                       f"Confidence: {decision['confidence']}% | Price: ${current_price:.2f}")

        except Exception as e:
            logger.error(f"[{self.pair}] Cycle error: {e}")

    def aggregate_signals(self, results: dict) -> dict:
        """
        Aggregate agent signals into final decision
        Uses bot-specific learned weights
        """
        # Calculate weighted score
        weighted_score = sum(
            results.get(agent, {}).get('score', 0) * self.weights[agent]
            for agent in self.weights
        )

        # Confidence = absolute value of weighted score, capped at 100
        confidence = min(100, int(abs(weighted_score)))

        # Count bullish and bearish votes
        bullish_votes = sum(1 for k in results if results[k].get('direction') == 'BULLISH')
        bearish_votes = sum(1 for k in results if results[k].get('direction') == 'BEARISH')

        # PHASE1 FIX: Balanced signal aggregation - LONG and SHORT use same rules
        open_trades = self.db.get_open_trades(pair=self.pair)
        if open_trades:
            decision = 'HOLD'
        elif weighted_score > 0 and confidence >= self.config.MIN_SIGNAL_CONFIDENCE:
            # LONG: need bullish consensus
            decision = 'LONG'
        elif weighted_score < 0 and confidence >= self.config.MIN_SIGNAL_CONFIDENCE:
            # SHORT: same rules as LONG — no discrimination
            decision = 'SHORT'
        else:
            decision = 'HOLD'

        return {
            "decision": decision,
            "confidence": confidence,
            "master_score": round(weighted_score, 2),
            "agent_scores": {k: results.get(k, {}).get('score', 0) for k in self.weights},
            "bullish_votes": bullish_votes,
            "bearish_votes": bearish_votes
        }

    def check_open_positions(self, current_price: float):
        """Check if any open positions hit SL/TP"""
        open_trades = self.db.get_open_trades(pair=self.pair)

        for trade in open_trades:
            if trade['direction'] == 'LONG':
                # Check stop loss
                if current_price <= trade['stop_loss']:
                    self.close_position(trade['id'], current_price, 'SL_HIT')
                # Check take profit
                elif current_price >= trade['take_profit']:
                    self.close_position(trade['id'], current_price, 'TP_HIT')

            else:  # SHORT
                # Check stop loss
                if current_price >= trade['stop_loss']:
                    self.close_position(trade['id'], current_price, 'SL_HIT')
                # Check take profit
                elif current_price <= trade['take_profit']:
                    self.close_position(trade['id'], current_price, 'TP_HIT')

    def check_risk(self, price: float) -> dict:
        """
        Check if we can safely open a position.
        Uses dynamic daily loss limits based on leverage.
        Returns dict with approval status and position size.
        """
        try:
            bot_data = self.db.get_bot(self.pair)
            if not bot_data:
                return {"approved": False, "reason": "Bot data not found"}

            # Get today's P&L for this bot
            today_pnl = self.db.get_today_pnl(self.pair) if hasattr(self.db, 'get_today_pnl') else 0

            capital = bot_data.get('capital_current', self.capital)
            peak = bot_data.get('capital_peak', capital)
            current_leverage = bot_data.get('leverage', 1.0)

            # Dynamic daily loss limit based on leverage
            daily_loss_limit = get_daily_loss_limit(current_leverage, capital)

            if today_pnl < -daily_loss_limit:
                return {
                    "approved": False,
                    "reason": f"Daily loss limit hit (leverage: {current_leverage}x, limit: ${daily_loss_limit:.2f})"
                }

            # Check max drawdown
            if peak > 0 and (peak - capital) / peak > self.config.MAX_DRAWDOWN_PCT:
                return {"approved": False, "reason": "Max drawdown reached"}

            # Calculate position size with leverage
            position_size = get_position_size(capital, current_leverage, self.pair, self.config.MAX_POSITION_SIZE_PCT)

            return {
                "approved": True,
                "position_size_usd": position_size,
                "leverage": current_leverage
            }

        except Exception as e:
            logger.error(f"[{self.pair}] Risk check error: {e}")
            return {"approved": False, "reason": f"Risk check error: {e}"}

    def wait_for_optimal_entry(self, direction: str, signal_price: float) -> float:
        """
        Wait up to 3 candles (9 minutes) for a better entry price.
        Returns the optimal entry price (either pullback or signal price if no pullback).

        For LONG: wait for a dip of 0.3% below signal price
        For SHORT: wait for a bounce of 0.3% above signal price
        """
        import time

        PULLBACK_TARGET_PCT = 0.003   # 0.3% pullback target
        MAX_WAIT_CANDLES = 3          # Maximum 3 candles (9 minutes at 3m)
        CANDLE_SECONDS = 180          # 3 minutes per candle

        if direction == 'LONG':
            target_price = signal_price * (1 - PULLBACK_TARGET_PCT)
        else:  # SHORT
            target_price = signal_price * (1 + PULLBACK_TARGET_PCT)

        for candle in range(MAX_WAIT_CANDLES):
            try:
                # Get current price
                ticker = self.client.get_symbol_ticker(symbol=self.pair)
                current_price = float(ticker['price'])

                if direction == 'LONG' and current_price <= target_price:
                    # Got the pullback we wanted
                    logger.info(f"[{self.pair}] Optimal LONG entry at ${current_price:.6f} (signal was ${signal_price:.6f})")
                    return current_price
                elif direction == 'SHORT' and current_price >= target_price:
                    # Got the bounce we wanted
                    logger.info(f"[{self.pair}] Optimal SHORT entry at ${current_price:.6f} (signal was ${signal_price:.6f})")
                    return current_price

                # Wait one candle before checking again
                # Only wait if we have more candles to check
                if candle < MAX_WAIT_CANDLES - 1:
                    time.sleep(CANDLE_SECONDS)

            except Exception as e:
                logger.error(f"[{self.pair}] Entry timing error: {e}")
                break

        # No optimal entry found — use signal price
        logger.info(f"[{self.pair}] No pullback — entering at signal price ${signal_price:.6f}")
        return signal_price

    def open_position(self, direction: str, price: float, confidence: int):
        """Open a new trading position"""
        # Don't open if already in position
        if self.db.get_open_trades(pair=self.pair):
            return

        # RISK CHECK (leverage-aware)
        risk_check = self.check_risk(price)
        if not risk_check['approved']:
            logger.warning(f"[{self.pair}] Trade blocked: {risk_check['reason']}")
            return

        position_size_usd = risk_check['position_size_usd']
        current_leverage = risk_check.get('leverage', 1.0)

        # ENTRY TIMING OPTIMIZATION
        # Meme coins: always enter immediately — they move too fast to wait
        # High confidence signals (>75%): enter immediately — don't miss the move
        # Moderate confidence signals: wait for better entry

        if self.pair in MEME_COINS:
            optimal_price = price
            logger.info(f"[{self.pair}] Meme coin — immediate entry at ${price:.6f}")
        elif confidence >= 75:
            optimal_price = price
            logger.info(f"[{self.pair}] High confidence ({confidence}%) — immediate entry")
        else:
            optimal_price = self.wait_for_optimal_entry(direction, price)

        # Get pair-specific TP/SL (scalping mode)
        sl_pct, tp_pct = self.config.get_sl_tp(self.pair)

        # Calculate SL/TP prices from optimal entry price using pair-specific percentages
        if direction == 'LONG':
            stop_loss = optimal_price * (1 - sl_pct)
            take_profit = optimal_price * (1 + tp_pct)
        else:  # SHORT
            stop_loss = optimal_price * (1 + sl_pct)
            take_profit = optimal_price * (1 - tp_pct)

        # Execute through paper trading engine
        if direction == 'LONG':
            result = self.paper_engine.place_long(
                self.pair, position_size_usd, stop_loss, take_profit, optimal_price, confidence
            )
        else:
            result = self.paper_engine.place_short(
                self.pair, position_size_usd, stop_loss, take_profit, optimal_price, confidence
            )

        if result.get('success'):
            trade_id = result.get('trade_id')
            logger.info(f"[{self.pair}] Opened {direction} | Leverage: {current_leverage}x | Size: ${position_size_usd:.2f} | "
                       f"Entry: ${optimal_price:.6f} | SL: ${stop_loss:.6f} | TP: ${take_profit:.6f}")

            # Record RL context
            if trade_id and self.rl_learner:
                self.rl_learner.record_trade_context(
                    trade_id=trade_id,
                    pair=self.pair,
                    direction=direction,
                    signal_snapshot=self._last_results if hasattr(self, '_last_results') else {},
                    confidence=confidence
                )

    def close_position(self, trade_id: int, price: float, reason: str):
        """Close a trading position"""
        result = self.paper_engine.close_position(trade_id, price, reason)
        if result.get('success'):
            pnl_usd = result.get('pnl_usd', 0)
            pnl_pct = result.get('pnl_pct', 0)
            logger.info(f"[{self.pair}] Closed position | Reason: {reason} | P&L: ${pnl_usd:.2f}")

            # Process RL result
            if self.rl_learner and pnl_usd is not None:
                hold_minutes = self.db.get_trade_hold_minutes(trade_id)
                self.rl_learner.process_trade_result(
                    trade_id=trade_id,
                    pnl_usd=pnl_usd,
                    pnl_pct=pnl_pct / 100 if pnl_pct else 0,  # Convert back to decimal
                    hold_minutes=hold_minutes or 0,
                    close_reason=reason
                )

            # After closing — ready for re-entry
            logger.info(f"[{self.pair}] Position closed ({reason}). Ready for next signal.")

            # Update bot stats
            self.update_stats()

    def update_stats(self):
        """Update bot performance statistics"""
        trades = self.db.get_trade_history(pair=self.pair, limit=1000)

        if not trades:
            return

        total_trades = len(trades)
        winning_trades = sum(1 for t in trades if t.get('pnl_usd', 0) > 0)
        win_rate = winning_trades / total_trades if total_trades > 0 else 0
        total_pnl = sum(t.get('pnl_usd', 0) for t in trades)

        # Calculate Sharpe ratio (simplified)
        if total_trades >= 10:
            returns = [t.get('pnl_pct', 0) for t in trades]
            avg_return = sum(returns) / len(returns)
            std_dev = (sum((r - avg_return)**2 for r in returns) / len(returns)) ** 0.5
            sharpe = avg_return / (std_dev + 0.001) if std_dev > 0 else 0
        else:
            sharpe = 0

        self.db.update_bot(
            self.pair,
            total_trades=total_trades,
            winning_trades=winning_trades,
            win_rate=round(win_rate, 4),
            total_pnl_usd=round(total_pnl, 2),
            sharpe_ratio=round(sharpe, 4)
        )

    def update_capital(self, new_amount: float):
        """Update capital allocation (called by capital allocator)"""
        old_capital = self.capital
        self.capital = new_amount
        self.db.update_bot(
            self.pair,
            capital_allocated=new_amount,
            capital_current=new_amount
        )
        logger.info(f"[{self.pair}] Capital updated: ${old_capital:.2f} → ${new_amount:.2f}")

    def update_weights(self, new_weights: dict):
        """Update agent weights (called by learning loop)"""
        self.weights = new_weights
        self.db.update_bot(
            self.pair,
            agent_weights=json.dumps(new_weights)
        )
        logger.info(f"[{self.pair}] Weights updated: {new_weights}")

    def pause(self):
        """Pause trading"""
        self.status = "PAUSED"
        self.db.update_bot(self.pair, status="PAUSED")
        logger.info(f"[{self.pair}] Paused")

    def resume(self):
        """Resume trading"""
        self.status = "RUNNING"
        self.db.update_bot(self.pair, status="RUNNING")
        logger.info(f"[{self.pair}] Resumed")

    def kill(self):
        """Kill this bot - close all positions and stop trading"""
        self.status = "KILLED"

        # Close all open positions
        open_trades = self.db.get_open_trades(pair=self.pair)
        for trade in open_trades:
            # Get current price
            try:
                ticker = self.client.get_symbol_ticker(symbol=self.pair)
                current_price = float(ticker['price'])
                self.close_position(trade['id'], current_price, 'BOT_KILLED')
            except Exception as e:
                logger.error(f"[{self.pair}] Failed to close position on kill: {e}")

        self.db.kill_bot(self.pair, "Killed by swarm manager")
        logger.warning(f"[{self.pair}] BOT KILLED")
