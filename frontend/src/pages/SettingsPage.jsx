import React, { useState } from 'react';
import {
  Server,
  BrainCircuit,
  Activity,
  Database,
  RefreshCw,
  ChevronDown,
} from 'lucide-react';
import api from '../api/client';

export default function SettingsPage({ systemStatus, onRefreshStatus }) {
  const [pingResults, setPingResults] = useState({});
  const [isChecking, setIsChecking] = useState(false);

  const checkConnections = async () => {
    setIsChecking(true);
    const results = {};

    const t0 = performance.now();
    try {
      const bRes = await api.getBackendHealth();
      results.backend = {
        ok: bRes.status === 'ok' || bRes.status === 'degraded',
        ms: Math.round(performance.now() - t0),
      };
    } catch {
      results.backend = { ok: false, ms: Math.round(performance.now() - t0) };
    }

    const t1 = performance.now();
    try {
      const aRes = await api.getAiServiceHealth();
      results.ai = {
        ok: aRes.status === 'ok' || aRes.status === 'degraded',
        ms: Math.round(performance.now() - t1),
      };
    } catch {
      results.ai = { ok: false, ms: Math.round(performance.now() - t1) };
    }

    setPingResults(results);
    setIsChecking(false);
    if (onRefreshStatus) await onRefreshStatus();
  };

  const backendInfo = systemStatus?.backend || {};
  const dbInfo = systemStatus?.database || {};
  const aiInfo = systemStatus?.aiService || {};
  const sumoInfo = aiInfo?.dependencies?.sumo || {};

  const backendOk = backendInfo.status === 'ok' || backendInfo.status === 'degraded';
  const dbOk = dbInfo.reachable === true;
  const aiOk = aiInfo.status === 'ok' || aiInfo.status === 'degraded';
  const sumoOk = sumoInfo.available === true;

  const services = [
    {
      key: 'backend',
      icon: Server,
      title: 'Application Server',
      description: 'Connects the website with simulations, saved experiments, and the AI service.',
      ok: backendOk,
      statusText: backendOk ? 'Connected' : 'Offline',
      detail: pingResults.backend
        ? pingResults.backend.ok
          ? `Responded in ${pingResults.backend.ms} ms`
          : 'Could not reach the application server'
        : null,
    },
    {
      key: 'ai',
      icon: BrainCircuit,
      title: 'AI Traffic Controller',
      description: 'Runs the DQN model that decides when to change traffic signals.',
      ok: aiOk,
      statusText: aiOk ? 'Connected' : 'Offline',
      detail: pingResults.ai
        ? pingResults.ai.ok
          ? `Responded in ${pingResults.ai.ms} ms`
          : 'Could not reach the AI service'
        : aiInfo.checkpoint_exists
        ? 'Trained model is available'
        : null,
    },
    {
      key: 'sumo',
      icon: Activity,
      title: 'Traffic Simulator (SUMO)',
      description: 'Simulates vehicles moving through the four-way intersection.',
      ok: sumoOk,
      statusText: aiOk ? (sumoOk ? 'Ready' : 'Not found') : 'Unknown',
      badgeCls: sumoOk ? 'badge badge-green' : aiOk ? 'badge badge-yellow' : 'badge badge-gray',
      detail: sumoInfo.message || null,
    },
    {
      key: 'db',
      icon: Database,
      title: 'Experiment Storage',
      description: 'Saves past simulation runs and traffic metrics so you can compare results later.',
      ok: dbOk,
      statusText: dbOk ? 'Connected' : 'Offline',
      detail: dbInfo.error
        ? dbInfo.error
        : dbInfo.product
        ? `Active database: ${dbInfo.product}${dbInfo.version ? ` ${dbInfo.version}` : ''}`
        : null,
    },
  ];

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
      <section className="card">
        <div className="card-header" style={{ marginBottom: 0 }}>
          <div>
            <h2 className="card-title" style={{ fontSize: '18px' }}>
              System Status &amp; Connections
            </h2>
            <p className="card-subtitle">
              Make sure all required services are connected before starting a simulation.
            </p>
          </div>
          <button
            type="button"
            className="btn btn-primary"
            onClick={checkConnections}
            disabled={isChecking}
          >
            <RefreshCw size={15} />
            {isChecking ? 'Checking...' : 'Check Connections'}
          </button>
        </div>
      </section>

      <section className="two-col-grid">
        {services.map((svc) => {
          const Icon = svc.icon;
          const badgeClass = svc.badgeCls || (svc.ok ? 'badge badge-green' : 'badge badge-red');
          const dotClass = svc.ok ? 'dot dot-green' : svc.statusText === 'Not found' ? 'dot dot-yellow' : svc.statusText === 'Unknown' ? 'dot dot-gray' : 'dot dot-red';

          return (
            <div key={svc.key} className="card" style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '12px' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                  <span className="stat-icon">
                    <Icon size={17} />
                  </span>
                  <h3 className="card-title">{svc.title}</h3>
                </div>
                <span className={badgeClass}>
                  <span className={dotClass} />
                  {svc.statusText}
                </span>
              </div>

              <p style={{ fontSize: '13px', color: 'var(--text-secondary)', lineHeight: 1.55 }}>
                {svc.description}
              </p>

              {svc.detail && (
                <p style={{ fontSize: '12px', color: 'var(--text-muted)', wordBreak: 'break-word' }}>
                  {svc.detail}
                </p>
              )}
            </div>
          );
        })}
      </section>

      {/* Collapsible Developer Notes so beginners aren't overwhelmed */}
      <details className="details-box">
        <summary className="details-summary">
          <span>Developer Setup Notes (URLs &amp; startup commands)</span>
          <ChevronDown size={16} className="details-chevron" />
        </summary>
        <div className="details-body" style={{ display: 'flex', flexDirection: 'column', gap: '12px', fontSize: '13px' }}>
          <div style={{ color: 'var(--text-secondary)' }}>
            <strong>Application Server URL:</strong> <code>{api.backendUrl}</code>
          </div>
          <div style={{ color: 'var(--text-secondary)' }}>
            <strong>AI Service URL (via Backend Proxy):</strong>{' '}
            <code>{api.aiUrl || 'Routed securely through Spring Boot (/api/system/status)'}</code>
          </div>
          <div style={{ color: 'var(--text-secondary)' }}>
            <strong>Environment Variable:</strong> Set <code>VITE_API_BASE_URL</code> to your deployed backend URL during Render static-site build.
          </div>
          <div style={{ padding: '12px', background: 'var(--bg-page)', borderRadius: '8px', border: '1px solid var(--border)' }}>
            <div style={{ fontWeight: 600, marginBottom: '4px' }}>Start AI Service</div>
            <code style={{ color: 'var(--text-secondary)' }}>
              cd ai-service; python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
            </code>
          </div>
          <div style={{ padding: '12px', background: 'var(--bg-page)', borderRadius: '8px', border: '1px solid var(--border)' }}>
            <div style={{ fontWeight: 600, marginBottom: '4px' }}>Start Application Server</div>
            <code style={{ color: 'var(--text-secondary)' }}>
              cd backend; mvn spring-boot:run
            </code>
          </div>
          <div style={{ padding: '12px', background: 'var(--bg-page)', borderRadius: '8px', border: '1px solid var(--border)' }}>
            <div style={{ fontWeight: 600, marginBottom: '4px' }}>Start Website</div>
            <code style={{ color: 'var(--text-secondary)' }}>
              cd frontend; npm run dev
            </code>
          </div>
        </div>
      </details>
    </div>
  );
}
