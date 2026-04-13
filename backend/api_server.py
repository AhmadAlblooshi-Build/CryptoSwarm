"""
Swarm API Server
FastAPI + WebSocket for swarm-specific endpoints and real-time updates
"""

import asyncio
import logging
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from datetime import datetime, timedelta
from typing import Dict, List
import json
from config import config

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="Crypto Swarm API", version="1.0.0")

# CORS - allow both 5173 and 5174
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:5174", "http://127.0.0.1:5173", "http://127.0.0.1:5174"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class WebSocketManager:
    def __init__(self):
        self.active_connections: List[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)
        logger.info(f"[WS] Client connected | Total: {len(self.active_connections)}")

    def disconnect(self, websocket: WebSocket):
        self.active_connections.remove(websocket)
        logger.info(f"[WS] Client disconnected | Total: {len(self.active_connections)}")

    async def broadcast(self, message: dict):
        """Broadcast message to all connected clients"""
        for connection in self.active_connections:
            try:
                await connection.send_json(message)
            except Exception as e:
                logger.error(f"[WS] Broadcast error: {e}")

    async def broadcast_bot_update(self, pair: str, bot_data: dict):
        """Broadcast bot status update"""
        # Parse JSON string fields before broadcasting
        try:
            if isinstance(bot_data.get('agent_weights'), str):
                bot_data['agent_weights'] = json.loads(bot_data['agent_weights'])
        except:
            bot_data['agent_weights'] = {}

        try:
            if isinstance(bot_data.get('agent_scores'), str):
                bot_data['agent_scores'] = json.loads(bot_data['agent_scores'])
        except:
            bot_data['agent_scores'] = {}

        await self.broadcast({
            "type": "bot_update",
            "pair": pair,
            "data": bot_data,
            "timestamp": datetime.now().isoformat()
        })

    async def broadcast_trade(self, trade_data: dict):
        """Broadcast new trade"""
        await self.broadcast({
            "type": "trade",
            "data": trade_data,
            "timestamp": datetime.now().isoformat()
        })

    async def broadcast_signal(self, signal_data: dict):
        """Broadcast new signal"""
        await self.broadcast({
            "type": "signal",
            "data": signal_data,
            "timestamp": datetime.now().isoformat()
        })

    async def broadcast_macro_signal(self, direction: str, agreement_pct: float, bots_agreeing: int, bots_total: int):
        """Broadcast cross-swarm macro signal"""
        await self.broadcast({
            "type": "macro_signal",
            "direction": direction,
            "agreement_pct": agreement_pct,
            "bots_agreeing": bots_agreeing,
            "bots_total": bots_total,
            "timestamp": datetime.now().isoformat()
        })

    async def broadcast_capital_allocation(self, allocations: dict):
        """Broadcast capital rebalance"""
        await self.broadcast({
            "type": "capital_allocation",
            "allocations": allocations,
            "timestamp": datetime.now().isoformat()
        })

    def broadcast_sync(self, message: dict):
        """Synchronous broadcast wrapper for use from non-async threads (e.g., COS bot)"""
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                asyncio.run_coroutine_threadsafe(self.broadcast(message), loop)
            else:
                loop.run_until_complete(self.broadcast(message))
        except RuntimeError:
            # No event loop available - create a new one
            try:
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                loop.run_until_complete(self.broadcast(message))
            except Exception as e:
                logger.error(f"[WS] Sync broadcast error: {e}")

    async def broadcast_cycle_complete(self, pair: str, decision: str, confidence: int, agent_scores: dict, master_score: float):
        """Broadcast cycle completion with full decision data"""
        await self.broadcast({
            "type": "cycle_complete",
            "data": {
                "pair": pair,
                "decision": decision,
                "confidence": confidence,
                "technical": agent_scores.get('technical', 0),
                "orderbook": agent_scores.get('orderbook', 0),
                "onchain": agent_scores.get('onchain', 0),
                "sentiment": agent_scores.get('sentiment', 0),
                "macro": agent_scores.get('macro', 0),
                "master_score": master_score,
                "timestamp": datetime.now().isoformat()
            }
        })


ws_manager = WebSocketManager()

# Global references (set by main.py)
swarm_manager = None
database = None
config = None
cos_bot_instance = None


