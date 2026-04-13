"""
Swarm Manager
Dynamically creates, monitors, and destroys bot instances.
Schedules all swarm operations.
"""

import concurrent.futures
import time
import logging
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from datetime import datetime

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class SwarmManager:
    def __init__(self, config, db, client, paper_engine, ws_manager):
        self.config = config
        self.db = db
        self.client = client
        self.paper_engine = paper_engine
        self.ws_manager = ws_manager
        self.bots = {}  # {pair: BotInstance}
        self.scheduler = BackgroundScheduler()

        logger.info("[SWARM] Manager initialized")

    def initialize(self):
        """Create a bot for each trading pair"""
        capital_per_bot = self.config.capital_per_bot

        for pair in self.config.TRADING_PAIRS:
            self._create_bot(pair, capital_per_bot)

        logger.info(f"[SWARM] ✓ {len(self.bots)} bots spawned | Capital per bot: ${capital_per_bot:.2f}")

    def _create_bot(self, pair: str, capital: float):
        """Create and register a single bot"""
        from bot_instance import BotInstance

        bot = BotInstance(
            pair, capital, self.config, self.db,
            self.client, self.paper_engine, self.ws_manager
        )
        self.bots[pair] = bot

        # Create or update in database
        existing = self.db.get_bot(pair)
        if not existing:
            self.db.create_bot(pair, capital)

        logger.info(f"[SWARM] Bot spawned: {pair} | ${capital:.2f}")

    def run_all_cycles(self):
        """Run trading cycle for all active bots in parallel"""
        logger.info("\n" + "="*80)
        logger.info("🔄 SWARM CYCLE STARTING")
        logger.info("="*80)

        active_bots = [(pair, bot) for pair, bot in self.bots.items() if bot.status == 'RUNNING']

        if not active_bots:
            logger.warning("[SWARM] No active bots to run")
            return

        # Run in parallel with max 20 workers, stagger to avoid API rate limits
        with concurrent.futures.ThreadPoolExecutor(max_workers=min(len(active_bots), 20)) as executor:
            futures = []
            for i, (pair, bot) in enumerate(active_bots):
                # Stagger bot starts by 0.3 seconds to spread API calls
                time.sleep(0.3)
                future = executor.submit(bot.run_cycle)
                futures.append((pair, future))

            # Wait for all to complete
            for pair, future in futures:
                try:
                    future.result()
                except Exception as e:
                    logger.error(f"[SWARM] Bot {pair} cycle failed: {e}")

        logger.info("="*80)
        logger.info("✅ SWARM CYCLE COMPLETE")
        logger.info("="*80 + "\n")

    def check_kill_conditions(self):
        """Check if any bots should be killed due to poor performance"""
        logger.info("[SWARM] Checking kill conditions...")

        killed_count = 0

        for pair, bot in self.bots.items():
            if bot.status != 'RUNNING':
                continue

            bot_data = self.db.get_bot(pair)
            if not bot_data:
                continue

            # Kill condition 1: Poor win rate after sufficient data
            if (bot_data['total_trades'] >= 50 and
                bot_data['weeks_active'] >= 2 and
                bot_data['win_rate'] < self.config.MIN_BOT_WIN_RATE):

                logger.warning(f"[SWARM] 💀 Killing {pair}: Win rate {bot_data['win_rate']:.1%} "
                              f"below threshold {self.config.MIN_BOT_WIN_RATE:.1%}")
                bot.kill()
                killed_count += 1

            # Kill condition 2: Excessive drawdown
            elif bot_data['capital_current'] < bot_data['capital_peak'] * (1 - self.config.MAX_DRAWDOWN_PCT):
                drawdown = (bot_data['capital_peak'] - bot_data['capital_current']) / bot_data['capital_peak']
                logger.warning(f"[SWARM] 💀 Killing {pair}: Drawdown {drawdown:.1%} "
                              f"exceeds max {self.config.MAX_DRAWDOWN_PCT:.1%}")
                bot.kill()
                killed_count += 1

        if killed_count > 0:
            logger.warning(f"[SWARM] ⚰️  {killed_count} bots killed this check")
        else:
            logger.info("[SWARM] ✓ All bots healthy")

    def check_bot_health(self):
        """Check if any bots are stuck and need restarting"""
        for pair, bot in self.bots.items():
            if bot.status != 'RUNNING':
                continue

            bot_data = self.db.get_bot(pair)
            if not bot_data:
                continue

            # Check if bot hasn't run in 30 minutes
            last_active = datetime.fromisoformat(bot_data['last_active'])
            minutes_since = (datetime.now() - last_active).total_seconds() / 60

            if minutes_since > 30:
                logger.warning(f"[SWARM] ⚠️  Bot {pair} stuck (last active: {minutes_since:.0f}min ago) - restarting")
                # Pause and resume to reset
                bot.pause()
                bot.resume()

    def start_scheduler(self):
        """Start the APScheduler for swarm operations"""

        # Main swarm cycle - 3 minutes always
        interval = 3
        self.scheduler.add_job(
            self.run_all_cycles,
            'interval',
            minutes=interval,
            id='swarm_cycle',
            next_run_time=datetime.now()  # Run immediately
        )
        logger.info(f"[SCHEDULER] ✓ Cycle frequency: every 3 minutes (3m candles)")

        # Kill check every hour
        self.scheduler.add_job(
            self.check_kill_conditions,
            'interval',
            hours=1,
            id='kill_check'
        )
        logger.info("[SCHEDULER] ✓ Kill check scheduled (every 1 hour)")

        # Health check every 30 minutes
        self.scheduler.add_job(
            self.check_bot_health,
            'interval',
            minutes=30,
            id='health_check'
        )
        logger.info("[SCHEDULER] ✓ Health check scheduled (every 30 min)")

        self.scheduler.start()
        logger.info("[SCHEDULER] ✅ Scheduler started")

    def add_pair(self, pair: str) -> bool:
        """Dynamically add a new trading pair"""
        if pair in self.bots:
            logger.warning(f"[SWARM] Pair {pair} already exists")
            return False

        # Allocate minimum capital
        min_capital = self.config.TOTAL_CAPITAL * self.config.MIN_CAPITAL_PER_BOT_PCT
        self._create_bot(pair, min_capital)

        logger.info(f"[SWARM] ✓ Pair {pair} added | Capital: ${min_capital:.2f}")
        return True

    def remove_pair(self, pair: str) -> bool:
        """Remove a trading pair from the swarm"""
        if pair not in self.bots:
            logger.warning(f"[SWARM] Pair {pair} not found")
            return False

        # Kill the bot (closes positions, updates DB)
        self.bots[pair].kill()

        # Remove from swarm
        del self.bots[pair]

        logger.info(f"[SWARM] ✓ Pair {pair} removed")
        return True

    def get_bot(self, pair: str):
        """Get a specific bot instance"""
        return self.bots.get(pair)

    def get_all_bots(self):
        """Get all bot instances"""
        return self.bots

    def get_swarm_status(self) -> dict:
        """Get overall swarm status"""
        return {
            "total_bots": len(self.bots),
            "running": sum(1 for b in self.bots.values() if b.status == 'RUNNING'),
            "paused": sum(1 for b in self.bots.values() if b.status == 'PAUSED'),
            "killed": sum(1 for b in self.bots.values() if b.status == 'KILLED'),
            "pairs": list(self.bots.keys())
        }

    def pause_all(self):
        """Pause all bots"""
        for bot in self.bots.values():
            if bot.status == 'RUNNING':
                bot.pause()
        logger.info("[SWARM] All bots paused")

    def resume_all(self):
        """Resume all bots"""
        for bot in self.bots.values():
            if bot.status == 'PAUSED':
                bot.resume()
        logger.info("[SWARM] All bots resumed")

    def shutdown(self):
        """Gracefully shutdown the swarm"""
        logger.info("[SWARM] Shutting down...")

        # Stop scheduler
        if self.scheduler.running:
            self.scheduler.shutdown()

        # Pause all bots
        self.pause_all()

        logger.info("[SWARM] ✓ Shutdown complete")
