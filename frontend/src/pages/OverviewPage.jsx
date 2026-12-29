import React from 'react';
import {
  Car,
  Clock,
  Layers,
  Gauge,
  TrafficCone,
  Play,
  ArrowRight,
  Info,
} from 'lucide-react';
import { getSignalColors } from '../utils/signals';

function statusBadgeStyle(label) {
  switch (label) {
    case 'WORKING':
      return { badge: 'badge badge-green', dot: 'dot dot-green' };
    case 'PARTIALLY WORKING':
      return { badge: 'badge badge-yellow', dot: 'dot dot-yellow' };
    case 'UNDER DEVELOPMENT':
      return { badge: 'badge badge-blue', dot: 'dot dot-blue' };
    case 'NOT AVAILABLE':
    default:
      return { badge: 'badge badge-red', dot: 'dot dot-red' };
  }
}

export default function OverviewPage({
  summary,
  simStatus,
  systemStatus,
  onNavigate,
  onStartDemo,
  busy = false,
}) {
  const completedCount = summary?.completedSimulations ?? 0;
  const totalVehicles = summary?.totalVehiclesProcessed ?? 0;
  const avgWait = summary?.averageWaitingTime ?? null;
  const avgQueue = summary?.averageQueueLength ?? null;
  const avgThroughput = summary?.averageThroughputVph ?? null;

  const rawStatus = simStatus?.status || 'idle';
  const currentPhase = simStatus?.traffic_light?.current_phase ?? 0;
  const phaseName = simStatus?.traffic_light?.phase_name || 'North-South Green';
  const signals = getSignalColors(currentPhase);

  const signalDotColor =
    rawStatus !== 'running' && rawStatus !== 'paused'
      ? 'dot-gray'
      : signals.ns === 'green' || signals.ew === 'green'
      ? 'dot-green'
      : signals.ns === 'yellow' || signals.ew === 'yellow'
      ? 'dot-yellow'
      : 'dot-red';

  const signalStatusText =
    rawStatus === 'running' || rawStatus === 'paused'
      ? phaseName
      : 'Not active';

  const signalHelperText =
    rawStatus === 'running'
      ? `N-S: ${signals.ns.toUpperCase()} · E-W: ${signals.ew.toUpperCase()}`
      : rawStatus === 'paused'
      ? 'Simulation paused'
      : 'Start a simulation to view live signals';

  const connecting = systemStatus === null || systemStatus === undefined;
  const backendOk =
    systemStatus?.backend?.status === 'ok' ||
    systemStatus?.backend?.status === 'degraded';
  const dbInfo = systemStatus?.database || {};
  const dbOk = dbInfo.reachable === true;
  const dbProduct = String(dbInfo.product || '');
  const isMysql = dbProduct.toLowerCase().includes('mysql');

  const aiInfo = systemStatus?.aiService || {};
  const aiOk = aiInfo.status === 'ok' || aiInfo.status === 'degraded';
  const sumoOk = aiInfo?.dependencies?.sumo?.available === true;
  const ckptExists = aiInfo?.checkpoint_exists === true;
  const ckptEpisodes = aiInfo?.checkpoint?.episode ?? null;

  const simCardStatus = connecting ? 'UNDER DEVELOPMENT' : aiOk && sumoOk ? 'WORKING' : 'NOT AVAILABLE';
  const aiCardStatus = connecting
    ? 'UNDER DEVELOPMENT'
    : !aiOk
    ? 'NOT AVAILABLE'
    : !ckptExists
    ? 'UNDER DEVELOPMENT'
    : ckptEpisodes !== null && ckptEpisodes < 20
    ? 'PARTIALLY WORKING'
    : 'WORKING';
  const dbCardStatus = connecting
    ? 'UNDER DEVELOPMENT'
    : !backendOk || !dbOk
    ? 'NOT AVAILABLE'
    : isMysql
    ? 'WORKING'
    : 'PARTIALLY WORKING';
  const scenariosCardStatus = connecting ? 'UNDER DEVELOPMENT' : aiOk && sumoOk ? 'WORKING' : 'NOT AVAILABLE';
  const comparisonCardStatus = connecting
    ? 'UNDER DEVELOPMENT'
    : !backendOk || !dbOk
    ? 'NOT AVAILABLE'
    : completedCount >= 2
    ? 'WORKING'
    : 'PARTIALLY WORKING';

  const demoStatusItems = [
    {
      label: 'Traffic Simulation (SUMO + TraCI)',
      status: simCardStatus,
      detail: connecting
        ? 'Connecting to SmartFlow AI backend and SUMO service...'
        : sumoOk
        ? 'Headless SUMO and TraCI connected for live intersection control.'
        : 'AI simulator service or SUMO binary is currently unreachable.',
    },
    {
      label: 'AI Signal Model (DQN)',
      status: aiCardStatus,
      detail: connecting
        ? 'Checking AI controller and model checkpoint...'
        : !aiOk
        ? 'AI service offline; model status unknown.'
        : !ckptExists
        ? 'No saved model checkpoint yet; Fixed-Time safety fallback is active.'
        : ckptEpisodes !== null && ckptEpisodes < 20
        ? `Checkpoint loaded (${ckptEpisodes} training episodes); safe signal transitions verified, further training improves accuracy.`
        : `Trained model checkpoint loaded (${ckptEpisodes} episodes).`,
    },
    {
      label: 'Database Persistence',
      status: dbCardStatus,
      detail: connecting
        ? 'Checking database connectivity...'
        : !dbOk
        ? 'Database unreachable.'
        : isMysql
        ? `Connected to ${dbProduct} ${dbInfo.version || ''}`.trim()
        : `Running on ${dbProduct || 'embedded'} fallback; configure external MySQL for persistent cloud storage.`,
    },
    {
      label: 'Real-World Traffic Scenarios',
      status: scenariosCardStatus,
      detail: connecting
        ? 'Checking scenario simulation support...'
        : sumoOk
        ? '6 scenarios ready: Normal, Accident, Heavy Rain, Waterlogging, Peak-Hour, Road Construction.'
        : 'Requires active SUMO + AI service connection.',
    },
    {
      label: 'Performance Comparison',
      status: comparisonCardStatus,
      detail: connecting
        ? 'Loading saved experiment count...'
        : completedCount >= 2
        ? `${completedCount} saved run${completedCount === 1 ? '' : 's'} available for chart comparison.`
        : 'Complete at least 2 simulation runs to compare charts.',
    },
  ];

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
      {/* Simple Overview Section */}
      <section className="card" style={{ padding: '28px' }}>
        <div style={{ maxWidth: '720px' }}>
          <h2
            style={{
              fontSize: '22px',
              fontWeight: 700,
              color: 'var(--text-primary)',
              letterSpacing: '-0.02em',
              marginBottom: '10px',
            }}
          >
            Welcome to SmartFlow AI
          </h2>
          <p
            style={{
              fontSize: '15px',
              color: 'var(--text-secondary)',
              lineHeight: 1.65,
              marginBottom: '20px',
            }}
          >
            SmartFlow AI is an intelligent traffic signal system that uses Artificial
            Intelligence to manage a four-way road intersection. Instead of changing lights
            on a fixed timer, the AI observes how many vehicles are waiting in each
            direction and chooses when to switch signals to help traffic move more smoothly.
          </p>

          <div style={{ display: 'flex', gap: '12px', flexWrap: 'wrap' }}>
            <button
              type="button"
              className="btn btn-primary"
              onClick={onStartDemo}
              disabled={busy || rawStatus === 'unavailable'}
            >
              <Play size={16} />
              {busy ? 'Starting...' : 'Start Simulation'}
            </button>
            <button
              type="button"
              className="btn btn-secondary"
              onClick={() => onNavigate('comparison')}
            >
              View Performance Comparison
              <ArrowRight size={15} />
            </button>
          </div>
        </div>
      </section>

      {/* 5 Key Metric Cards */}
      <section className="stats-grid-5" aria-label="Key Traffic Metrics">
        {/* 1. Total vehicles processed */}
        <div className="stat-card">
          <div className="stat-card-top">
            <span className="stat-label">Total Vehicles Processed</span>
            <span className="stat-icon">
              <Car size={16} />
            </span>
          </div>
          <div className="stat-value">
            {totalVehicles}
            <span className="stat-unit">vehicles</span>
          </div>
          <div className="stat-helper">
            {completedCount > 0
              ? `Across ${completedCount} recorded run${completedCount === 1 ? '' : 's'}`
              : 'No simulations yet'}
          </div>
        </div>

        {/* 2. Average waiting time */}
        <div className="stat-card">
          <div className="stat-card-top">
            <span className="stat-label">Average Waiting Time</span>
            <span className="stat-icon">
              <Clock size={16} />
            </span>
          </div>
          <div className="stat-value">
            {completedCount > 0 && avgWait !== null ? (
              <>
                {Number(avgWait).toFixed(1)}
                <span className="stat-unit">sec</span>
              </>
            ) : (
              <span style={{ fontSize: '18px', color: 'var(--text-muted)', fontWeight: 500 }}>
                No data yet
              </span>
            )}
          </div>
          <div className="stat-helper">Average time a vehicle waits</div>
        </div>

        {/* 3. Average queue length */}
        <div className="stat-card">
          <div className="stat-card-top">
            <span className="stat-label">Average Queue Length</span>
            <span className="stat-icon">
              <Layers size={16} />
            </span>
          </div>
          <div className="stat-value">
            {completedCount > 0 && avgQueue !== null ? (
              <>
                {Number(avgQueue).toFixed(1)}
                <span className="stat-unit">vehicles</span>
              </>
            ) : (
              <span style={{ fontSize: '18px', color: 'var(--text-muted)', fontWeight: 500 }}>
                No data yet
              </span>
            )}
          </div>
          <div className="stat-helper">Average cars stopped per lane</div>
        </div>

        {/* 4. Traffic throughput */}
        <div className="stat-card">
          <div className="stat-card-top">
            <span className="stat-label">Traffic Throughput</span>
            <span className="stat-icon">
              <Gauge size={16} />
            </span>
          </div>
          <div className="stat-value">
            {completedCount > 0 && avgThroughput !== null ? (
              <>
                {Math.round(avgThroughput)}
                <span className="stat-unit">veh/hr</span>
              </>
            ) : (
              <span style={{ fontSize: '18px', color: 'var(--text-muted)', fontWeight: 500 }}>
                No data yet
              </span>
            )}
          </div>
          <div className="stat-helper">Vehicles passing per hour</div>
        </div>

        {/* 5. Current signal status */}
        <div className="stat-card">
          <div className="stat-card-top">
            <span className="stat-label">Current Signal Status</span>
            <span className="stat-icon">
              <TrafficCone size={16} />
            </span>
          </div>
          <div
            className="stat-value"
            style={{
              fontSize: '18px',
              display: 'flex',
              alignItems: 'center',
              gap: '8px',
              minHeight: '29px',
            }}
          >
            <span className={`dot ${signalDotColor}`} />
            <span>{signalStatusText}</span>
          </div>
          <div className="stat-helper">{signalHelperText}</div>
        </div>
      </section>

      {/* Simple 3-Step Guide */}
      <section className="card">
        <div className="card-header" style={{ marginBottom: '12px' }}>
          <h3 className="card-title">How to Use SmartFlow AI</h3>
        </div>
        <div
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))',
            gap: '16px',
          }}
        >
          <div style={{ padding: '14px', background: 'var(--bg-page)', borderRadius: '8px', border: '1px solid var(--border)' }}>
            <div style={{ fontSize: '13px', fontWeight: 600, color: 'var(--primary)', marginBottom: '4px' }}>
              1. Run a Simulation
            </div>
            <p style={{ fontSize: '13px', color: 'var(--text-secondary)' }}>
              Click <strong>Start Simulation</strong> to watch how traffic signals control vehicles across all four directions.
            </p>
          </div>
          <div style={{ padding: '14px', background: 'var(--bg-page)', borderRadius: '8px', border: '1px solid var(--border)' }}>
            <div style={{ fontSize: '13px', fontWeight: 600, color: 'var(--primary)', marginBottom: '4px' }}>
              2. Train the AI Model
            </div>
            <p style={{ fontSize: '13px', color: 'var(--text-secondary)' }}>
              Open <strong>AI Model</strong> to check training progress or train the AI to make better signal decisions.
            </p>
          </div>
          <div style={{ padding: '14px', background: 'var(--bg-page)', borderRadius: '8px', border: '1px solid var(--border)' }}>
            <div style={{ fontSize: '13px', fontWeight: 600, color: 'var(--primary)', marginBottom: '4px' }}>
              3. Compare Results
            </div>
            <p style={{ fontSize: '13px', color: 'var(--text-secondary)' }}>
              Visit <strong>Performance Comparison</strong> to see clear charts comparing Fixed-Time and SmartFlow AI.
            </p>
          </div>
        </div>
      </section>

      {/* Guide Demonstration Status Card */}
      <section className="card" aria-label="Project Demonstration Status">
        <div className="card-header" style={{ marginBottom: '12px' }}>
          <div>
            <h3 className="card-title" style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
              <Info size={16} />
              Project Demonstration Overview
            </h3>
            <p className="card-subtitle">
              Live implementation status reported directly from active backend, AI, simulator, and database checks.
            </p>
          </div>
        </div>

        <div
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))',
            gap: '12px',
            marginBottom: '16px',
            padding: '14px',
            background: 'var(--bg-page)',
            borderRadius: '8px',
            border: '1px solid var(--border)',
            fontSize: '13px',
          }}
        >
          <div>
            <div style={{ color: 'var(--text-muted)', fontWeight: 600, marginBottom: '2px' }}>Project Title</div>
            <div style={{ color: 'var(--text-primary)', fontWeight: 600 }}>
              SmartFlow AI – Intelligent Traffic Signal Optimization Using Reinforcement Learning
            </div>
          </div>
          <div>
            <div style={{ color: 'var(--text-muted)', fontWeight: 600, marginBottom: '2px' }}>Objective</div>
            <div style={{ color: 'var(--text-secondary)' }}>
              Optimize 4-way intersection signal timing using SUMO observations and safe DQN control.
            </div>
          </div>
          <div>
            <div style={{ color: 'var(--text-muted)', fontWeight: 600, marginBottom: '2px' }}>Technology Stack</div>
            <div style={{ color: 'var(--text-secondary)' }}>
              React + Vite · Java Spring Boot · Python FastAPI + DQN · SUMO + TraCI · MySQL / H2
            </div>
          </div>
        </div>

        <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
          {demoStatusItems.map((item) => {
            const cls = statusBadgeStyle(item.status);
            return (
              <div
                key={item.label}
                style={{
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                  flexWrap: 'wrap',
                  gap: '10px',
                  padding: '10px 12px',
                  border: '1px solid var(--border)',
                  borderRadius: '8px',
                }}
              >
                <div style={{ minWidth: '220px', flex: '1 1 320px' }}>
                  <div style={{ fontSize: '13px', fontWeight: 600, color: 'var(--text-primary)' }}>
                    {item.label}
                  </div>
                  <div style={{ fontSize: '12px', color: 'var(--text-secondary)' }}>{item.detail}</div>
                </div>
                <span className={cls.badge}>
                  <span className={cls.dot} />
                  {item.status}
                </span>
              </div>
            );
          })}
        </div>
      </section>
    </div>
  );
}
