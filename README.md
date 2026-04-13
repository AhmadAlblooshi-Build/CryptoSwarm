# 🐝 Crypto Swarm

**Multi-bot adaptive trading system with Darwinian capital allocation**

A revolutionary cryptocurrency trading system where 20 independent bots compete for capital. Winners get more resources, losers get less. The swarm adapts, learns, and evolves.

---

## 🎯 What Makes This Different?

### Traditional Bot vs Swarm Architecture

**Traditional Single Bot:**
- One bot tries to trade ALL pairs
- If it fails on one pair, all capital is at risk
- Same strategy applied everywhere
- No competition, no evolution

**Crypto Swarm:**
- **20 independent bots**, one per trading pair
- Each bot learns independently with unique agent weights
- Weekly capital rebalancing based on Sharpe ratio (winners get more, losers get less)
- Bots that consistently underperform get **killed** (survival of the fittest)
- Cross-swarm macro detection (when 65%+ bots agree = strong market signal)

---

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    MASTER COORDINATOR                       │
│  • Weekly capital rebalancing (Sharpe-based)               │
│  • Cross-swarm macro signal detection                      │
│  • Performance reporting                                    │
└─────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────┐
│                      SWARM MANAGER                          │
│  • Spawns and orchestrates 20 bot instances                │
│  • 15-minute trading cycles (parallel execution)            │
│  • Kill check (hourly) - removes poor performers           │
│  • Health monitoring                                        │
└─────────────────────────────────────────────────────────────┘
                              │
        ┌─────────────────────┼─────────────────────┐
        ▼                     ▼                     ▼
┌──────────────┐      ┌──────────────┐     ┌──────────────┐
│ Bot Instance │      │ Bot Instance │ ... │ Bot Instance │
│   BTCUSDT    │      │   ETHUSDT    │     │   XRPUSDT    │
├──────────────┤      ├──────────────┤     ├──────────────┤
│ Capital: $250│      │ Capital: $300│     │ Capital: $150│
│ Win Rate: 52%│      │ Win Rate: 48%│     │ Win Rate: 55%│
│ Sharpe: 0.8  │      │ Sharpe: 0.3  │     │ Sharpe: 1.2  │
├──────────────┤      ├──────────────┤     ├──────────────┤
│ 5 Agents:    │      │ 5 Agents:    │     │ 5 Agents:    │
│ • Technical  │      │ • Technical  │     │ • Technical  │
│ • Orderbook  │      │ • Orderbook  │     │ • Orderbook  │
│ • OnChain    │      │ • OnChain    │     │ • OnChain    │
│ • Sentiment  │      │ • Sentiment  │     │ • Sentiment  │
│ • Macro      │      │ • Macro      │     │ • Macro      │
└──────────────┘      └──────────────┘     └──────────────┘
        │                     │                     │
        └─────────────────────┴─────────────────────┘
                              │
                              ▼
                    ┌──────────────────┐
                    │ LEARNING LOOP    │
                    │ (Weekly)         │
                    │ Adjusts weights  │
                    │ per bot based on │
                    │ trade performance│
                    └──────────────────┘
```

---

## ⚡ Key Features

### 1️⃣ Independent Bot Learning
- Each bot maintains its own agent weights
- Weights adjusted weekly based on which agents predicted winning trades
- 70% old + 30% new (prevents wild swings)
- Constraints: 0.05 min, 0.50 max per agent

### 2️⃣ Darwinian Capital Allocation
**Every Sunday 00:00 UTC:**
- Calculate Sharpe ratio for each bot (last 7 days)
- Bots with positive Sharpe get proportional allocation
- Bots with negative Sharpe get minimum capital
- Winners grow, losers shrink

**Formula:**
```python
sharpe = avg_return / std_dev_return
allocation = min_capital + (total - min_capital * num_bots) * (sharpe / total_sharpe)
```

### 3️⃣ Kill Conditions (Survival of the Fittest)
Bots are automatically **killed** if:
- Win rate < 45% after 50 trades AND 2+ weeks active
- Drawdown > 15% from peak capital

### 4️⃣ Cross-Swarm Macro Detection
When **65%+ bots agree** on direction:
- 🟢 **BULLISH MACRO SIGNAL** (65%+ LONG)
- 🔴 **BEARISH MACRO SIGNAL** (65%+ SHORT)

Broadcast to dashboard with real-time alerts.

### 5️⃣ Five AI Agents per Bot
Each bot runs 5 specialized agents in parallel:

| Agent | Weight | Function |
|-------|--------|----------|
| **Technical** | 30% | RSI, MACD, Bollinger Bands, volume analysis |
| **Orderbook** | 20% | Bid/ask walls, spread analysis, depth |
| **OnChain** | 20% | Exchange flows, whale watching |
| **Sentiment** | 15% | Google Trends, crypto news |
| **Macro** | 15% | Funding rates, liquidations, market regime |

**Consensus Requirement:** At least 3/5 agents must agree on direction to generate signal.

---

## 📊 Database Schema

```sql
-- Bot registry (one per pair)
bots: id, pair, status, capital_current, capital_peak, total_pnl_usd,
      win_rate, sharpe_ratio, total_trades, weeks_active, agent_weights,
      current_signal, position_side, position_size, last_active

