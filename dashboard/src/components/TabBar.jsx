export default function TabBar({ tabs, activeTab, onTabChange, swarm, openTrades, cosStatus }) {
  const getBadge = (tabId) => {
    if (tabId === 'bots') return swarm?.running ?? 0;
    if (tabId === 'trades') return openTrades?.length ?? 0;
    if (tabId === 'risk') return swarm?.killed ?? 0;
    if (tabId === 'btcscalper') return cosStatus?.trades_today ?? null;
    return null;
  };

  return (
    <div style={{
      height: 'var(--tab-height)',
      background: 'var(--bg-deep)',
      borderBottom: '1px solid var(--border-dim)',
      display: 'flex',
      alignItems: 'flex-end',
      padding: '0 20px',
      gap: '2px',
      flexShrink: 0,
    }}>
      {tabs.map(tab => {
        const isActive = activeTab === tab.id;
        const badge = getBadge(tab.id);
        return (
          <button
            key={tab.id}
            onClick={() => onTabChange(tab.id)}
            style={{
              height: '36px',
              padding: '0 20px',
              background: isActive ? 'var(--bg-surface)' : 'transparent',
              border: 'none',
              borderTop: `2px solid ${isActive ? 'var(--cyan)' : 'transparent'}`,
              borderLeft: `1px solid ${isActive ? 'var(--border-dim)' : 'transparent'}`,
              borderRight: `1px solid ${isActive ? 'var(--border-dim)' : 'transparent'}`,
              color: isActive ? 'var(--text-primary)' : 'var(--text-secondary)',
              fontFamily: 'var(--font-display)',
              fontSize: '12px',
              fontWeight: isActive ? 700 : 500,
              letterSpacing: '2px',
              cursor: 'pointer',
              display: 'flex',
              alignItems: 'center',
              gap: '6px',
              position: 'relative',
              marginBottom: '-1px',
              transition: 'all 0.15s',
            }}
          >
            <span style={{ fontSize: '12px', opacity: 0.7 }}>{tab.icon}</span>
            {tab.label}
            {badge !== null && badge > 0 && (
              <span style={{
                padding: '1px 5px',
                background: tab.id === 'risk' && badge > 0 ? 'var(--red-dim)' : 'var(--cyan-dim)',
                border: `1px solid ${tab.id === 'risk' && badge > 0 ? 'rgba(255,23,68,0.3)' : 'rgba(0,229,255,0.3)'}`,
                borderRadius: '8px',
                fontFamily: 'var(--font-mono)',
                fontSize: '9px',
                color: tab.id === 'risk' && badge > 0 ? 'var(--red)' : 'var(--cyan)',
              }}>{badge}</span>
            )}
          </button>
        );
      })}

      <div style={{ marginLeft: 'auto', display: 'flex', gap: '20px', alignItems: 'center', paddingBottom: '8px' }}>
        <div style={{ fontFamily: 'var(--font-mono)', fontSize: '10px', color: 'var(--text-dim)' }}>
          CYCLE: <span style={{ color: 'var(--cyan)' }}>3m</span>
        </div>
        <div style={{ fontFamily: 'var(--font-mono)', fontSize: '10px', color: 'var(--text-dim)' }}>
          WIN RATE: <span style={{ color: ((swarm?.avg_win_rate ?? 0) > 0.5) ? 'var(--green)' : 'var(--text-secondary)' }}>
            {((swarm?.avg_win_rate ?? 0) * 100).toFixed(1)}%
          </span>
        </div>
        <div style={{ fontFamily: 'var(--font-mono)', fontSize: '10px', color: 'var(--text-dim)' }}>
          TRADES: <span style={{ color: 'var(--text-primary)' }}>{swarm?.total_trades ?? 0}</span>
        </div>
      </div>
    </div>
  );
}
