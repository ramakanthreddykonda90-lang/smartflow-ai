import React, { useState, useEffect, useCallback } from 'react';
import { AlertTriangle, X } from 'lucide-react';
import Sidebar from './components/Sidebar';
import Navbar from './components/Navbar';
import OverviewPage from './pages/OverviewPage';
import LiveSimulationPage from './pages/LiveSimulationPage';
import TrafficScenariosPage from './pages/TrafficScenariosPage';
import AIModelPage from './pages/AIModelPage';
import ComparisonPage from './pages/ComparisonPage';
import ExperimentHistoryPage from './pages/ExperimentHistoryPage';
import SettingsPage from './pages/SettingsPage';
import api from './api/client';

export default function App() {
  const [activeTab, setActiveTab] = useState('overview');
  const [systemStatus, setSystemStatus] = useState(null);
  const [summary, setSummary] = useState(null);
  const [simStatus, setSimStatus] = useState({ status: 'idle' });
  const [activeRunId, setActiveRunId] = useState(null);
  const [globalError, setGlobalError] = useState(null);
  const [navBusy, setNavBusy] = useState(false);

  const refreshStatus = useCallback(async () => {
    const [sysRes, sumRes, simRes] = await Promise.allSettled([
      api.getSystemStatus(),
      api.getDashboardSummary(),
      api.getSimulationStatus(),
    ]);

    if (sysRes.status === 'fulfilled' && sysRes.value) {
      setSystemStatus(sysRes.value);
    } else {
      setSystemStatus({
        backend: { status: 'offline', error: sysRes.reason?.message || 'Backend unreachable' },
        database: { reachable: false, status: 'unknown' },
        aiService: { status: 'unknown' },
      });
    }

    if (sumRes.status === 'fulfilled' && sumRes.value) {
      setSummary(sumRes.value);
      // Recover activeRunId if an active run exists in DB after page reload
      const activeRun = (sumRes.value.recentSimulations || []).find(
        (r) => r.status === 'running' || r.status === 'paused'
      );
      if (activeRun) {
        setActiveRunId((prev) => prev ?? activeRun.id);
      }
    }

    if (simRes.status === 'fulfilled' && simRes.value) {
      setSimStatus(simRes.value);
    } else {
      setSimStatus((prev) => ({ ...prev, status: 'unavailable' }));
    }
  }, []);

  useEffect(() => {
    refreshStatus();
    const interval = setInterval(refreshStatus, 8000);
    return () => clearInterval(interval);
  }, [refreshStatus]);

  const handleStartDemo = async () => {
    if (navBusy) return;
    setGlobalError(null);
    setNavBusy(true);
    try {
      const res = await api.startSimulation({
        strategy: 'dqn',
        controllerMode: 'evaluation',
        demand: 'medium',
        duration: 300,
        seed: 42,
      });
      if (res?.id) setActiveRunId(res.id);
      setActiveTab('simulation');
      await refreshStatus();
    } catch (err) {
      setGlobalError(`Failed to start simulation: ${err.message}`);
    } finally {
      setNavBusy(false);
    }
  };

  return (
    <div className="app-container">
      <Sidebar
        activeTab={activeTab}
        setActiveTab={setActiveTab}
        systemStatus={systemStatus}
        summary={summary}
      />

      <main className="main-content">
        <Navbar
          activeTab={activeTab}
          simStatus={simStatus}
        />

        <div className="page-body">
          {globalError && (
            <div className="alert alert-error">
              <div className="alert-content">
                <AlertTriangle size={16} />
                <span>{globalError}</span>
              </div>
              <button
                className="icon-btn"
                onClick={() => setGlobalError(null)}
                aria-label="Dismiss error"
              >
                <X size={16} />
              </button>
            </div>
          )}

          {activeTab === 'overview' && (
            <OverviewPage
              summary={summary}
              simStatus={simStatus}
              systemStatus={systemStatus}
              onNavigate={setActiveTab}
              onStartDemo={handleStartDemo}
              busy={navBusy}
              onRefresh={refreshStatus}
            />
          )}

          {activeTab === 'simulation' && (
            <LiveSimulationPage
              activeRunId={activeRunId}
              setActiveRunId={setActiveRunId}
              simStatus={simStatus}
              onRefreshStatus={refreshStatus}
            />
          )}

          {activeTab === 'scenarios' && (
            <TrafficScenariosPage
              activeRunId={activeRunId}
              setActiveRunId={setActiveRunId}
              simStatus={simStatus}
              onRefreshStatus={refreshStatus}
            />
          )}

          {activeTab === 'ai' && (
            <AIModelPage onRefreshStatus={refreshStatus} />
          )}

          {activeTab === 'comparison' && <ComparisonPage />}

          {activeTab === 'history' && <ExperimentHistoryPage />}

          {activeTab === 'settings' && (
            <SettingsPage
              systemStatus={systemStatus}
              onRefreshStatus={refreshStatus}
            />
          )}
        </div>
      </main>
    </div>
  );
}