def init_api(swarm, db, cfg):
    """Initialize API with dependencies"""
    global swarm_manager, database, config
    swarm_manager = swarm
    database = db
    config = cfg
    logger.info("[API] Initialized with swarm dependencies")


def init_cos(cos_bot):
    """Initialize COS bot reference for API endpoints"""
    global cos_bot_instance
    cos_bot_instance = cos_bot
    logger.info("[API] COS bot initialized")


# ==================== SWARM ENDPOINTS ====================

@app.get("/")
async def root():
    return {"status": "online", "service": "Crypto Swarm API"}


@app.get("/api/swarm/status")
async def get_swarm_status():
    """Get overall swarm status"""
    try:
        if not swarm_manager:
            raise HTTPException(status_code=503, detail="Swarm not initialized")

        bots = database.get_all_bots()

        total_pnl = sum(b['total_pnl_usd'] for b in bots)
        total_trades = sum(b['total_trades'] for b in bots)
        avg_win_rate = sum(b['win_rate'] for b in bots) / len(bots) if bots else 0

        return {
            "total_bots": len(bots),
            "running": sum(1 for b in bots if b['status'] == 'RUNNING'),
            "paused": sum(1 for b in bots if b['status'] == 'PAUSED'),
            "killed": sum(1 for b in bots if b['status'] == 'KILLED'),
            "total_capital": config.TOTAL_CAPITAL if config else 5000.0,
            "total_pnl_usd": round(total_pnl, 2),
            "total_trades": total_trades,
            "avg_win_rate": round(avg_win_rate, 4),
            "pairs": [b['pair'] for b in bots],
            "candle_interval": "3m",
            "cycle_minutes": 3,
            "daily_decisions": len(bots) * 480,
            "mode": config.TRADING_MODE if config else "PAPER"
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[API] Status error: {e}")
        return {
            "total_bots": 0,
            "running": 0,
            "paused": 0,
            "killed": 0,
            "total_capital": 0.0,
            "total_pnl_usd": 0.0,
            "total_trades": 0,
            "avg_win_rate": 0.0,
            "pairs": []
        }


@app.get("/api/swarm/bots")
async def get_all_bots():
    """Get all bot instances with details"""
    try:
        if not database:
            raise HTTPException(status_code=503, detail="Database not initialized")

        bots = database.get_all_bots()

        # Enrich with current market data
        for bot in bots:
            try:
                bot['agent_weights'] = json.loads(bot['agent_weights']) if isinstance(bot.get('agent_weights'), str) else bot.get('agent_weights', {})
            except:
                bot['agent_weights'] = {}

        return {"bots": bots}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[API] Bots error: {e}")
        return {"bots": []}


@app.get("/api/swarm/bots/{pair}")
async def get_bot_details(pair: str):
    """Get detailed info for specific bot"""
    if not database:
        raise HTTPException(status_code=503, detail="Database not initialized")

    bot = database.get_bot(pair)
    if not bot:
        raise HTTPException(status_code=404, detail=f"Bot {pair} not found")

    # Get recent trades
    trades = database.get_trade_history(pair=pair, limit=20)

    # Get recent signals
    signals = database.get_recent_signals(pair=pair, hours=24)

    # Parse JSON fields
    bot['agent_weights'] = json.loads(bot['agent_weights'])

    return {
        "bot": bot,
        "recent_trades": trades,
        "recent_signals": signals
    }


@app.get("/api/swarm/trades")
async def get_all_trades(limit: int = 100, pair: str = None, include_open: bool = True):
    """Get trade history across all bots or specific pair (includes open trades by default)"""
    if not database:
        raise HTTPException(status_code=503, detail="Database not initialized")

    trades = database.get_trade_history(pair=pair, limit=limit, include_open=include_open)
    return {"trades": trades, "count": len(trades)}


@app.get("/api/swarm/signals")
async def get_recent_signals(hours: int = 24, pair: str = None):
    """Get recent signals across all bots or specific pair"""
    if not database:
        raise HTTPException(status_code=503, detail="Database not initialized")

    signals = database.get_recent_signals(pair=pair, hours=hours)
    return {"signals": signals, "count": len(signals)}


@app.get("/api/swarm/macro-signals")
async def get_macro_signals(hours: int = 168):  # Last 7 days
    """Get cross-swarm macro signals"""
    if not database:
        raise HTTPException(status_code=503, detail="Database not initialized")

    signals = database.get_recent_macro_signals(hours=hours)
    return {"macro_signals": signals, "count": len(signals)}


@app.get("/api/swarm/allocations")
async def get_capital_allocations():
    """Get capital allocation history"""
    if not database:
        raise HTTPException(status_code=503, detail="Database not initialized")

    allocations = database.get_allocation_history(limit=10)
    return {"allocations": allocations}


@app.get("/api/swarm/performance")
async def get_swarm_performance(days: int = 7):
    """Get aggregated swarm performance"""
    if not database:
        raise HTTPException(status_code=503, detail="Database not initialized")

    bots = database.get_all_bots()

    # Aggregate daily performance across all bots
    daily_data = {}

    for bot in bots:
        perf = database.get_daily_performance(bot['pair'], days=days)
        for day in perf:
            date = day['date']
            if date not in daily_data:
                daily_data[date] = {
                    'date': date,
                    'total_pnl_usd': 0,
                    'total_trades': 0,
                    'bots_active': 0
                }

            daily_data[date]['total_pnl_usd'] += day['pnl_usd'] or 0
            daily_data[date]['total_trades'] += day['trades'] or 0
            daily_data[date]['bots_active'] += 1

    # Convert to list and sort by date
    performance = sorted(daily_data.values(), key=lambda x: x['date'])

    return {"performance": performance}


@app.get("/api/swarm/agent-heatmap")
async def get_agent_heatmap():
    """Get agent scores across all pairs for heatmap visualization"""
    try:
        if not database:
            raise HTTPException(status_code=503, detail="Database not initialized")

        signals = database.get_recent_signals(hours=1)  # Last hour

        # Build heatmap: {pair: {agent: score}}
        heatmap = {}

        # Note: signals have 'bot_pair' not 'pair', and contain all agent scores in one row
        # We need to parse the raw_data JSON to get individual agent scores
        for signal in signals:
            pair = signal.get('bot_pair')
            if not pair:
                continue

            if pair not in heatmap:
                heatmap[pair] = {
                    'technical': signal.get('technical_score', 0),
                    'orderbook': signal.get('orderbook_score', 0),
                    'onchain': signal.get('onchain_score', 0),
                    'sentiment': signal.get('sentiment_score', 0),
                    'macro': signal.get('macro_score', 0)
                }

        return {"heatmap": heatmap}
    except Exception as e:
        logger.error(f"[API] Agent heatmap error: {e}")
        return {"heatmap": {}}


@app.get("/api/leverage/status")
async def get_leverage_status():
    """Get leverage status for all bots"""
    try:
        if not database:
            raise HTTPException(status_code=503, detail="Database not initialized")

        bots = database.get_all_bots()

        leverage_data = []
        for bot in bots:
            pair = bot.get('pair')
            leverage = bot.get('leverage', 1.0)
            win_rate = bot.get('win_rate', 0.0)
            total_trades = bot.get('total_trades', 0)

            # Determine tier
            if leverage >= 5.0:
                tier = "Tier 6 (5x)"
            elif leverage >= 4.0:
                tier = "Tier 5 (4x)"
            elif leverage >= 3.0:
                tier = "Tier 4 (3x)"
            elif leverage >= 2.0:
                tier = "Tier 3 (2x)"
            elif leverage >= 1.5:
                tier = "Tier 2 (1.5x)"
            else:
                tier = "Tier 1 (1x)"

            # Calculate next tier requirement
            next_tier = None
            if leverage < 1.5 and win_rate < 0.52:
                next_tier = f"Need {(0.52 - win_rate)*100:.1f}% more WR for 1.5x"
            elif leverage < 2.0 and win_rate < 0.55:
                next_tier = f"Need {(0.55 - win_rate)*100:.1f}% more WR for 2x"
            elif leverage < 3.0 and win_rate < 0.60:
                next_tier = f"Need {(0.60 - win_rate)*100:.1f}% more WR for 3x"
            elif leverage < 4.0 and win_rate < 0.65:
                next_tier = f"Need {(0.65 - win_rate)*100:.1f}% more WR for 4x"
            elif leverage < 5.0 and win_rate < 0.70:
                next_tier = f"Need {(0.70 - win_rate)*100:.1f}% more WR for 5x"

            leverage_data.append({
                'pair': pair,
                'leverage': leverage,
                'tier': tier,
                'win_rate': round(win_rate, 4),
                'total_trades': total_trades,
                'next_tier': next_tier,
                'leverage_enabled': config.LEVERAGE_ENABLED
            })

        return {"leverage_status": leverage_data}
    except Exception as e:
        logger.error(f"[API] Leverage status error: {e}")
        return {"leverage_status": []}


# ==================== CONTROL ENDPOINTS ====================

@app.post("/api/swarm/pause")
async def pause_swarm():
    """Pause all bots"""
    if not swarm_manager:
        raise HTTPException(status_code=503, detail="Swarm not initialized")

    swarm_manager.pause_all()
    return {"status": "success", "message": "All bots paused"}


@app.post("/api/swarm/pause-all")
async def pause_swarm_all():
    """Pause all bots (alternative endpoint)"""
    if not swarm_manager:
        raise HTTPException(status_code=503, detail="Swarm not initialized")

    swarm_manager.pause_all()
    return {"status": "success", "message": "All bots paused"}


@app.post("/api/swarm/resume")
async def resume_swarm():
    """Resume all bots"""
    if not swarm_manager:
        raise HTTPException(status_code=503, detail="Swarm not initialized")

    swarm_manager.resume_all()
    return {"status": "success", "message": "All bots resumed"}


@app.post("/api/swarm/resume-all")
async def resume_swarm_all():
    """Resume all bots (alternative endpoint)"""
    if not swarm_manager:
        raise HTTPException(status_code=503, detail="Swarm not initialized")

    swarm_manager.resume_all()
    return {"status": "success", "message": "All bots resumed"}


@app.post("/api/swarm/bots/{pair}/pause")
async def pause_bot(pair: str):
    """Pause specific bot"""
    if not swarm_manager:
        raise HTTPException(status_code=503, detail="Swarm not initialized")

    bot = swarm_manager.get_bot(pair)
    if not bot:
        raise HTTPException(status_code=404, detail=f"Bot {pair} not found")

    bot.pause()
    return {"status": "success", "message": f"Bot {pair} paused"}


@app.post("/api/swarm/bots/{pair}/resume")
async def resume_bot(pair: str):
    """Resume specific bot"""
    if not swarm_manager:
        raise HTTPException(status_code=503, detail="Swarm not initialized")

    bot = swarm_manager.get_bot(pair)
    if not bot:
        raise HTTPException(status_code=404, detail=f"Bot {pair} not found")

    bot.resume()
    return {"status": "success", "message": f"Bot {pair} resumed"}


@app.post("/api/swarm/bots/{pair}/kill")
async def kill_bot(pair: str):
    """Kill specific bot"""
    if not swarm_manager:
        raise HTTPException(status_code=503, detail="Swarm not initialized")

    bot = swarm_manager.get_bot(pair)
    if not bot:
        raise HTTPException(status_code=404, detail=f"Bot {pair} not found")

    bot.kill()
    return {"status": "success", "message": f"Bot {pair} killed"}


@app.post("/api/swarm/run-cycle")
async def trigger_cycle():
    """Manually trigger a swarm cycle"""
    if not swarm_manager:
        raise HTTPException(status_code=503, detail="Swarm not initialized")

    # Run in background to avoid blocking
    asyncio.create_task(asyncio.to_thread(swarm_manager.run_all_cycles))

    return {"status": "success", "message": "Swarm cycle triggered"}


@app.post("/api/pairs/add")
async def add_pair(data: dict):
    """Dynamically add a new trading pair"""
    if not swarm_manager:
        raise HTTPException(status_code=503, detail="Swarm not initialized")

    pair = data.get("pair")
    if not pair:
        raise HTTPException(status_code=400, detail="Missing 'pair' in request body")

    success = swarm_manager.add_pair(pair)
    if not success:
        raise HTTPException(status_code=400, detail=f"Pair {pair} already exists")

    return {"status": "success", "message": f"Pair {pair} added"}


@app.post("/api/pairs/remove")
async def remove_pair(data: dict):
    """Remove a trading pair"""
    if not swarm_manager:
        raise HTTPException(status_code=503, detail="Swarm not initialized")

    pair = data.get("pair")
    if not pair:
        raise HTTPException(status_code=400, detail="Missing 'pair' in request body")

    success = swarm_manager.remove_pair(pair)
    if not success:
        raise HTTPException(status_code=404, detail=f"Pair {pair} not found")

    return {"status": "success", "message": f"Pair {pair} removed"}


@app.post("/api/mode")
async def change_mode(data: dict):
    """Switch trading mode (PAPER ↔ LIVE)"""
    if not config:
        raise HTTPException(status_code=503, detail="Config not initialized")

    mode = data.get("mode")
    if mode not in ["PAPER", "LIVE"]:
        raise HTTPException(status_code=400, detail="Mode must be 'PAPER' or 'LIVE'")

    config.TRADING_MODE = mode
    config.IS_PAPER = (mode == "PAPER")

    return {"status": "success", "message": f"Mode changed to {mode}", "mode": mode}


@app.get("/api/trades/open")
async def get_open_trades():
    """Get all open positions across the swarm"""
    if not database:
        raise HTTPException(status_code=503, detail="Database not initialized")

    trades = database.get_open_trades()
    return {"open_trades": trades, "count": len(trades)}


@app.get("/api/signals/latest")
async def get_latest_signals():
    """Get latest signal for each pair"""
    if not database:
        raise HTTPException(status_code=503, detail="Database not initialized")

    signals = database.get_latest_signals()
    return {"signals": signals, "count": len(signals)}


@app.get("/api/activity/feed")
async def get_activity_feed():
    """
    Returns last 50 cycle activity logs across all bots.
    Each entry shows what happened in that bot's last cycle.
    """
    try:
        if not database:
            raise HTTPException(status_code=503, detail="Database not initialized")

        # Get recent signals (last 24 hours) and limit to 50
        signals = database.get_recent_signals(hours=24)[:50]
        activity = []

        for sig in signals:
            activity.append({
                "timestamp": sig.get('timestamp'),
                "pair": sig.get('bot_pair'),
                "technical": sig.get('technical_score', 0),
                "orderbook": sig.get('orderbook_score', 0),
                "onchain": sig.get('onchain_score', 0),
                "sentiment": sig.get('sentiment_score', 0),
                "macro": sig.get('macro_score', 0),
                "master_score": sig.get('master_score', 0),
                "confidence": sig.get('confidence', 0),
                "decision": sig.get('decision', 'HOLD'),
            })

        return activity
    except Exception as e:
        logger.error(f"[API] Activity feed error: {e}")
        return []


@app.get("/api/performance/daily")
async def get_daily_performance(days: int = 30):
    """Get daily P&L breakdown for all bots"""
    if not database:
        raise HTTPException(status_code=503, detail="Database not initialized")

    bots = database.get_all_bots()
    daily_data = {}

    for bot in bots:
        perf = database.get_daily_performance(bot['pair'], days=days)
        for day in perf:
            date = day['date']
            if date not in daily_data:
                daily_data[date] = {
                    'date': date,
                    'total_pnl_usd': 0,
                    'total_trades': 0,
                    'bots': {}
                }

            daily_data[date]['total_pnl_usd'] += day['pnl_usd'] or 0
            daily_data[date]['total_trades'] += day['trades'] or 0
            daily_data[date]['bots'][bot['pair']] = {
                'pnl_usd': day['pnl_usd'],
                'trades': day['trades'],
                'win_rate': day['win_rate']
            }

    performance = sorted(daily_data.values(), key=lambda x: x['date'])
    return {"performance": performance}


@app.get("/api/performance/summary")
async def get_performance_summary():
    """Get performance summary with best/worst bots"""
    if not database:
        raise HTTPException(status_code=503, detail="Database not initialized")

    bots = database.get_all_bots()

    if not bots:
        return {"summary": {}, "best_bot": None, "worst_bot": None}

    # Calculate totals
    total_pnl = sum(b['total_pnl_usd'] for b in bots)
    total_trades = sum(b['total_trades'] for b in bots)
    avg_win_rate = sum(b['win_rate'] for b in bots) / len(bots) if bots else 0
    avg_sharpe = sum(b['sharpe_ratio'] for b in bots) / len(bots) if bots else 0

    # Best and worst
    best_bot = max(bots, key=lambda b: b['total_pnl_usd'])
    worst_bot = min(bots, key=lambda b: b['total_pnl_usd'])

    return {
        "summary": {
            "total_pnl_usd": round(total_pnl, 2),
            "total_trades": total_trades,
            "avg_win_rate": round(avg_win_rate, 4),
            "avg_sharpe": round(avg_sharpe, 3),
            "bots_running": sum(1 for b in bots if b['status'] == 'RUNNING'),
            "bots_killed": sum(1 for b in bots if b['status'] == 'KILLED')
        },
        "best_bot": {
            "pair": best_bot['pair'],
            "pnl_usd": best_bot['total_pnl_usd'],
            "win_rate": best_bot['win_rate'],
            "sharpe_ratio": best_bot['sharpe_ratio']
        },
        "worst_bot": {
            "pair": worst_bot['pair'],
            "pnl_usd": worst_bot['total_pnl_usd'],
            "win_rate": worst_bot['win_rate'],
            "sharpe_ratio": worst_bot['sharpe_ratio']
        }
    }


# ==================== WEBSOCKET ====================

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """WebSocket for real-time updates"""
    await ws_manager.connect(websocket)
    logger.info(f"[WS] New client connected. Total: {len(ws_manager.active_connections)}")

    # Send initial swarm state immediately on connect
    try:
        if database:
            bots = database.get_all_bots()

            # Parse JSON string fields before sending to frontend
            for bot in bots:
                try:
                    if isinstance(bot.get('agent_weights'), str):
                        bot['agent_weights'] = json.loads(bot['agent_weights'])
                except:
                    bot['agent_weights'] = {}

                try:
                    if isinstance(bot.get('agent_scores'), str):
                        bot['agent_scores'] = json.loads(bot['agent_scores'])
                except:
                    bot['agent_scores'] = {}

            await websocket.send_json({
                "type": "initial_state",
                "bots": bots,
                "timestamp": datetime.now().isoformat()
            })
            logger.info(f"[WS] Sent initial state with {len(bots)} bots to new client")
    except Exception as e:
        logger.error(f"[WS] Failed to send initial state: {e}")

    try:
        # Keep connection alive - wait for messages or disconnection
        while True:
            try:
                # Wait for client messages with timeout to allow periodic checks
                data = await asyncio.wait_for(websocket.receive_text(), timeout=30.0)

                # Echo back for heartbeat
                await websocket.send_json({
                    "type": "pong",
                    "timestamp": datetime.now().isoformat()
                })
            except asyncio.TimeoutError:
                # Send ping to keep connection alive
                try:
                    await websocket.send_json({
                        "type": "ping",
                        "timestamp": datetime.now().isoformat()
                    })
                except:
                    break  # Connection closed

    except WebSocketDisconnect:
        logger.info(f"[WS] Client disconnected normally")
        ws_manager.disconnect(websocket)
    except Exception as e:
        logger.error(f"[WS] Connection error: {e}")
        ws_manager.disconnect(websocket)


# Backtest endpoints
@app.get("/api/backtest/results")
async def get_backtest_results():
    """Returns backtest results for all pairs"""
    if not database:
        raise HTTPException(status_code=500, detail="Database not initialized")

    return database.get_backtest_results()


@app.get("/api/backtest/status")
async def get_backtest_status():
    """Returns whether backtest is running, complete, or not started"""
    if not database:
        raise HTTPException(status_code=500, detail="Database not initialized")

    results = database.get_backtest_results()

    if not results:
        return {
            "status": "running",
            "message": "Backtest in progress... Results will appear when complete."
        }

    return {
        "status": "complete",
        "pairs_tested": len(results),
        "timestamp": results[0].get('run_at') if results else None
    }


# ==================== TEST ENDPOINTS ====================

@app.post("/api/test/force-trade")
async def force_test_trade(request: dict):
    """
    Manually trigger a paper trade for testing purposes.
    Bypasses confidence checks to test the execution pipeline.

    Body: {"pair": "BTCUSDT", "direction": "LONG" or "SHORT"}
    """
    try:
        if not swarm_manager:
            raise HTTPException(status_code=503, detail="Swarm not initialized")

        pair = request.get('pair')
        direction = request.get('direction', 'LONG').upper()

        if not pair:
            raise HTTPException(status_code=400, detail="Missing 'pair' in request body")

        if direction not in ['LONG', 'SHORT']:
            raise HTTPException(status_code=400, detail="Direction must be 'LONG' or 'SHORT'")

        # Get the bot instance
        bot = swarm_manager.bots.get(pair)
        if not bot:
            raise HTTPException(status_code=404, detail=f"Bot for {pair} not found")

        # Get current price from Binance
        try:
            ticker = bot.client.get_symbol_ticker(symbol=pair)
            current_price = float(ticker['price'])
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Failed to get price for {pair}: {str(e)}")

        # Calculate position size (10% of bot's capital)
        position_size = bot.capital * 0.10

        # Calculate SL/TP based on config
        if direction == 'LONG':
            stop_loss = current_price * (1 - config.STOP_LOSS_PCT)
            take_profit = current_price * (1 + config.TAKE_PROFIT_PCT)
        else:  # SHORT
            stop_loss = current_price * (1 + config.STOP_LOSS_PCT)
            take_profit = current_price * (1 - config.TAKE_PROFIT_PCT)

        # Log as TEST TRADE
        logger.warning(f"🧪 TEST TRADE TRIGGERED: {direction} {pair} at ${current_price:.2f}")
        logger.warning(f"🧪 This is a MANUAL TEST bypassing confidence checks")

        # Place the trade via paper trading engine
        if direction == 'LONG':
            result = bot.paper_engine.place_long(
                pair=pair,
                size_usd=position_size,
                stop_loss=stop_loss,
                take_profit=take_profit,
                entry_price=current_price,
                confidence=99  # Mark as test trade
            )
        else:
            result = bot.paper_engine.place_short(
                pair=pair,
                size_usd=position_size,
                stop_loss=stop_loss,
                take_profit=take_profit,
                entry_price=current_price,
                confidence=99  # Mark as test trade
            )

        if not result.get('success'):
            raise HTTPException(status_code=500, detail=f"Trade failed: {result.get('error')}")

        # Broadcast trade to dashboard
        trade_data = {
            'pair': pair,
            'direction': direction,
            'entry_price': result['entry_price'],
            'quantity': result['quantity'],
            'size_usd': position_size,
            'stop_loss': stop_loss,
            'take_profit': take_profit,
            'confidence': 99,
            'timestamp': datetime.now().isoformat(),
            'test_trade': True
        }
        await ws_manager.broadcast_trade(trade_data)

        logger.info(f"🧪 TEST TRADE OPENED: {direction} {pair} | Trade ID: {result.get('trade_id')}")

        return {
            "status": "success",
            "message": f"TEST TRADE: {direction} {pair}",
            "trade_id": result.get('trade_id'),
            "direction": direction,
            "pair": pair,
            "entry_price": result['entry_price'],
            "quantity": result['quantity'],
            "size_usd": position_size,
            "stop_loss": stop_loss,
            "take_profit": take_profit,
            "warning": "This is a TEST TRADE that bypassed confidence checks"
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[TEST] Force trade error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ==================== COS ENDPOINTS ====================

@app.get("/api/cos/status")
async def get_cos_status():
    """Returns current COS bot status"""
    try:
        if cos_bot_instance:
            status = cos_bot_instance.get_status()
            db_status = database.get_cos_status() if database else {}
            return {**status, "db_stats": db_status}
        return {"running": False, "error": "COS bot not initialized"}
    except Exception as e:
        return {"running": False, "error": str(e)}


@app.get("/api/cos/trades")
async def get_cos_trades(limit: int = 100):
    """Returns COS trade history"""
    try:
        if not database:
            raise HTTPException(status_code=503, detail="Database not initialized")
        trades = database.get_cos_trades(days=7)
        return {"trades": trades[:limit], "count": min(len(trades), limit)}
    except HTTPException:
        raise
    except Exception as e:
        return {"trades": [], "count": 0}


@app.get("/api/cos/performance")
async def get_cos_performance():
    """Returns COS daily performance"""
    try:
        if not database:
            raise HTTPException(status_code=503, detail="Database not initialized")
        return database.get_cos_status()
    except HTTPException:
        raise
    except Exception as e:
        return {}


@app.post("/api/cos/pause")
async def pause_cos():
    """Pause the COS bot"""
    if cos_bot_instance:
        cos_bot_instance.running = False
        return {"status": "paused"}
    return {"error": "COS not running"}


@app.post("/api/cos/resume")
async def resume_cos():
    """Resume the COS bot"""
    if cos_bot_instance:
        cos_bot_instance.running = True
        return {"status": "resumed"}
    return {"error": "COS not initialized"}


# Health check
@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "swarm_initialized": swarm_manager is not None,
        "database_initialized": database is not None
    }