-- Trade history (all bots)
trades: id, bot_id, pair, side, entry_price, exit_price, size,
        pnl_usd, pnl_pct, entry_time, exit_time, exit_reason

-- Signals (all agents)
signals: id, pair, agent, score, reasoning, timestamp

-- Daily performance (per bot)
daily_performance: date, pair, pnl_usd, pnl_pct, trades, win_rate

-- Capital allocations (weekly)
capital_allocations: timestamp, allocations_json, total_capital, reason

-- Macro signals (cross-swarm)
macro_signals: timestamp, direction, agreement_pct, bots_agreeing,
               bots_total, action

-- Model versions (learning history)
model_versions: pair, version, old_weights, new_weights, win_rate,
                trades, timestamp, notes
```

---

## 🚀 Setup & Installation

### Prerequisites
- Python 3.10+
- Node.js 18+
- Binance API keys

### Backend Setup

```bash
cd crypto-swarm/backend

# Install dependencies
pip install -r requirements.txt

# Configure environment
cp .env .env  # Already created with your keys

# Run the swarm
python main.py
```

### Dashboard Setup

```bash
cd crypto-swarm/dashboard

# Install dependencies
npm install

# Start dashboard
npm run dev
```

### Access Points
- **API:** http://localhost:8000
- **Dashboard:** http://localhost:5173
- **WebSocket:** ws://localhost:8000/ws

---

## 🎮 Usage

### Starting the Swarm

```bash
cd backend
python main.py
```

**On startup:**
1. Loads configuration from `.env`
2. Connects to database
3. Spawns 20 bot instances (one per pair)
4. Starts scheduler:
   - Trading cycles: Every 15 minutes
   - Kill check: Every hour
   - Health check: Every 30 minutes
   - Capital rebalance: Sunday 00:00 UTC
   - Learning loop: Sunday 00:30 UTC
   - Weekly report: Sunday 01:00 UTC

### Dashboard Features

**Master Stats Panel:**
- Total swarm P&L and ROI
- Active/paused/killed bot counts
- Average win rate and Sharpe ratio

**Bot Grid:**
- Live status for all 20 bots
- Current signal (LONG/SHORT/NEUTRAL)
- P&L, win rate, capital, Sharpe
- Agent weight distribution

**Capital Allocation Map:**
- Bar chart showing capital per bot
- Color-coded by status (green=running, yellow=paused, red=killed)

**Agent Heatmap:**
- Matrix view of agent scores across top 12 bots
- Color gradient: red (-100) → gray (0) → green (+100)

**Performance Chart:**
- Swarm equity curve (cumulative P&L over time)
- Daily P&L overlay

**Trade History:**
- All trades across entire swarm
- Filter by wins/losses
- Entry/exit prices, P&L, reason

**Cross-Swarm Alerts:**
- Real-time banner when macro signals detected
- Auto-dismisses after 30 seconds

---

## 📈 Performance Metrics

### Bot-Level Metrics
- **Win Rate:** % of profitable trades
- **Sharpe Ratio:** (avg_return - 0) / std_dev
- **Total P&L:** Cumulative profit/loss in USD
- **Drawdown:** % decline from peak capital
- **Trades:** Total number of completed trades

### Swarm-Level Metrics
- **Total Swarm P&L:** Sum of all bot P&Ls
- **ROI:** Total P&L / Total Capital
- **Average Win Rate:** Mean across all active bots
- **Average Sharpe:** Mean across all active bots
- **Kill Rate:** Bots killed / Total bots

---

## 🔧 Configuration

### `.env` File

```env
# Binance API
BINANCE_API_KEY=your_key_here
BINANCE_API_SECRET=your_secret_here
BINANCE_TESTNET=false

