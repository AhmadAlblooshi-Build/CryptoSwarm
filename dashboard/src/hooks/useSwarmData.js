import { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import { useWebSocket } from './useWebSocket';

const API = 'http://localhost:8000/api';

export function useSwarmData() {
  const [swarm, setSwarm] = useState(null);
  const [bots, setBots] = useState([]);
  const [trades, setTrades] = useState([]);
  const [openTrades, setOpenTrades] = useState([]);
  const [performance, setPerformance] = useState([]);
  const [macroSignals, setMacroSignals] = useState([]);
  const [activityFeed, setActivityFeed] = useState([]);
  const [heatmap, setHeatmap] = useState([]);
  const [lastUpdated, setLastUpdated] = useState(null);
  const [loading, setLoading] = useState(true);

  const { data: wsData, connected } = useWebSocket('ws://localhost:8000/ws');

  const fetchAll = useCallback(async () => {
    try {
      const [swarmRes, botsRes, tradesRes, openRes, perfRes, macroRes, activityRes, heatmapRes] = await Promise.allSettled([
        axios.get(`${API}/swarm/status`),
        axios.get(`${API}/swarm/bots`),
        axios.get(`${API}/swarm/trades?limit=100`),
        axios.get(`${API}/trades/open`),
        axios.get(`${API}/performance/daily`),
        axios.get(`${API}/swarm/macro-signals?hours=168`),
        axios.get(`${API}/activity/feed`),
        axios.get(`${API}/swarm/agent-heatmap`),
      ]);

      if (swarmRes.status === 'fulfilled') setSwarm({ ...swarmRes.value.data });
      if (botsRes.status === 'fulfilled') {
        const botsData = botsRes.value.data;
        const botsList = botsData.bots || botsData || [];
        setBots([...botsList]);
      }
      if (tradesRes.status === 'fulfilled') setTrades([...(tradesRes.value.data.trades || tradesRes.value.data || [])]);
      if (openRes.status === 'fulfilled') setOpenTrades([...(openRes.value.data.open_trades || openRes.value.data || [])]);
      if (perfRes.status === 'fulfilled') setPerformance([...(perfRes.value.data.performance || perfRes.value.data || [])]);
      if (macroRes.status === 'fulfilled') setMacroSignals([...(macroRes.value.data.macro_signals || macroRes.value.data || [])]);
      if (activityRes.status === 'fulfilled') setActivityFeed([...(activityRes.value.data || [])]);
      if (heatmapRes.status === 'fulfilled') {
        const hData = heatmapRes.value.data;
        setHeatmap([...(hData.heatmap || hData || [])]);
      }

      setLastUpdated(new Date());
      setLoading(false);
    } catch (err) {
      console.error('[API] Fetch error:', err);
    }
  }, []);

  useEffect(() => {
    fetchAll();
    const interval = setInterval(fetchAll, 10000);
    return () => clearInterval(interval);
  }, [fetchAll]);

  // WebSocket real-time updates
  useEffect(() => {
    if (!wsData) return;

    if (wsData.type === 'swarm_update' || wsData.type === 'initial_state') {
      if (wsData.data?.bots) setBots([...wsData.data.bots]);
      if (wsData.data) setSwarm({ ...wsData.data });
    }

    if (wsData.type === 'bot_update') {
      setBots(prev => prev.map(b =>
        b.pair === wsData.pair
          ? { ...b, current_signal: wsData.decision?.decision, current_confidence: wsData.decision?.confidence, agent_scores: wsData.agents }
          : b
      ));
      // Add to activity feed
      setActivityFeed(prev => [{
        timestamp: new Date().toISOString(),
        pair: wsData.pair,
        decision: wsData.decision?.decision,
        confidence: wsData.decision?.confidence,
        master_score: wsData.decision?.master_score,
        ...wsData.agents
      }, ...prev].slice(0, 50));
    }

    if (wsData.type === 'cycle_complete') {
      setActivityFeed(prev => [wsData.data, ...prev].slice(0, 50));
    }

    if (wsData.type === 'trade_opened' || wsData.type === 'trade_closed') {
      fetchAll();
    }

    if (wsData.type === 'macro_signal') {
      setMacroSignals(prev => [wsData.data, ...prev].slice(0, 20));
    }
  }, [wsData, fetchAll]);

  const forceTestTrade = async (pair, direction) => {
    try {
      const res = await axios.post(`${API}/test/force-trade`, { pair, direction });
      await fetchAll();
      return res.data;
    } catch (err) {
      console.error('Force trade error:', err);
    }
  };

  const pauseBot = async (pair) => {
    await axios.post(`${API}/bot/${pair}/pause`);
    await fetchAll();
  };

  const resumeBot = async (pair) => {
    await axios.post(`${API}/bot/${pair}/resume`);
    await fetchAll();
  };

  const pauseAll = async () => {
    await axios.post(`${API}/swarm/pause-all`);
    await fetchAll();
  };

  const resumeAll = async () => {
    await axios.post(`${API}/swarm/resume-all`);
    await fetchAll();
  };

  return {
    swarm, bots, trades, openTrades, performance,
    macroSignals, activityFeed, heatmap,
    lastUpdated, loading, connected,
    wsData, forceTestTrade, pauseBot, resumeBot, pauseAll, resumeAll
  };
}
