import { useState, useEffect, useRef } from 'react';

export function useWebSocket(url) {
  const [data, setData] = useState(null);
  const [connected, setConnected] = useState(false);
  const ws = useRef(null);
  const reconnectTimer = useRef(null);
  const mounted = useRef(true);

  const connect = () => {
    if (!mounted.current) return;
    try {
      ws.current = new WebSocket(url);
      ws.current.onopen = () => { if (mounted.current) setConnected(true); };
      ws.current.onmessage = (e) => {
        if (!mounted.current) return;
        try { setData(JSON.parse(e.data)); } catch {}
      };
      ws.current.onclose = () => {
        if (!mounted.current) return;
        setConnected(false);
        reconnectTimer.current = setTimeout(connect, 3000);
      };
      ws.current.onerror = () => { if (ws.current) ws.current.close(); };
    } catch {}
  };

  useEffect(() => {
    mounted.current = true;
    connect();
    return () => {
      mounted.current = false;
      if (reconnectTimer.current) clearTimeout(reconnectTimer.current);
      if (ws.current) ws.current.close();
    };
  }, []);

  return { data, connected };
}
