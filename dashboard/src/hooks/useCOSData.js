import { useState, useEffect, useCallback } from 'react';
import axios from 'axios';

const API = 'http://localhost:8000/api';

export function useCOSData(wsData) {
  const [cosStatus, setCosStatus] = useState(null);
  const [cosTrades, setCosTrades] = useState([]);
  const [lastCandle, setLastCandle] = useState(null);
  const [candleCountdown, setCandleCountdown] = useState(180);
  const [orderFlow, setOrderFlow] = useState(null);
  const [compoundingHistory, setCompoundingHistory] = useState([]);

  // Fetch COS data
  const fetchCOSData = useCallback(async () => {
    try {
      const [statusRes, tradesRes] = await Promise.allSettled([
        axios.get(`${API}/cos/status`),
        axios.get(`${API}/cos/trades?limit=50`),
      ]);

      if (statusRes.status === 'fulfilled') {
        setCosStatus({ ...statusRes.value.data });
        // Update countdown from status
        const secondsUntilNext = statusRes.value.data.seconds_until_next_candle;
        if (secondsUntilNext) setCandleCountdown(Math.round(secondsUntilNext));
      }

      if (tradesRes.status === 'fulfilled') {
        setCosTrades([...(tradesRes.value.data.trades || tradesRes.value.data || [])]);
      }

    } catch (err) {
      console.error('[COS] Fetch error:', err);
    }
  }, []);

  // Poll every 3 seconds for live countdown
  useEffect(() => {
    fetchCOSData();
    const interval = setInterval(fetchCOSData, 3000);
    return () => clearInterval(interval);
  }, [fetchCOSData]);

  // Countdown timer — updates every second
  useEffect(() => {
    const timer = setInterval(() => {
      setCandleCountdown(prev => {
        if (prev <= 1) return 180;  // Reset to 3 minutes
        return prev - 1;
      });
    }, 1000);
    return () => clearInterval(timer);
  }, []);

  // Handle WebSocket events
  useEffect(() => {
    if (!wsData) return;

    if (wsData.type === 'cos_trade_opened') {
      setLastCandle({ type: 'TRADE', ...wsData.data });
      fetchCOSData();
    }

    if (wsData.type === 'cos_trade_closed') {
      fetchCOSData();
      // Update compounding history
      setCompoundingHistory(prev => [...prev, {
        time: new Date().toLocaleTimeString(),
        capital: wsData.data.capital,
        pnl: wsData.data.pnl_usd,
      }].slice(-100));
    }

    if (wsData.type === 'cos_candle_skip') {
      setLastCandle({ type: 'SKIP', ...wsData.data });
    }
  }, [wsData, fetchCOSData]);

  return {
    cosStatus,
    cosTrades,
    lastCandle,
    candleCountdown,
    orderFlow,
    compoundingHistory,
  };
}
