import { useState, useEffect } from 'react';
import { useSwarmData } from './hooks/useSwarmData';
import axios from 'axios';
import Header from './components/Header';
import TabBar from './components/TabBar';
import OverviewTab from './components/tabs/OverviewTab';
import BotsTab from './components/tabs/BotsTab';
import SignalsTab from './components/tabs/SignalsTab';
import TradesTab from './components/tabs/TradesTab';
import RiskTab from './components/tabs/RiskTab';
import BTCScalperTab from './components/tabs/BTCScalperTab';

const TABS = [
  { id: 'overview', label: 'OVERVIEW', icon: '◈' },
  { id: 'bots', label: 'BOTS', icon: '⬡' },
  { id: 'signals', label: 'SIGNALS', icon: '◎' },
  { id: 'trades', label: 'TRADES', icon: '⟳' },
  { id: 'risk', label: 'RISK', icon: '⚠' },
  { id: 'btcscalper', label: 'BTC SCALPER', icon: '⚡' },
];

export default function App() {
  const [activeTab, setActiveTab] = useState('overview');

  const {
    swarm, bots, trades, openTrades, performance,
    macroSignals, activityFeed, heatmap,
    lastUpdated, connected, wsData,
    forceTestTrade, pauseBot, resumeBot, pauseAll, resumeAll
  } = useSwarmData();

  // Fetch COS status for TabBar badge
  const [cosStatus, setCosStatus] = useState(null);
  useEffect(() => {
    const fetchCOS = async () => {
      try {
        const res = await axios.get('http://localhost:8000/api/cos/status');
        setCosStatus(res.data);
      } catch {}
    };
    fetchCOS();
    const interval = setInterval(fetchCOS, 5000);
    return () => clearInterval(interval);
  }, []);

  const tabProps = {
    swarm, bots, trades, openTrades, performance,
    macroSignals, activityFeed, heatmap,
    lastUpdated, connected, wsData,
    forceTestTrade, pauseBot, resumeBot
  };

  return (
    <div style={{
      height: '100vh',
      display: 'flex',
      flexDirection: 'column',
      background: 'var(--bg-void)',
      overflow: 'hidden'
    }}>
      <Header
        swarm={swarm}
        connected={connected}
        lastUpdated={lastUpdated}
        onPauseAll={pauseAll}
        onResumeAll={resumeAll}
      />
      <TabBar
        tabs={TABS}
        activeTab={activeTab}
        onTabChange={setActiveTab}
        swarm={swarm}
        openTrades={openTrades}
        cosStatus={cosStatus}
      />
      <div style={{ flex: 1, overflow: 'hidden' }}>
        {activeTab === 'overview' && <OverviewTab {...tabProps} />}
        {activeTab === 'bots' && <BotsTab {...tabProps} />}
        {activeTab === 'signals' && <SignalsTab {...tabProps} />}
        {activeTab === 'trades' && <TradesTab {...tabProps} />}
        {activeTab === 'risk' && <RiskTab {...tabProps} />}
        {activeTab === 'btcscalper' && <BTCScalperTab />}
      </div>
    </div>
  );
}
