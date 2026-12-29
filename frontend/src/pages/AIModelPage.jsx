import React, { useState, useEffect, useCallback } from 'react';
import {
  Play,
  Square,
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  FlaskConical,
} from 'lucide-react';
import api from '../api/client';

function getModelStatusMeta(rawStatus) {
  switch (rawStatus) {
    case 'running':
      return { label: 'Training in progress', cls: 'badge badge-blue', dot: 'dot dot-blue' };
    case 'stopping':
      return { label: 'Stopping...', cls: 'badge badge-yellow', dot: 'dot dot-yellow' };
    case 'completed':
      return { label: 'Training completed', cls: 'badge badge-green', dot: 'dot dot-green' };
    case 'error':
      return { label: 'Error', cls: 'badge badge-red', dot: 'dot dot-red' };
    case 'unavailable':
      return { label: 'Offline', cls: 'badge badge-red', dot: 'dot dot-red' };
    case 'idle':
    default:
      return { label: 'Ready', cls: 'badge badge-green', dot: 'dot dot-green' };
  }
}

export default function AIModelPage({ onRefreshStatus }) {
  const [numEpisodes, setNumEpisodes] = useState(5);
  const [maxStepsPerEpisode, setMaxStepsPerEpisode] = useState(180);
  const [demand, setDemand] = useState('medium');
  const [seed, setSeed] = useState(42);

  const [evalMode, setEvalMode] = useState('dqn');
  const [evalSteps, setEvalSteps] = useState(300);

  const [trainingStatus, setTrainingStatus] = useState(null);
  const [history, setHistory] = useState([]);
  const [evalResult, setEvalResult] = useState(null);
  const [errorMsg, setErrorMsg] = useState(null);
  const [infoMsg, setInfoMsg] = useState(null);
  const [busy, setBusy] = useState(false);

  const loadData = useCallback(async () => {
    const [statusRes, historyRes] = await Promise.allSettled([
      api.getAiTrainingStatus(),
      api.getAiTrainingHistory(),
    ]);
    if (statusRes.status === 'fulfilled' && statusRes.value) {
      setTrainingStatus(statusRes.value);
    } else if (statusRes.status === 'rejected') {
      setTrainingStatus({ status: 'unavailable' });
    }
    if (historyRes.status === 'fulfilled' && historyRes.value) {
      const list = historyRes.value.history || historyRes.value.episodes || [];
      setHistory(Array.isArray(list) ? list : []);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const rawStatus = trainingStatus?.status || 'idle';
  const isTraining = rawStatus === 'running' || rawStatus === 'stopping';

  useEffect(() => {
    const interval = setInterval(loadData, isTraining ? 2000 : 8000);
    return () => clearInterval(interval);
  }, [isTraining, loadData]);

  const handleStartTraining = async () => {
    if (busy) return;
    setErrorMsg(null);
    setInfoMsg(null);
    setBusy(true);
    try {
      await api.startTraining({
        numEpisodes: Number(numEpisodes),
        maxStepsPerEpisode: Number(maxStepsPerEpisode),
        demand,
        seed: Number(seed),
      });
      setInfoMsg(`Training started for ${numEpisodes} episodes.`);
      await loadData();
      if (onRefreshStatus) await onRefreshStatus();
    } catch (err) {
      setErrorMsg(`Could not start training: ${err.message}`);
    } finally {
      setBusy(false);
    }
  };

  const handleStopTraining = async () => {
    if (busy) return;
    setErrorMsg(null);
    setInfoMsg(null);
    setBusy(true);
    try {
      await api.stopTraining();
      setInfoMsg('Training stopped.');
      await loadData();
      if (onRefreshStatus) await onRefreshStatus();
    } catch (err) {
      setErrorMsg(`Could not stop training: ${err.message}`);
    } finally {
      setBusy(false);
    }
  };

  const handleEvaluate = async () => {
    if (busy || isTraining) return;
    setErrorMsg(null);
    setInfoMsg(null);
    setEvalResult(null);
    setBusy(true);
    try {
      const res = await api.evaluateModel({
        mode: evalMode,
        demand,
        maxSteps: Number(evalSteps),
        seed: Number(seed),
      });
      setEvalResult(res);
      setInfoMsg(
        `Test run completed and saved as Experiment #${res?.experiment?.id ?? '—'}.`
      );
      await loadData();
      if (onRefreshStatus) await onRefreshStatus();
    } catch (err) {
      setErrorMsg(`Test run failed: ${err.message}`);
    } finally {
      setBusy(false);
    }
  };

  const currentEpisode = trainingStatus?.current_episode ?? 0;
  const totalEpisodes = trainingStatus?.total_episodes ?? 0;
  const progressPct =
    trainingStatus?.progress_pct ??
    (totalEpisodes > 0 ? Math.round((currentEpisode / totalEpisodes) * 100) : 0);
  const currentReward = trainingStatus?.current_reward;
  const ckptExists = Boolean(trainingStatus?.checkpoint_exists || trainingStatus?.checkpoint_meta);
  const statusMeta = getModelStatusMeta(rawStatus);

  // Dynamic chart scaling for real reward history
  const rewards = history.map((h) => Number(h.reward ?? 0));
  const minR = rewards.length ? Math.min(...rewards) : -1;
  const maxR = rewards.length ? Math.max(...rewards) : 1;
  const rSpan = Math.max(maxR - minR, 0.001);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
      {errorMsg && (
        <div className="alert alert-error">
          <div className="alert-content">
            <AlertTriangle size={16} />
            <span>{errorMsg}</span>
          </div>
        </div>
      )}

      {infoMsg && !errorMsg && (
        <div className="alert alert-success">
          <div className="alert-content">
            <CheckCircle2 size={16} />
            <span>{infoMsg}</span>
          </div>
        </div>
      )}

      {/* Simple Explanation Card */}
      <section className="card">
        <div className="card-header" style={{ marginBottom: '10px' }}>
          <h2 className="card-title" style={{ fontSize: '18px' }}>
            About the AI Model (DQN)
          </h2>
          <span className={statusMeta.cls}>
            <span className={statusMeta.dot} />
            {statusMeta.label}
          </span>
        </div>
        <p style={{ fontSize: '15px', color: 'var(--text-secondary)', lineHeight: 1.65 }}>
          DQN is the AI algorithm that learns how to control traffic signals by observing
          traffic conditions and improving its decisions through experience.
        </p>
      </section>

      {/* Key Model Status Cards */}
      <section className="stats-grid" aria-label="AI Model Overview">
        <div className="stat-card">
          <span className="stat-label">Model Status</span>
          <div className="stat-value" style={{ fontSize: '20px' }}>
            {statusMeta.label}
          </div>
          <div className="stat-helper">Current AI service state</div>
        </div>

        <div className="stat-card">
          <span className="stat-label">Training Episodes</span>
          <div className="stat-value">
            {currentEpisode}
            <span className="stat-unit">/ {totalEpisodes}</span>
          </div>
          <div className="stat-helper">Practice rounds completed</div>
        </div>

        <div className="stat-card">
          <span className="stat-label">Current Reward</span>
          <div className="stat-value">
            {currentReward != null ? Number(currentReward).toFixed(2) : '—'}
          </div>
          <div className="stat-helper">Higher reward means smoother traffic</div>
        </div>

        <div className="stat-card">
          <span className="stat-label">Model Availability</span>
          <div
            className="stat-value"
            style={{
              fontSize: '20px',
              color: ckptExists ? 'var(--success-text)' : 'var(--text-muted)',
            }}
          >
            {ckptExists ? 'Available' : 'Not trained yet'}
          </div>
          <div className="stat-helper">
            {trainingStatus?.checkpoint_meta?.episode != null
              ? `Saved after ${trainingStatus.checkpoint_meta.episode} episodes`
              : 'Train the model to create a saved version'}
          </div>
        </div>
      </section>

      {/* Training Progress & Start Button */}
      <section className="card">
        <div className="card-header">
          <div>
            <h3 className="card-title">Model Training</h3>
            <p className="card-subtitle">
              Start training to let the AI practice managing traffic signals.
            </p>
          </div>
          <span style={{ fontSize: '14px', fontWeight: 600, color: 'var(--primary)' }}>
            {progressPct}%
          </span>
        </div>

        <div className="progress-track" style={{ marginBottom: '20px' }}>
          <div
            className="progress-fill"
            style={{ width: `${Math.min(100, Math.max(0, progressPct))}%` }}
          />
        </div>

        <div
          style={{
            display: 'flex',
            flexWrap: 'wrap',
            alignItems: 'flex-end',
            gap: '14px',
          }}
        >
          <div className="form-field">
            <label className="form-label" htmlFor="train-episodes">Episodes</label>
            <input
              id="train-episodes"
              type="number"
              min={1}
              max={10000}
              className="form-input"
              style={{ width: '100px' }}
              value={numEpisodes}
              onChange={(e) => setNumEpisodes(e.target.value)}
              disabled={isTraining || busy}
            />
          </div>

          <div className="form-field">
            <label className="form-label" htmlFor="train-demand">Traffic Level</label>
            <select
              id="train-demand"
              className="form-select"
              value={demand}
              onChange={(e) => setDemand(e.target.value)}
              disabled={isTraining || busy}
            >
              <option value="low">Low traffic</option>
              <option value="medium">Medium traffic</option>
              <option value="high">High traffic</option>
            </select>
          </div>

          {!isTraining ? (
            <button
              type="button"
              className="btn btn-primary"
              onClick={handleStartTraining}
              disabled={busy || rawStatus === 'unavailable'}
            >
              <Play size={16} />
              {busy ? 'Starting...' : 'Start Training'}
            </button>
          ) : (
            <button
              type="button"
              className="btn btn-danger"
              onClick={handleStopTraining}
              disabled={busy}
            >
              <Square size={16} />
              Stop Training
            </button>
          )}
        </div>
      </section>

      {/* Reward Progress Chart */}
      <section className="card">
        <div className="card-header">
          <div>
            <h3 className="card-title">Training Progress Over Time</h3>
            <p className="card-subtitle">
              Shows how the AI reward score changes after each training episode ({history.length} recorded).
            </p>
          </div>
        </div>

        {history.length < 2 ? (
          <div
            style={{
              padding: '32px 16px',
              textAlign: 'center',
              color: 'var(--text-muted)',
              background: 'var(--bg-page)',
              borderRadius: '8px',
              border: '1px solid var(--border)',
              fontSize: '14px',
            }}
          >
            {history.length === 1
              ? `1 episode recorded (reward: ${Number(history[0].reward ?? 0).toFixed(2)}). Complete at least 2 episodes to display the chart.`
              : 'No training history yet. Click Start Training to record progress.'}
          </div>
        ) : (
          <div style={{ width: '100%', height: '180px' }}>
            <svg width="100%" height="100%" viewBox="0 0 600 180" preserveAspectRatio="none">
              <line x1="20" y1="30" x2="580" y2="30" stroke="#e2e8f0" strokeDasharray="4 4" />
              <line x1="20" y1="90" x2="580" y2="90" stroke="#e2e8f0" strokeDasharray="4 4" />
              <line x1="20" y1="150" x2="580" y2="150" stroke="#e2e8f0" strokeDasharray="4 4" />
              <path
                d={history
                  .map((pt, idx) => {
                    const x = 20 + (idx / (history.length - 1)) * 560;
                    const y = 150 - ((Number(pt.reward ?? 0) - minR) / rSpan) * 120;
                    return `${idx === 0 ? 'M' : 'L'} ${x} ${y}`;
                  })
                  .join(' ')}
                fill="none"
                stroke="#2563eb"
                strokeWidth="2.5"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
            <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '12px', color: 'var(--text-muted)', marginTop: '6px' }}>
              <span>Episode 1</span>
              <span>Min: {minR.toFixed(1)} &middot; Max: {maxR.toFixed(1)}</span>
              <span>Episode {history.length}</span>
            </div>
          </div>
        )}
      </section>

      {/* Collapsible Evaluation & Extra Options (preserves existing feature) */}
      <details className="details-box">
        <summary className="details-summary">
          <span>Run a Test Evaluation &amp; Extra Training Options</span>
          <ChevronDown size={16} className="details-chevron" />
        </summary>
        <div className="details-body" style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(160px, 1fr))', gap: '14px' }}>
            <div className="form-field">
              <label className="form-label" htmlFor="train-steps">Steps per Episode</label>
              <input
                id="train-steps"
                type="number"
                min={60}
                max={7200}
                className="form-input"
                value={maxStepsPerEpisode}
                onChange={(e) => setMaxStepsPerEpisode(e.target.value)}
                disabled={isTraining || busy}
              />
            </div>

            <div className="form-field">
              <label className="form-label" htmlFor="train-seed">Random Seed</label>
              <input
                id="train-seed"
                type="number"
                min={0}
                className="form-input"
                value={seed}
                onChange={(e) => setSeed(e.target.value)}
                disabled={isTraining || busy}
              />
            </div>
          </div>

          <div style={{ borderTop: '1px solid var(--border)', paddingTop: '16px' }}>
            <p style={{ fontSize: '13px', color: 'var(--text-secondary)', marginBottom: '12px' }}>
              Run a saved test simulation and store its results for the Performance Comparison page.
            </p>
            <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'flex-end', gap: '14px' }}>
              <div className="form-field">
                <label className="form-label" htmlFor="eval-mode">Controller</label>
                <select
                  id="eval-mode"
                  className="form-select"
                  value={evalMode}
                  onChange={(e) => setEvalMode(e.target.value)}
                  disabled={isTraining || busy}
                >
                  <option value="dqn">SmartFlow AI</option>
                  <option value="fixed_time">Fixed-Time</option>
                </select>
              </div>

              <div className="form-field">
                <label className="form-label" htmlFor="eval-steps">Duration (seconds)</label>
                <input
                  id="eval-steps"
                  type="number"
                  min={60}
                  max={7200}
                  className="form-input"
                  style={{ width: '110px' }}
                  value={evalSteps}
                  onChange={(e) => setEvalSteps(e.target.value)}
                  disabled={isTraining || busy}
                />
              </div>

              <button
                type="button"
                className="btn btn-secondary"
                onClick={handleEvaluate}
                disabled={isTraining || busy || rawStatus === 'unavailable'}
              >
                <FlaskConical size={15} />
                {busy ? 'Running...' : 'Evaluate & Save Run'}
              </button>
            </div>

            {evalResult?.summary && (
              <div className="alert alert-info" style={{ marginTop: '14px' }}>
                <div className="alert-content" style={{ flexWrap: 'wrap' }}>
                  <strong>Latest Test Result:</strong>
                  <span>Avg Wait: {evalResult.summary.avg_waiting_time}s</span>
                  <span>&middot; Avg Queue: {evalResult.summary.avg_queue_length} vehicles</span>
                  <span>&middot; Avg Travel: {evalResult.summary.avg_travel_time}s</span>
                  <span>&middot; Throughput: {evalResult.summary.throughput_vph} veh/hr</span>
                </div>
              </div>
            )}
          </div>
        </div>
      </details>
    </div>
  );
}
