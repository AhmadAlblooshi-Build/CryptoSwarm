import { useState, useMemo } from 'react';

export default function TradesTab({ trades, openTrades }) {
  const [pairFilter, setPairFilter] = useState('ALL');
  const [dirFilter, setDirFilter] = useState('ALL');
  const [statusFilter, setStatusFilter] = useState('ALL');

  const allTrades = useMemo(() => {
    const open = (openTrades || []).map(t => ({ ...t, _isOpen: true }));
    const closed = (trades || []).filter(t => t.status !== 'OPEN');
    return [...open, ...closed];
  }, [trades, openTrades]);

  const pairs = useMemo(() => ['ALL', ...new Set(allTrades.map(t => t.bot_pair?.replace('USDT', '')))], [allTrades]);

  const filtered = useMemo(() => allTrades.filter(t => {
    const p = pairFilter === 'ALL' || t.bot_pair?.includes(pairFilter);
    const d = dirFilter === 'ALL' || t.direction === dirFilter;
    const s = statusFilter === 'ALL' || t.status === statusFilter;
    return p && d && s;
  }), [allTrades, pairFilter, dirFilter, statusFilter]);

  const wins = filtered.filter(t => t.status === 'CLOSED' && (t.pnl_usd ?? 0) > 0).length;
  const losses = filtered.filter(t => t.status === 'CLOSED' && (t.pnl_usd ?? 0) <= 0).length;
  const totalPnl = filtered.reduce((s, t) => s + (t.pnl_usd ?? 0), 0);
  const openCount = filtered.filter(t => t.status === 'OPEN' || t._isOpen).length;

  return (
    <div style={{ height: '100%', display: 'flex', flexDirection: 'column', overflow: 'hidden' }}>
      {/* Stats Bar */}
      <div style={{
        padding: '12px 20px',
        background: 'var(--bg-deep)',
        borderBottom: '1px solid var(--border-dim)',
        display: 'flex',
        gap: '32px',
        alignItems: 'center',
        flexShrink: 0,
      }}>
        <div>
          <div style={{ fontFamily: 'var(--font-display)', fontSize: '9px', color: 'var(--text-dim)', letterSpacing: '2px', marginBottom: '2px' }}>TOTAL P&L</div>
          <div style={{ fontFamily: 'var(--font-mono)', fontSize: '20px', fontWeight: 600, color: totalPnl >= 0 ? 'var(--green)' : 'var(--red)' }}>
            {totalPnl >= 0 ? '+' : ''}${Math.abs(totalPnl).toFixed(2)}
          </div>
        </div>
        <div style={{ width: '1px', height: '32px', background: 'var(--border-dim)' }} />
        <div style={{ display: 'flex', gap: '24px' }}>
          <div>
            <div style={{ fontFamily: 'var(--font-mono)', fontSize: '9px', color: 'var(--text-dim)', letterSpacing: '1px', marginBottom: '2px' }}>WINS</div>
            <div style={{ fontFamily: 'var(--font-mono)', fontSize: '18px', color: 'var(--green)', fontWeight: 600 }}>{wins}</div>
          </div>
          <div>
            <div style={{ fontFamily: 'var(--font-mono)', fontSize: '9px', color: 'var(--text-dim)', letterSpacing: '1px', marginBottom: '2px' }}>LOSSES</div>
            <div style={{ fontFamily: 'var(--font-mono)', fontSize: '18px', color: 'var(--red)', fontWeight: 600 }}>{losses}</div>
          </div>
          <div>
            <div style={{ fontFamily: 'var(--font-mono)', fontSize: '9px', color: 'var(--text-dim)', letterSpacing: '1px', marginBottom: '2px' }}>OPEN</div>
            <div style={{ fontFamily: 'var(--font-mono)', fontSize: '18px', color: 'var(--blue)', fontWeight: 600 }}>{openCount}</div>
          </div>
          <div>
            <div style={{ fontFamily: 'var(--font-mono)', fontSize: '9px', color: 'var(--text-dim)', letterSpacing: '1px', marginBottom: '2px' }}>WIN RATE</div>
            <div style={{ fontFamily: 'var(--font-mono)', fontSize: '18px', color: (wins/(wins+losses||1)) > 0.5 ? 'var(--green)' : 'var(--text-secondary)', fontWeight: 600 }}>
              {wins + losses > 0 ? ((wins / (wins + losses)) * 100).toFixed(1) : '0.0'}%
            </div>
          </div>
        </div>

        <div style={{ flex: 1 }} />

        {/* Filters */}
        <div style={{ display: 'flex', gap: '6px', alignItems: 'center' }}>
          {/* Direction */}
          {['ALL','LONG','SHORT'].map(d => (
            <button key={d} onClick={() => setDirFilter(d)} style={{
              padding: '5px 10px', fontSize: '10px', fontFamily: 'var(--font-mono)',
              background: dirFilter===d ? (d==='LONG'?'var(--green-mid)':d==='SHORT'?'var(--red-mid)':'var(--bg-overlay)') : 'var(--bg-raised)',
              border: `1px solid ${dirFilter===d ? (d==='LONG'?'rgba(0,230,118,0.4)':d==='SHORT'?'rgba(255,23,68,0.4)':'var(--border-mid)') : 'var(--border-dim)'}`,
              color: dirFilter===d ? (d==='LONG'?'var(--green)':d==='SHORT'?'var(--red)':'var(--text-primary)') : 'var(--text-dim)',
              borderRadius: '2px', cursor: 'pointer', letterSpacing: '1px',
            }}>{d}</button>
          ))}

          <div style={{ width: '1px', height: '20px', background: 'var(--border-dim)' }} />

          {/* Status */}
          {['ALL','OPEN','CLOSED'].map(s => (
            <button key={s} onClick={() => setStatusFilter(s)} style={{
              padding: '5px 10px', fontSize: '10px', fontFamily: 'var(--font-mono)',
              background: statusFilter===s ? 'var(--bg-overlay)' : 'var(--bg-raised)',
              border: `1px solid ${statusFilter===s ? 'var(--border-mid)' : 'var(--border-dim)'}`,
              color: statusFilter===s ? 'var(--cyan)' : 'var(--text-dim)',
              borderRadius: '2px', cursor: 'pointer', letterSpacing: '1px',
            }}>{s}</button>
          ))}
        </div>
      </div>

      {/* Pair chips */}
      <div style={{
        padding: '8px 20px',
        background: 'var(--bg-deep)',
        borderBottom: '1px solid var(--border-dim)',
        display: 'flex',
        gap: '4px',
        flexWrap: 'wrap',
        flexShrink: 0,
      }}>
        {pairs.slice(0, 20).map(p => (
          <button key={p} onClick={() => setPairFilter(p)} style={{
            padding: '3px 8px', fontSize: '9px', fontFamily: 'var(--font-mono)',
            background: pairFilter===p ? 'var(--bg-overlay)' : 'var(--bg-raised)',
            border: `1px solid ${pairFilter===p ? 'var(--border-bright)' : 'var(--border-dim)'}`,
            color: pairFilter===p ? 'var(--cyan)' : 'var(--text-dim)',
            borderRadius: '2px', cursor: 'pointer',
          }}>{p}</button>
        ))}
      </div>

      {/* Table */}
      <div style={{ flex: 1, overflowY: 'auto' }}>
        <table style={{ width: '100%', borderCollapse: 'collapse', fontFamily: 'var(--font-mono)', fontSize: '11px' }}>
          <thead style={{ position: 'sticky', top: 0, background: 'var(--bg-raised)', zIndex: 5 }}>
            <tr>
              {['TIME','PAIR','DIR','ENTRY','EXIT','P&L $','P&L %','SIZE','REASON','CONF','STATUS'].map(h => (
                <th key={h} style={{ padding: '8px 16px', textAlign: 'left', color: 'var(--text-dim)', fontSize: '9px', letterSpacing: '2px', fontWeight: 400, borderBottom: '1px solid var(--border-mid)' }}>{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {filtered.slice(0, 200).map((trade, i) => {
              const isOpen = trade.status === 'OPEN' || trade._isOpen;
              const won = (trade.pnl_usd ?? 0) > 0;
              const rowBg = isOpen ? 'rgba(41,121,255,0.04)' : won ? 'rgba(0,230,118,0.03)' : trade.status === 'CLOSED' ? 'rgba(255,23,68,0.03)' : 'transparent';

              return (
                <tr key={trade.id ?? i} style={{ borderBottom: '1px solid var(--border-dim)', background: rowBg }}>
                  <td style={{ padding: '7px 16px', color: 'var(--text-dim)', fontSize: '10px' }}>
                    {new Date(trade.timestamp_open).toLocaleTimeString('en-US', { hour12: false })}
                  </td>
                  <td style={{ padding: '7px 16px', color: 'var(--cyan)', fontWeight: 600, fontSize: '12px' }}>
                    {trade.bot_pair?.replace('USDT', '')}
                  </td>
                  <td style={{ padding: '7px 16px' }}>
                    <span style={{
                      color: trade.direction === 'LONG' ? 'var(--green)' : 'var(--red)',
                      fontWeight: 700, fontSize: '11px', letterSpacing: '1px',
                    }}>{trade.direction}</span>
                  </td>
                  <td style={{ padding: '7px 16px' }}>{(trade.entry_price ?? 0).toFixed(4)}</td>
                  <td style={{ padding: '7px 16px', color: 'var(--text-secondary)' }}>
                    {trade.exit_price ? trade.exit_price.toFixed(4) : '—'}
                  </td>
                  <td style={{ padding: '7px 16px', fontWeight: 600, color: isOpen ? 'var(--blue)' : won ? 'var(--green)' : 'var(--red)' }}>
                    {isOpen ? 'LIVE' : `${won?'+':''}$${Math.abs(trade.pnl_usd??0).toFixed(2)}`}
                  </td>
                  <td style={{ padding: '7px 16px', color: isOpen ? 'var(--blue)' : won ? 'var(--green)' : 'var(--red)' }}>
                    {isOpen ? '—' : `${(trade.pnl_pct??0).toFixed(2)}%`}
                  </td>
                  <td style={{ padding: '7px 16px', color: 'var(--text-secondary)' }}>
                    ${(trade.position_size_usd ?? 0).toFixed(0)}
                  </td>
                  <td style={{ padding: '7px 16px', color: 'var(--text-dim)', fontSize: '10px' }}>
                    {trade.close_reason ?? (isOpen ? 'ACTIVE' : '—')}
                  </td>
                  <td style={{ padding: '7px 16px', color: 'var(--yellow)' }}>{trade.confidence ?? 0}%</td>
                  <td style={{ padding: '7px 16px' }}>
                    <span style={{
                      padding: '2px 7px', borderRadius: '2px', fontSize: '9px', letterSpacing: '1px',
                      fontWeight: 600,
                      color: isOpen ? 'var(--blue)' : won ? 'var(--green)' : 'var(--red)',
                      border: `1px solid ${isOpen ? 'rgba(41,121,255,0.3)' : won ? 'rgba(0,230,118,0.3)' : 'rgba(255,23,68,0.3)'}`,
                      background: isOpen ? 'var(--blue-dim)' : won ? 'var(--green-dim)' : 'var(--red-dim)',
                    }}>{trade.status}</span>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
        {filtered.length === 0 && (
          <div style={{ padding: '40px', textAlign: 'center', fontFamily: 'var(--font-mono)', fontSize: '12px', color: 'var(--text-dim)' }}>
            NO TRADES YET — SWARM IS ANALYZING
          </div>
        )}
      </div>
    </div>
  );
}
