"""
Reinforcement Learning Layer
Treats each trade as an experience: (state, action, reward)

State: all signal values at time of trade entry
Action: LONG or SHORT
Reward: P&L normalized to position size

Over time, builds a model of which states produce positive rewards.
Uses simple but effective approach: pattern frequency analysis
with exponential decay to weight recent experiences more.

Why not a neural network?
- Neural networks need thousands of trades to converge
- We may not have enough data initially
- Simple frequency analysis works better with small datasets
- Can be upgraded to neural network later when data is sufficient
"""

import json
import math
from datetime import datetime, timedelta
from database import Database
from config import config


class ReinforcementLearner:
    def __init__(self, db: Database):
        self.db = db
        self.decay_factor = 0.95  # Recent trades weighted more heavily

    def record_trade_context(self, trade_id: int, pair: str, direction: str,
                              signal_snapshot: dict, confidence: int):
        """
        Record the full context at time of trade entry.
        Called immediately when a trade opens.
        """
        try:
            context = {
                "trade_id": trade_id,
                "pair": pair,
                "direction": direction,
                "confidence": confidence,
                "timestamp": datetime.now().isoformat(),
                "signals": signal_snapshot,
                # Derived features for pattern matching
                "features": self._extract_features(signal_snapshot, pair, direction)
            }

            self.db.save_rl_context(trade_id, json.dumps(context))

        except Exception as e:
            print(f"[RL] Failed to record context: {e}")

    def _extract_features(self, signals: dict, pair: str, direction: str) -> dict:
        """
        Extract higher-level features from raw signals.
        These are the patterns we want to learn from.
        """
        MEME_COINS = ['PEPEUSDT', 'WIFUSDT', 'DOGEUSDT', 'BONKUSDT', 'SHIBUSDT']

        tech_score = signals.get('technical', {}).get('score', 0) if isinstance(signals.get('technical'), dict) else 0
        ob_score = signals.get('orderbook', {}).get('score', 0) if isinstance(signals.get('orderbook'), dict) else 0
        oc_score = signals.get('onchain', {}).get('score', 0) if isinstance(signals.get('onchain'), dict) else 0
        sent_score = signals.get('sentiment', {}).get('score', 0) if isinstance(signals.get('sentiment'), dict) else 0
        macro_score = signals.get('macro', {}).get('score', 0) if isinstance(signals.get('macro'), dict) else 0

        # Feature: agent consensus strength
        all_scores = [tech_score, ob_score, oc_score, sent_score, macro_score]
        if direction == 'LONG':
            consensus = sum(1 for s in all_scores if s > 20)
        else:
            consensus = sum(1 for s in all_scores if s < -20)

        # Feature: signal alignment
        max_score = max(all_scores) if all_scores else 0
        min_score = min(all_scores) if all_scores else 0
        signal_spread = max_score - min_score  # High spread = disagreement

        # Feature: time of day (crypto has time-of-day patterns)
        hour = datetime.now().hour
        time_bucket = (
            "ASIAN" if 0 <= hour < 8 else
            "EUROPEAN" if 8 <= hour < 14 else
            "US_OPEN" if 14 <= hour < 17 else
            "US_AFTERNOON" if 17 <= hour < 21 else
            "LATE"
        )

        # Feature: is this a meme coin
        is_meme = pair in MEME_COINS

        # Feature: dominant agent
        agent_map = {
            'technical': tech_score,
            'orderbook': ob_score,
            'onchain': oc_score,
            'sentiment': sent_score,
            'macro': macro_score
        }
        dominant_agent = max(agent_map, key=lambda k: abs(agent_map[k]))

        return {
            "consensus_count": consensus,
            "signal_spread": round(signal_spread, 1),
            "time_bucket": time_bucket,
            "hour": hour,
            "is_meme_coin": is_meme,
            "dominant_agent": dominant_agent,
            "tech_score_bucket": self._bucket_score(tech_score),
            "ob_score_bucket": self._bucket_score(ob_score),
            "oc_score_bucket": self._bucket_score(oc_score),
            "sent_score_bucket": self._bucket_score(sent_score),
            "macro_score_bucket": self._bucket_score(macro_score),
        }

    def _bucket_score(self, score: int) -> str:
        """Convert a score to a categorical bucket for pattern matching"""
        if score >= 70:
            return "VERY_HIGH"
        elif score >= 40:
            return "HIGH"
        elif score >= 15:
            return "MILD_POS"
        elif score <= -70:
            return "VERY_LOW"
        elif score <= -40:
            return "LOW"
        elif score <= -15:
            return "MILD_NEG"
        else:
            return "NEUTRAL"

    def process_trade_result(self, trade_id: int, pnl_usd: float, pnl_pct: float,
                              hold_minutes: int, close_reason: str):
        """
        Process the result of a closed trade.
        Calculate reward signal and store for learning.
        """
        try:
            # Reward signal: normalized P&L
            # Win = positive reward, Loss = negative reward
            # Scale by hold time — faster profits are worth more
            time_factor = max(0.5, 1.0 - (hold_minutes / 30))  # Faster = higher reward

            if pnl_pct > 0:
                reward = min(1.0, pnl_pct * 10) * time_factor  # Cap at 1.0
            else:
                reward = max(-1.0, pnl_pct * 10)  # Cap at -1.0

            self.db.update_rl_context(trade_id, reward, pnl_usd, hold_minutes, close_reason)

        except Exception as e:
            print(f"[RL] Failed to process result: {e}")

    def analyze_patterns(self, pair: str = None, lookback_days: int = 30) -> dict:
        """
        Analyze accumulated experiences to find winning patterns.
        Called by learning loop every 6 hours.

        Returns:
        - Best performing feature combinations
        - Time of day patterns
        - Agent weight recommendations
        - Patterns to avoid
        """
        try:
            experiences = self.db.get_rl_experiences(pair=pair, days=lookback_days)

            if len(experiences) < 20:
                return {"status": "insufficient_data", "count": len(experiences)}

            # Analyze time of day patterns
            time_patterns = {}
            consensus_patterns = {}
            agent_patterns = {}

            for exp in experiences:
                if not exp.get('context'):
                    continue

                try:
                    context = json.loads(exp['context']) if isinstance(exp['context'], str) else exp['context']
                    features = context.get('features', {})
                    reward = exp.get('reward', 0)

                    # Apply decay — recent experiences worth more
                    days_ago = (datetime.now() - datetime.fromisoformat(context.get('timestamp', datetime.now().isoformat()))).days
                    decay_weight = self.decay_factor ** days_ago
                    weighted_reward = reward * decay_weight

                    # Time of day pattern
                    time_bucket = features.get('time_bucket', 'UNKNOWN')
                    if time_bucket not in time_patterns:
                        time_patterns[time_bucket] = {'total_reward': 0, 'count': 0}
                    time_patterns[time_bucket]['total_reward'] += weighted_reward
                    time_patterns[time_bucket]['count'] += 1

                    # Consensus pattern
                    consensus = str(features.get('consensus_count', 0))
                    if consensus not in consensus_patterns:
                        consensus_patterns[consensus] = {'total_reward': 0, 'count': 0}
                    consensus_patterns[consensus]['total_reward'] += weighted_reward
                    consensus_patterns[consensus]['count'] += 1

                    # Dominant agent pattern
                    dominant = features.get('dominant_agent', 'unknown')
                    if dominant not in agent_patterns:
                        agent_patterns[dominant] = {'total_reward': 0, 'count': 0}
                    agent_patterns[dominant]['total_reward'] += weighted_reward
                    agent_patterns[dominant]['count'] += 1

                except:
                    continue

            # Calculate average rewards
            time_avg = {
                k: v['total_reward'] / max(v['count'], 1)
                for k, v in time_patterns.items()
                if v['count'] >= 3
            }

            consensus_avg = {
                k: v['total_reward'] / max(v['count'], 1)
                for k, v in consensus_patterns.items()
                if v['count'] >= 3
            }

            agent_avg = {
                k: v['total_reward'] / max(v['count'], 1)
                for k, v in agent_patterns.items()
                if v['count'] >= 5
            }

            # Best and worst conditions
            best_time = max(time_avg, key=time_avg.get) if time_avg else None
            worst_time = min(time_avg, key=time_avg.get) if time_avg else None
            best_consensus = max(consensus_avg, key=consensus_avg.get) if consensus_avg else None
            most_predictive_agent = max(agent_avg, key=agent_avg.get) if agent_avg else None

            # Generate agent weight recommendations
            weight_recommendations = self._generate_weight_recommendations(agent_avg)

            insights = {
                "status": "success",
                "experiences_analyzed": len(experiences),
                "best_time_of_day": best_time,
                "worst_time_of_day": worst_time,
                "best_consensus_level": best_consensus,
                "most_predictive_agent": most_predictive_agent,
                "time_patterns": time_avg,
                "agent_patterns": agent_avg,
                "weight_recommendations": weight_recommendations,
            }

            # Log key insights
            print(f"\n[RL] Pattern Analysis for {pair or 'ALL PAIRS'}:")
            if best_time:
                print(f"[RL] Best trading time: {best_time} (avg reward: {time_avg.get(best_time, 0):.3f})")
            if worst_time:
                print(f"[RL] Avoid trading: {worst_time} (avg reward: {time_avg.get(worst_time, 0):.3f})")
            if most_predictive_agent:
                print(f"[RL] Most predictive agent: {most_predictive_agent}")

            return insights

        except Exception as e:
            print(f"[RL] Analysis error: {e}")
            return {"status": "error", "error": str(e)}

    def _generate_weight_recommendations(self, agent_avg: dict) -> dict:
        """
        Generate agent weight recommendations based on RL insights.
        Agents that lead to positive rewards get higher weights.
        """
        if not agent_avg:
            return {}

        # Normalize rewards to 0-1 range
        min_reward = min(agent_avg.values())
        max_reward = max(agent_avg.values())
        reward_range = max_reward - min_reward

        if reward_range == 0:
            return {}

        normalized = {
            agent: (reward - min_reward) / reward_range
            for agent, reward in agent_avg.items()
        }

        # Convert to weight adjustments
        # Scale so all weights sum to 1.0
        # Agents with higher positive rewards get slightly more weight
        base_weight = 0.20  # Equal weight baseline

        recommendations = {}
        for agent, norm_score in normalized.items():
            # Adjust by up to ±5% from base
            adjustment = (norm_score - 0.5) * 0.10
            recommendations[agent] = round(base_weight + adjustment, 4)

        # Normalize to sum to 1.0
        total = sum(recommendations.values())
        if total > 0:
            recommendations = {k: round(v / total, 4) for k, v in recommendations.items()}

        return recommendations

    def run_for_swarm(self, swarm_manager):
        """
        Run RL analysis for all bots in the swarm.
        Called every 6 hours alongside the learning loop.
        """
        print("\n[RL] Starting reinforcement learning analysis...")

        # Global analysis across all pairs
        global_insights = self.analyze_patterns(pair=None, lookback_days=14)

        if global_insights.get('status') == 'success':
            global_weights = global_insights.get('weight_recommendations', {})

            # Per-pair analysis and weight updates
            for pair, bot in swarm_manager.bots.items():
                try:
                    pair_insights = self.analyze_patterns(pair=pair, lookback_days=7)

                    if pair_insights.get('status') == 'success':
                        pair_weights = pair_insights.get('weight_recommendations', {})

                        if pair_weights:
                            # Blend global and pair-specific insights (70% pair, 30% global)
                            blended_weights = {}
                            all_agents = set(list(pair_weights.keys()) + list(global_weights.keys()))

                            for agent in all_agents:
                                pair_w = pair_weights.get(agent, 0.20)
                                global_w = global_weights.get(agent, 0.20)
                                blended_weights[agent] = round(pair_w * 0.70 + global_w * 0.30, 4)

                            # Normalize
                            total = sum(blended_weights.values())
                            if total > 0:
                                blended_weights = {k: round(v/total, 4) for k, v in blended_weights.items()}

                            # Apply constraints (min 0.05, max 0.45 per agent)
                            blended_weights = {
                                k: max(0.05, min(0.45, v))
                                for k, v in blended_weights.items()
                            }

                            # Renormalize after constraints
                            total = sum(blended_weights.values())
                            if total > 0:
                                blended_weights = {k: round(v/total, 4) for k, v in blended_weights.items()}

                            # Update bot weights (blended with existing weights 50/50)
                            current_weights = bot.weights
                            final_weights = {}
                            for agent in current_weights:
                                current = current_weights.get(agent, 0.20)
                                rl_suggested = blended_weights.get(agent, current)
                                final_weights[agent] = round(current * 0.50 + rl_suggested * 0.50, 4)

                            # Normalize final
                            total = sum(final_weights.values())
                            if total > 0:
                                final_weights = {k: round(v/total, 4) for k, v in final_weights.items()}

                            bot.update_weights(final_weights)
                            print(f"[RL] {pair}: weights updated from RL insights")

                except Exception as e:
                    print(f"[RL] Error for {pair}: {e}")

        print("[RL] Reinforcement learning cycle complete.\n")