# Trading Mode
TRADING_MODE=PAPER  # PAPER or LIVE

# Capital
TOTAL_CAPITAL=5000

# Trading Pairs (20 pairs)
TRADING_PAIRS=BTCUSDT,ETHUSDT,BNBUSDT,SOLUSDT,ADAUSDT,...

# Risk Settings
MAX_POSITION_SIZE_PCT=0.10
MAX_DAILY_LOSS_PCT=0.03
MAX_DRAWDOWN_PCT=0.15
STOP_LOSS_PCT=0.015
TAKE_PROFIT_PCT=0.03
MIN_SIGNAL_CONFIDENCE=65

# Swarm Settings
MIN_BOT_WIN_RATE=0.45        # Kill threshold
MAX_CAPITAL_PER_BOT_PCT=0.20 # Max 20% per bot
MIN_CAPITAL_PER_BOT_PCT=0.02 # Min 2% per bot
CROSS_SWARM_THRESHOLD=0.65   # 65% agreement for macro signal
```

---

## 🧠 How It Works

### Trading Cycle (Every 15 Minutes)

1. **Parallel Agent Analysis:**
   - Each bot runs 5 agents simultaneously (ThreadPoolExecutor)
   - Agents analyze their specialty (technical, orderbook, etc.)
   - Return score (-100 to +100) and reasoning

2. **Signal Aggregation:**
   - Weighted sum: `score = Σ(agent_score × agent_weight)`
   - Consensus check: At least 3/5 agents must agree on direction
   - Confidence: `min(100, abs(weighted_score))`

3. **Position Management:**
   - If no position + signal confidence ≥ 65 → OPEN
   - If position exists → check stop loss (-1.5%) or take profit (+3%)
   - If signal reverses → CLOSE and potentially REVERSE

4. **Risk Checks:**
   - Daily loss limit: -3%
   - Position size: Max 10% of capital
   - Drawdown: Max 15% from peak

### Weekly Rebalancing (Sunday 00:00 UTC)

1. Calculate Sharpe ratio for each bot
2. Separate positive vs negative Sharpe bots
3. Allocate capital proportionally to Sharpe (with min/max constraints)
4. Update bot capital via `bot.update_capital(new_amount)`

### Learning Loop (Sunday 00:30 UTC)

1. For each bot with 20+ trades:
   - Analyze last 100 trades
   - Calculate which agents predicted wins vs losses
   - Compute predictive accuracy per agent
2. Adjust weights:
   - `new_weight = old_weight × 0.7 + calculated_weight × 0.3`
   - Normalize to sum = 1.0
3. Save to database with version history

---

## 🛡️ Risk Management

**Position-Level:**
- Stop loss: -1.5%
- Take profit: +3%
- Max position size: 10% of bot capital

**Bot-Level:**
- Daily loss limit: -3%
- Max drawdown: -15% from peak
- Kill if win rate < 45% (after 50 trades)

**Swarm-Level:**
- Capital allocated by performance (Sharpe ratio)
- Minimum 2% per bot, maximum 20% per bot
- Total capital never exceeds $5000

---

## 📝 API Endpoints

### Swarm Status
```
GET /api/swarm/status
GET /api/swarm/bots
GET /api/swarm/bots/{pair}
```

### Data
```
GET /api/swarm/trades?limit=100&pair=BTCUSDT
GET /api/swarm/signals?hours=24&pair=BTCUSDT
GET /api/swarm/macro-signals?hours=168
GET /api/swarm/performance?days=7
GET /api/swarm/agent-heatmap
```

### Control
```
POST /api/swarm/pause
POST /api/swarm/resume
POST /api/swarm/run-cycle
POST /api/swarm/bots/{pair}/pause
POST /api/swarm/bots/{pair}/resume
POST /api/swarm/bots/{pair}/kill
```

### WebSocket
```
WS /ws

