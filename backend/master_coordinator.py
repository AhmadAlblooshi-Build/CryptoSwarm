"""
Master Coordinator
Sits above all bots. Makes weekly capital decisions. Detects cross-swarm macro signals.
"""

import logging
from datetime import datetime

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class MasterCoordinator:
    def __init__(self, swarm_manager, db, config, ws_manager):
        self.swarm = swarm_manager
        self.db = db
        self.config = config
        self.ws_manager = ws_manager

        logger.info("[COORDINATOR] Initialized")

    def weekly_rebalance(self):
        """
        Reallocate capital weekly based on Sharpe ratio
        Winners get more capital, losers get less
        """
        logger.info("\n" + "="*80)
        logger.info("💰 WEEKLY CAPITAL REBALANCE")
        logger.info("="*80)

        bots = self.db.get_all_bots()
        total_capital = self.config.TOTAL_CAPITAL
        sharpe_scores = {}

        # Calculate Sharpe ratio for each bot
        for bot in bots:
            pair = bot['pair']

            # Need at least 10 trades to calculate meaningful Sharpe
            if bot['total_trades'] < 10:
                sharpe_scores[pair] = 0
                logger.info(f"[{pair}] Insufficient trades ({bot['total_trades']}) - Sharpe: 0")
                continue

            # Get daily performance for last 7 days
            daily_perf = self.db.get_daily_performance(pair, days=7)

            if not daily_perf:
                sharpe_scores[pair] = 0
                logger.info(f"[{pair}] No daily performance data - Sharpe: 0")
                continue

            # Calculate Sharpe ratio
            returns = [d['pnl_pct'] for d in daily_perf if d['pnl_pct'] is not None]
            if len(returns) < 3:
                sharpe_scores[pair] = 0
                continue

            avg_return = sum(returns) / len(returns)
            variance = sum((r - avg_return)**2 for r in returns) / len(returns)
            std_dev = variance ** 0.5

            # Sharpe = avg_return / std_dev (simplified, no risk-free rate)
            sharpe = avg_return / (std_dev + 0.001)  # Add small value to avoid division by zero
            sharpe_scores[pair] = sharpe

            logger.info(f"[{pair}] Sharpe: {sharpe:.3f} | Avg Return: {avg_return:.2f}% | StdDev: {std_dev:.2f}%")

        # Separate positive and negative Sharpe bots
        positive_sharpe = {p: s for p, s in sharpe_scores.items() if s > 0}
        total_positive_sharpe = sum(positive_sharpe.values()) or 1  # Avoid division by zero

        # Calculate allocations
        min_cap = total_capital * self.config.MIN_CAPITAL_PER_BOT_PCT
        max_cap = total_capital * self.config.MAX_CAPITAL_PER_BOT_PCT
        allocations = {}

        for pair in sharpe_scores:
            if sharpe_scores[pair] <= 0:
                # Negative/zero Sharpe → minimum capital
                allocations[pair] = min_cap
            else:
                # Positive Sharpe → proportional allocation
                share = positive_sharpe[pair] / total_positive_sharpe
                allocated = min_cap + (total_capital - min_cap * len(sharpe_scores)) * share
                allocations[pair] = max(min_cap, min(max_cap, allocated))

        # Normalize so total sums to TOTAL_CAPITAL
        actual_total = sum(allocations.values())
        if actual_total > 0:
            scale = total_capital / actual_total
            allocations = {p: round(v * scale, 2) for p, v in allocations.items()}

        # Apply allocations to each bot
        for pair, amount in allocations.items():
            if pair in self.swarm.bots:
                old_amount = self.swarm.bots[pair].capital
                self.swarm.bots[pair].update_capital(amount)
                change = amount - old_amount
                logger.info(f"[{pair}] ${old_amount:.2f} → ${amount:.2f} ({change:+.2f})")

        # Save to database
        self.db.save_allocation(allocations, total_capital, "Weekly Sharpe rebalance")

        logger.info("="*80)
        logger.info(f"✅ REBALANCE COMPLETE | {len(allocations)} bots | Total: ${total_capital:.2f}")
        logger.info("="*80 + "\n")

    def check_cross_swarm_signal(self):
        """
        Detect if the swarm is in agreement (macro signal)
        If 65%+ bots agree on LONG or SHORT → macro signal
        """
        decisions = {}

        # Get current signal from all running bots
        for pair, bot in self.swarm.bots.items():
            if bot.status == 'RUNNING':
                bot_data = self.db.get_bot(pair)
                if bot_data:
                    decisions[pair] = bot_data['current_signal']

        total_bots = len(decisions)
        if total_bots == 0:
            return

        # Count votes
        long_count = sum(1 for d in decisions.values() if d == 'LONG')
        short_count = sum(1 for d in decisions.values() if d == 'SHORT')

        long_pct = long_count / total_bots
        short_pct = short_count / total_bots

        # Check for macro signals
        if long_pct >= self.config.CROSS_SWARM_THRESHOLD:
            # BULLISH macro signal
            self.db.save_macro_signal('BULLISH', long_pct, long_count, total_bots, 'Alert broadcast')

            if self.ws_manager:
                self.ws_manager.broadcast_macro_signal('BULLISH', long_pct, long_count, total_bots)

            logger.warning(f"\n{'='*80}")
            logger.warning(f"🟢 MACRO BULLISH SIGNAL — {long_count}/{total_bots} bots agree ({long_pct:.0%})")
            logger.warning(f"{'='*80}\n")

        elif short_pct >= self.config.CROSS_SWARM_THRESHOLD:
            # BEARISH macro signal
            self.db.save_macro_signal('BEARISH', short_pct, short_count, total_bots, 'Alert broadcast')

            if self.ws_manager:
                self.ws_manager.broadcast_macro_signal('BEARISH', short_pct, short_count, total_bots)

            logger.warning(f"\n{'='*80}")
            logger.warning(f"🔴 MACRO BEARISH SIGNAL — {short_count}/{total_bots} bots agree ({short_pct:.0%})")
            logger.warning(f"{'='*80}\n")

    def generate_weekly_report(self):
        """Generate comprehensive weekly performance report"""
        logger.info("\n" + "="*80)
        logger.info("📊 WEEKLY SWARM REPORT")
        logger.info("="*80)

        # Get all bots
        bots = self.db.get_all_bots()

        # Calculate totals
        total_pnl = sum(b['total_pnl_usd'] for b in bots)
        total_trades = sum(b['total_trades'] for b in bots)
        avg_win_rate = sum(b['win_rate'] for b in bots) / len(bots) if bots else 0

        logger.info(f"Total Swarm P&L: ${total_pnl:.2f}")
        logger.info(f"Total Trades: {total_trades}")
        logger.info(f"Average Win Rate: {avg_win_rate:.1%}")

        # Best performing bot
        if bots:
            best_bot = max(bots, key=lambda b: b['total_pnl_usd'])
            logger.info(f"\n🏆 Best Bot: {best_bot['pair']} | "
                       f"P&L: ${best_bot['total_pnl_usd']:.2f} | "
                       f"Win Rate: {best_bot['win_rate']:.1%} | "
                       f"Sharpe: {best_bot['sharpe_ratio']:.3f}")

            # Worst performing bot
            worst_bot = min(bots, key=lambda b: b['total_pnl_usd'])
            logger.info(f"💀 Worst Bot: {worst_bot['pair']} | "
                       f"P&L: ${worst_bot['total_pnl_usd']:.2f} | "
                       f"Win Rate: {worst_bot['win_rate']:.1%} | "
                       f"Sharpe: {worst_bot['sharpe_ratio']:.3f}")

        # Killed bots
        killed = [b for b in bots if b['status'] == 'KILLED']
        if killed:
            logger.info(f"\n⚰️  Bots Killed This Week: {len(killed)}")
            for bot in killed:
                logger.info(f"  - {bot['pair']}")

        # Cross-swarm signals
        macro_signals = self.db.get_recent_macro_signals(hours=168)  # Last 7 days
        if macro_signals:
            logger.info(f"\n🎯 Macro Signals This Week: {len(macro_signals)}")
            for signal in macro_signals[:5]:  # Show last 5
                logger.info(f"  - {signal['direction']}: {signal['agreement_pct']:.0%} agreement "
                          f"({signal['bots_agreeing']}/{signal['bots_total']} bots)")

        logger.info("="*80 + "\n")
