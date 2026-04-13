"""
Learning Loop - Per-Bot Adaptation
Analyzes wins/losses, adjusts agent weights independently for each bot.
"""

import logging
import json
from leverage_manager import calculate_leverage, format_leverage_status

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class LearningLoop:
    def __init__(self, db, config):
        self.db = db
        self.config = config

    def analyze_signal_performance(self, trades: list) -> dict:
        """
        Analyze which agent combinations predicted winning LONG trades
        AND which predicted winning SHORT trades separately.
        """
        long_wins = [t for t in trades if t.get('direction') == 'LONG' and t.get('pnl_usd', 0) > 0]
        long_losses = [t for t in trades if t.get('direction') == 'LONG' and t.get('pnl_usd', 0) <= 0]
        short_wins = [t for t in trades if t.get('direction') == 'SHORT' and t.get('pnl_usd', 0) > 0]
        short_losses = [t for t in trades if t.get('direction') == 'SHORT' and t.get('pnl_usd', 0) <= 0]

        total_trades = len(trades)
        total_wins = len(long_wins) + len(short_wins)
        win_rate = total_wins / total_trades if total_trades > 0 else 0

        long_total = len(long_wins) + len(long_losses)
        short_total = len(short_wins) + len(short_losses)

        return {
            "total_trades": total_trades,
            "win_rate": win_rate,
            "long_win_rate": len(long_wins) / max(long_total, 1),
            "short_win_rate": len(short_wins) / max(short_total, 1),
            "long_trades": long_total,
            "short_trades": short_total
        }

    def run_for_bot(self, pair):
        """Run learning for a specific bot"""
        logger.info(f"[LEARN-{pair}] Starting learning cycle")

        # Get bot data
        bot_data = self.db.get_bot(pair)
        if not bot_data:
            return

        # Need minimum trades to learn
        if bot_data['total_trades'] < 20:
            logger.info(f"[LEARN-{pair}] Insufficient trades ({bot_data['total_trades']}) - skipping")
            return

        # Get last 7 days of trades
        trades = self.db.get_trade_history(pair=pair, limit=100)

        if len(trades) < 10:
            logger.info(f"[LEARN-{pair}] Not enough recent trades - skipping")
            return

        # Analyze LONG and SHORT performance separately
        perf = self.analyze_signal_performance(trades)
        logger.info(f"[LEARN-{pair}] Performance: {perf['total_trades']} trades | "
                   f"Overall: {perf['win_rate']:.1%} | "
                   f"LONG: {perf['long_win_rate']:.1%} ({perf['long_trades']} trades) | "
                   f"SHORT: {perf['short_win_rate']:.1%} ({perf['short_trades']} trades)")

        # Analyze which agents predicted wins vs losses
        agent_performance = {
            'technical': {'correct': 0, 'total': 0},
            'orderbook': {'correct': 0, 'total': 0},
            'onchain': {'correct': 0, 'total': 0},
            'sentiment': {'correct': 0, 'total': 0},
            'macro': {'correct': 0, 'total': 0}
        }

        for trade in trades:
            # Get signal that led to this trade
            # For simplicity, use current weights - in production would fetch historical signal
            for agent in agent_performance:
                agent_performance[agent]['total'] += 1
                # Winning trade = agent was correct
                if trade.get('pnl_usd', 0) > 0:
                    agent_performance[agent]['correct'] += 1

        # Calculate predictive accuracy
        accuracies = {}
        for agent, perf in agent_performance.items():
            if perf['total'] > 0:
                accuracies[agent] = perf['correct'] / perf['total']
            else:
                accuracies[agent] = 0.5  # Neutral

        # Get current weights
        current_weights = json.loads(bot_data['agent_weights'])

        # Calculate new weights based on accuracy
        avg_accuracy = sum(accuracies.values()) / len(accuracies)
        new_weights = {}

        for agent in current_weights:
            if avg_accuracy > 0:
                # Weight proportional to predictive accuracy
                calculated_weight = accuracies[agent] / avg_accuracy * 0.20  # Base weight
            else:
                calculated_weight = 0.20

            # Gradual change: 70% old + 30% new (prevents wild swings)
            new_weight = current_weights[agent] * 0.7 + calculated_weight * 0.3

            # Apply constraints: min 0.05, max 0.50
            new_weight = max(0.05, min(0.50, new_weight))
            new_weights[agent] = new_weight

        # Normalize to sum to 1.0
        total_weight = sum(new_weights.values())
        new_weights = {k: round(v / total_weight, 3) for k, v in new_weights.items()}

        # Calculate new leverage based on win rate
        new_leverage = calculate_leverage(pair, perf['win_rate'], perf['total_trades'])

        # Update bot with new weights and leverage
        self.db.update_bot(
            pair,
            agent_weights=json.dumps(new_weights),
            leverage=new_leverage,
            win_rate=round(perf['win_rate'], 4)
        )

        # Log leverage status
        logger.info(f"[LEVERAGE] {format_leverage_status(pair, perf['win_rate'], new_leverage, perf['total_trades'])}")

        # Save version history
        self.db.save_model_version(
            pair=pair,
            version=bot_data['weeks_active'] + 1,
            old_weights=current_weights,
            new_weights=new_weights,
            win_rate=bot_data['win_rate'],
            trades=len(trades),
            notes=f"Accuracies: {accuracies}"
        )

        # Increment weeks active
        self.db.update_bot(pair, weeks_active=bot_data['weeks_active'] + 1)

        logger.info(f"[LEARN-{pair}] Weights updated | "
                   f"Win rate: {bot_data['win_rate']:.1%} | "
                   f"Accuracies: {accuracies}")
        logger.info(f"[LEARN-{pair}] Old: {current_weights}")
        logger.info(f"[LEARN-{pair}] New: {new_weights}")

    def run_for_all_bots(self):
        """Run learning for all bots"""
        logger.info("\n" + "="*80)
        logger.info("🧠 WEEKLY LEARNING LOOP")
        logger.info("="*80)

        bots = self.db.get_all_bots()

        for bot in bots:
            if bot['status'] == 'RUNNING':
                self.run_for_bot(bot['pair'])

        logger.info("="*80)
        logger.info("✅ LEARNING COMPLETE")
        logger.info("="*80 + "\n")