Message types:
- bot_update: Bot status changed
- trade: New trade executed
- signal: New signal generated
- macro_signal: Cross-swarm alert
- capital_allocation: Weekly rebalance
```

---

## ⚠️ Important Notes

### API Keys Security
**YOUR BINANCE API KEYS ARE CURRENTLY EXPOSED IN `.env`!**

For production:
1. Regenerate your API keys at Binance
2. Use environment variables or secrets manager
3. Never commit `.env` to version control
4. Enable IP whitelist on Binance API settings
5. Set permissions: Read + Spot Trading only (no withdrawals)

### Trading Mode
Currently set to `PAPER` mode (simulated trading).

To switch to LIVE:
1. Test thoroughly in paper mode first
2. Start with small capital
3. Change `TRADING_MODE=LIVE` in `.env`
4. Monitor closely for first 24-48 hours

### Rate Limits
- Binance: 1200 requests/minute
- Bots staggered by 0.3s to avoid rate limits
- Max 20 workers for parallel execution

---

## 🐛 Troubleshooting

**Bot stuck / not trading:**
- Check logs for errors
- Verify API keys are valid
- Ensure sufficient capital
- Check if bot was killed

**WebSocket disconnecting:**
- Normal behavior - auto-reconnects after 5s
- Check firewall settings
- Verify API server is running

**High memory usage:**
- Never use `-uall` flag with git status
- Limit trade history queries
- Clear old signals/trades from database

**Kill rate too high:**
- Adjust `MIN_BOT_WIN_RATE` (lower = more lenient)
- Increase `MAX_DRAWDOWN_PCT` (higher = more tolerant)
- Review agent weights and consensus threshold

---

## 📚 Project Structure

```
crypto-swarm/
├── backend/
│   ├── main.py                  # Orchestrator
│   ├── config.py                # Configuration
│   ├── database.py              # SQLite database
│   ├── swarm_manager.py         # Bot lifecycle manager
│   ├── bot_instance.py          # Individual bot
│   ├── master_coordinator.py    # Capital allocator
│   ├── learning_loop.py         # Per-bot learning
│   ├── api_server.py            # FastAPI + WebSocket
│   ├── paper_trading.py         # Paper trading engine
│   ├── risk_manager.py          # Risk checks
│   ├── execution_engine.py      # Binance API wrapper
│   ├── agents/
│   │   ├── technical_agent.py
│   │   ├── orderbook_agent.py
│   │   ├── onchain_agent.py
│   │   ├── sentiment_agent.py
│   │   └── macro_agent.py
│   ├── .env                     # Configuration
│   └── requirements.txt
├── dashboard/
│   ├── src/
│   │   ├── App.jsx              # Main app
│   │   ├── components/
│   │   │   ├── Header.jsx
│   │   │   ├── MasterStats.jsx
│   │   │   ├── SwarmGrid.jsx
│   │   │   ├── BotCard.jsx
│   │   │   ├── CapitalMap.jsx
│   │   │   ├── CrossSwarmAlert.jsx
│   │   │   ├── AgentHeatmap.jsx
│   │   │   ├── PerformanceChart.jsx
│   │   │   └── TradeHistory.jsx
│   ├── package.json
│   └── vite.config.js
└── README.md
```

---

## 🎯 Roadmap

- [ ] Machine learning for weight optimization
- [ ] Genetic algorithms for bot breeding
- [ ] Multi-exchange support (FTX, Kraken, Coinbase)
- [ ] Advanced backtesting framework
- [ ] Portfolio rebalancing strategies
- [ ] Options and futures support
- [ ] Mobile app (React Native)

---

## 📄 License

MIT License - Use at your own risk. This is experimental software for educational purposes.

---

## ⚠️ Disclaimer

**This software is for educational purposes only.**

- Cryptocurrency trading is highly risky
- You can lose all your capital
- Past performance does not guarantee future results
- The authors are not responsible for any financial losses
- Always start with paper trading
- Never invest more than you can afford to lose

---

## 🤝 Contributing

Contributions welcome! Please:
1. Fork the repository
2. Create a feature branch
3. Test thoroughly in paper mode
4. Submit a pull request

---

## 📞 Support

For issues, questions, or feature requests:
- Open an issue on GitHub
- Check existing documentation
- Review logs for error messages

---

**Built with Python, FastAPI, React, and a lot of coffee ☕**

🐝 *The swarm never sleeps.*
