import React, { useState, useEffect, useCallback } from 'react';
import { RefreshCw, AlertTriangle } from 'lucide-react';
import api from '../api/client';

const SCENARIO_LABELS = {
  normal: 'Normal',
  accident: 'Accident',
  heavy_rain: 'Heavy Rain',
  waterlogging: 'Waterlogging',
  peak_hour: 'Peak-Hour',
  road_construction: 'Construction',
};

const CHART_CONFIG = [
  {
    key: 'avgWaitingTime',
    title: 'Average Waiting Time',
    unit: 'seconds',
    shortUnit: 's',
    lowerIsBetter: true,
    meaning: 'average time a vehicle spends stopped at the intersection',
  },
  {
    key: 'avgQueueLength',
    title: 'Average Queue Length',
    unit: 'vehicles',
    shortUnit: 'veh',
    lowerIsBetter: true,
    meaning: 'average number of vehicles waiting in line',
  },
  {
    key: 'avgTravelTime',
    title: 'Average Travel Time',
    unit: 'seconds',
    shortUnit: 's',
    lowerIsBetter: true,
    meaning: 'average total time a vehicle takes to pass through the intersection',
  },
  {
    key: 'throughput',
    title: 'Vehicle Throughput',
    unit: 'vehicles/hour',
    shortUnit: 'veh/hr',
    lowerIsBetter: false,
    meaning: 'number of vehicles able to pass through the intersection per hour',
  },
];

function getScenarioName(exp) {
  const key = (exp?.scenarioType || 'normal').toLowerCase();
  return SCENARIO_LABELS[key] || key;
}

function getRunLabel(exp) {
  const ctrl = exp.strategy === 'dqn' ? 'SmartFlow AI' : 'Fixed-Time';
  const sc = getScenarioName(exp);
  const parts = [sc];
  if (exp.demand) parts.push(`${exp.demand}`);
  if (exp.durationSeconds != null) parts.push(`${exp.durationSeconds}s`);
  if (exp.status && exp.status.toLowerCase() !== 'completed') {
    parts.push(exp.status.toLowerCase());
  }
  return `#${exp.id} · ${ctrl} (${parts.join(', ')})`;
}

function getShortLabel(exp, fallback) {
  if (!exp) return fallback;
  const ctrl = exp.strategy === 'dqn' ? 'SmartFlow AI' : 'Fixed-Time';
  const sc = getScenarioName(exp);
  return `${ctrl} · ${sc}`;
}

function formatMetricValue(val, key) {
  if (val == null) return 'N/A';
  const n = Number(val);
  if (key === 'throughput') return `${Math.round(n)}`;
  if (Math.abs(n) > 0 && Math.abs(n) < 10) return n.toFixed(2);
  return n.toFixed(1);
}

function getPlainExplanation(item, cfg, runA, runB) {
  const b = item?.baseline != null ? Number(item.baseline) : null;
  const a = item?.ai != null ? Number(item.ai) : null;
  if (b === null || a === null || b === 0) {
    return `Not enough data to compare ${cfg.title.toLowerCase()} yet.`;
  }

  const labelA = getShortLabel(runA, 'Run A');
  const labelB = getShortLabel(runB, 'Run B');
  const diffPct = Math.abs(((a - b) / b) * 100).toFixed(1);
  const strA = formatMetricValue(b, cfg.key);
  const strB = formatMetricValue(a, cfg.key);

  if (a === b) {
    return `Both ${labelA} and ${labelB} achieved the exact same ${cfg.meaning} (${strB} ${cfg.unit}).`;
  }

  if (cfg.lowerIsBetter) {
    if (a < b) {
      return `${labelB} reduced the ${cfg.meaning} by ${diffPct}% compared to ${labelA} (${strB} vs ${strA} ${cfg.unit}).`;
    }
    return `In this comparison, ${labelB} had ${diffPct}% higher ${cfg.meaning} than ${labelA} (${strB} vs ${strA} ${cfg.unit}).`;
  } else {
    if (a > b) {
      return `${labelB} increased the ${cfg.meaning} by ${diffPct}% compared to ${labelA} (${strB} vs ${strA} ${cfg.unit}).`;
    }
    return `In this comparison, ${labelB} had ${diffPct}% lower ${cfg.meaning} than ${labelA} (${strB} vs ${strA} ${cfg.unit}).`;
  }
}

function ComparisonBarChart({ cfg, item, runA, runB }) {
  const b = item?.baseline != null ? Number(item.baseline) : 0;
  const a = item?.ai != null ? Number(item.ai) : 0;
  const maxVal = Math.max(b, a, 1);

  const bHeight = Math.max(6, Math.round((b / maxVal) * 120));
  const aHeight = Math.max(6, Math.round((a / maxVal) * 120));

  const formatVal = (v, raw) => {
    if (raw == null) return 'N/A';
    return formatMetricValue(v, cfg.key);
  };

  const hasPct = typeof item?.improvementPct === 'number';
  const isBetter = hasPct && item.improvementPct > 0;
  const isWorse = hasPct && item.improvementPct < 0;

  return (
    <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
      <div className="card-header" style={{ marginBottom: 0 }}>
        <div>
          <h3 className="card-title">{cfg.title}</h3>
          <p className="card-subtitle">
            Measured in {cfg.unit} ({cfg.lowerIsBetter ? 'lower is better' : 'higher is better'})
          </p>
        </div>
        {hasPct && (
          <span className={`badge ${isBetter ? 'badge-green' : isWorse ? 'badge-red' : 'badge-gray'}`}>
            {item.improvementPct > 0 ? '+' : ''}
            {item.improvementPct.toFixed(1)}%
          </span>
        )}
      </div>

      <div
        style={{
          height: '190px',
          display: 'flex',
          alignItems: 'flex-end',
          justifyContent: 'center',
          gap: '40px',
          padding: '16px 20px 10px',
          background: 'var(--bg-page)',
          borderRadius: '8px',
          border: '1px solid var(--border)',
        }}
      >
        <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '8px', width: '135px' }}>
          <span style={{ fontSize: '14px', fontWeight: 700, color: 'var(--text-primary)' }}>
            {formatVal(b, item?.baseline)}{' '}
            <span style={{ fontSize: '11px', fontWeight: 500, color: 'var(--text-muted)' }}>
              {cfg.shortUnit}
            </span>
          </span>
          <div
            style={{
              width: '56px',
              height: `${bHeight}px`,
              background: '#94a3b8',
              borderRadius: '6px 6px 0 0',
              transition: 'height 0.3s ease',
            }}
          />
          <span style={{ fontSize: '12px', fontWeight: 500, color: 'var(--text-secondary)', textAlign: 'center' }}>
            {getShortLabel(runA, 'Run A')}
          </span>
        </div>

        <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '8px', width: '135px' }}>
          <span style={{ fontSize: '14px', fontWeight: 700, color: 'var(--primary)' }}>
            {formatVal(a, item?.ai)}{' '}
            <span style={{ fontSize: '11px', fontWeight: 500, color: 'var(--text-muted)' }}>
              {cfg.shortUnit}
            </span>
          </span>
          <div
            style={{
              width: '56px',
              height: `${aHeight}px`,
              background: '#2563eb',
              borderRadius: '6px 6px 0 0',
              transition: 'height 0.3s ease',
            }}
          />
          <span style={{ fontSize: '12px', fontWeight: 600, color: 'var(--text-primary)', textAlign: 'center' }}>
            {getShortLabel(runB, 'Run B')}
          </span>
        </div>
      </div>

      <p style={{ fontSize: '13px', color: 'var(--text-secondary)', lineHeight: 1.55 }}>
        {getPlainExplanation(item, cfg, runA, runB)}
      </p>
    </div>
  );
}

function pickDefaultPair(list) {
  const baselines = list.filter((e) => e.strategy === 'fixed_time');
  const ais = list.filter((e) => e.strategy === 'dqn');
  if (!baselines.length || !ais.length) {
    return [list[0] || null, list[1] || null];
  }

  let best = { a: baselines[0], b: ais[0], score: -1 };
  for (const base of baselines) {
    for (const ai of ais) {
      let score = 0;
      if ((base.status || '').toLowerCase() === 'completed') score += 8;
      if ((ai.status || '').toLowerCase() === 'completed') score += 8;
      if ((base.scenarioType || 'normal') === (ai.scenarioType || 'normal')) score += 6;
      if (base.demand && ai.demand && base.demand === ai.demand) score += 4;
      if (base.durationSeconds != null && ai.durationSeconds != null && base.durationSeconds === ai.durationSeconds) {
        score += base.durationSeconds >= 180 ? 5 : 2;
      }
      if ((base.durationSeconds ?? 0) >= 180) score += 2;
      if ((ai.durationSeconds ?? 0) >= 180) score += 2;
      if (
        score > best.score ||
        (score === best.score && (ai.id ?? 0) + (base.id ?? 0) > (best.b?.id ?? 0) + (best.a?.id ?? 0))
      ) {
        best = { a: base, b: ai, score };
      }
    }
  }
  return [best.a, best.b];
}

export default function ComparisonPage() {
  const [experiments, setExperiments] = useState([]);
  const [baselineId, setBaselineId] = useState('');
  const [aiId, setAiId] = useState('');
  const [presetMode, setPresetMode] = useState('ft_vs_dqn');
  const [compData, setCompData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState(null);
  const [presetNotice, setPresetNotice] = useState(null);

  const loadExperiments = useCallback(async () => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const exps = await api.getExperiments();
      const list = Array.isArray(exps) ? exps : [];
      setExperiments(list);
      const [first, second] = pickDefaultPair(list);

      setBaselineId((prev) =>
        prev && list.some((e) => String(e.id) === String(prev))
          ? prev
          : first
          ? String(first.id)
          : ''
      );
      setAiId((prev) =>
        prev && list.some((e) => String(e.id) === String(prev))
          ? prev
          : second
          ? String(second.id)
          : ''
      );
    } catch (err) {
      setErrorMsg(`Could not load experiments: ${err.message}`);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadExperiments();
  }, [loadExperiments]);

  useEffect(() => {
    if (!baselineId || !aiId || baselineId === aiId) {
      setCompData(null);
      return;
    }
    let cancelled = false;
    async function loadCompare() {
      setErrorMsg(null);
      try {
        const res = await api.compareExperiments(baselineId, aiId);
        if (!cancelled) setCompData(res);
      } catch (err) {
        if (!cancelled) {
          setCompData(null);
          setErrorMsg(`Could not compare selected runs: ${err.message}`);
        }
      }
    }
    loadCompare();
    return () => {
      cancelled = true;
    };
  }, [baselineId, aiId]);

  const applyPreset = (mode) => {
    setPresetMode(mode);
    setPresetNotice(null);
    if (mode === 'ft_vs_dqn') {
      const [a, b] = pickDefaultPair(experiments);
      if (a && b && a.id !== b.id) {
        setBaselineId(String(a.id));
        setAiId(String(b.id));
      } else {
        setPresetNotice('Run at least one Fixed-Time and one SmartFlow AI experiment to compare.');
      }
      return;
    }

    const normalRuns = experiments.filter((e) => (e.scenarioType || 'normal') === 'normal');
    const scenarioRuns = experiments.filter((e) => (e.scenarioType || 'normal') === mode);
    if (!normalRuns.length || !scenarioRuns.length) {
      setPresetNotice(
        `No saved runs for both Normal and ${SCENARIO_LABELS[mode] || mode} yet. Run both from Traffic Scenarios first.`
      );
      return;
    }

    // Prefer same controller, matching duration (>= 180s), and completed runs
    let best = { a: normalRuns[0], b: scenarioRuns[0], score: -1 };
    for (const n of normalRuns) {
      for (const s of scenarioRuns) {
        let score = 0;
        if ((n.status || '').toLowerCase() === 'completed') score += 4;
        if ((s.status || '').toLowerCase() === 'completed') score += 4;
        if (n.strategy === s.strategy) score += 6;
        if (n.demand === s.demand) score += 2;
        if (n.durationSeconds != null && s.durationSeconds != null && n.durationSeconds === s.durationSeconds) {
          score += n.durationSeconds >= 180 ? 5 : 2;
        }
        if ((n.durationSeconds ?? 0) >= 180) score += 2;
        if ((s.durationSeconds ?? 0) >= 180) score += 2;
        if (
          score > best.score ||
          (score === best.score && (n.id ?? 0) + (s.id ?? 0) > (best.a?.id ?? 0) + (best.b?.id ?? 0))
        ) {
          best = { a: n, b: s, score };
        }
      }
    }
    setBaselineId(String(best.a.id));
    setAiId(String(best.b.id));
  };

  const runA = experiments.find((e) => String(e.id) === String(baselineId)) || null;
  const runB = experiments.find((e) => String(e.id) === String(aiId)) || null;
  const metrics = compData?.comparison || null;

  const mismatchNotes = [];
  if (runA && runB) {
    if (runA.demand !== runB.demand) {
      mismatchNotes.push(`different traffic levels (${runA.demand || 'unknown'} vs ${runB.demand || 'unknown'})`);
    }
    if (runA.durationSeconds !== runB.durationSeconds) {
      mismatchNotes.push(`different durations (${runA.durationSeconds ?? '—'}s vs ${runB.durationSeconds ?? '—'}s)`);
    }
    if (
      (runA.status || '').toLowerCase() !== 'completed' ||
      (runB.status || '').toLowerCase() !== 'completed'
    ) {
      mismatchNotes.push('one of the selected runs did not finish normally');
    }
  }

  const presets = [
    { id: 'ft_vs_dqn', label: 'Fixed-Time vs DQN' },
    { id: 'accident', label: 'Normal vs Accident' },
    { id: 'heavy_rain', label: 'Normal vs Heavy Rain' },
    { id: 'waterlogging', label: 'Normal vs Waterlogging' },
    { id: 'peak_hour', label: 'Normal vs Peak-Hour' },
    { id: 'road_construction', label: 'Normal vs Construction' },
  ];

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

      <section className="card">
        <div className="card-header" style={{ marginBottom: '14px' }}>
          <div>
            <h2 className="card-title" style={{ fontSize: '18px' }}>
              Performance &amp; Scenario Comparison
            </h2>
            <p className="card-subtitle">
              Compare saved Fixed-Time vs SmartFlow AI runs or compare Normal traffic against any real-world scenario.
            </p>
          </div>
          <button type="button" className="btn btn-secondary btn-sm" onClick={loadExperiments}>
            <RefreshCw size={14} />
            Refresh
          </button>
        </div>

        {/* Quick Comparison Presets */}
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px', marginBottom: '16px' }}>
          {presets.map((p) => (
            <button
              key={p.id}
              type="button"
              className={presetMode === p.id ? 'btn btn-primary btn-sm' : 'btn btn-secondary btn-sm'}
              onClick={() => applyPreset(p.id)}
            >
              {p.label}
            </button>
          ))}
        </div>

        {presetNotice && (
          <div className="alert alert-info" style={{ marginBottom: '14px' }}>
            <div className="alert-content">{presetNotice}</div>
          </div>
        )}

        <div
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))',
            gap: '16px',
          }}
        >
          <div className="form-field">
            <label className="form-label" htmlFor="compare-baseline">
              Reference Run (A)
            </label>
            <select
              id="compare-baseline"
              className="form-select"
              value={baselineId}
              onChange={(e) => setBaselineId(e.target.value)}
              disabled={experiments.length === 0}
            >
              {experiments.length === 0 ? (
                <option value="">No saved runs yet</option>
              ) : (
                experiments.map((e) => (
                  <option key={e.id} value={String(e.id)}>
                    {getRunLabel(e)}
                  </option>
                ))
              )}
            </select>
          </div>

          <div className="form-field">
            <label className="form-label" htmlFor="compare-ai">
              Compared Run (B)
            </label>
            <select
              id="compare-ai"
              className="form-select"
              value={aiId}
              onChange={(e) => setAiId(e.target.value)}
              disabled={experiments.length === 0}
            >
              {experiments.length === 0 ? (
                <option value="">No saved runs yet</option>
              ) : (
                experiments.map((e) => (
                  <option key={e.id} value={String(e.id)}>
                    {getRunLabel(e)}
                  </option>
                ))
              )}
            </select>
          </div>
        </div>

        {mismatchNotes.length > 0 && (
          <div className="alert alert-warning" style={{ marginTop: '14px' }}>
            <div className="alert-content">
              <AlertTriangle size={16} />
              <span>
                Note: For a fair comparison, choose matching completed runs ({mismatchNotes.join('; ')}).
              </span>
            </div>
          </div>
        )}
      </section>

      {loading ? (
        <div className="card" style={{ textAlign: 'center', padding: '40px', color: 'var(--text-muted)' }}>
          Loading saved simulation results...
        </div>
      ) : !metrics ? (
        <div className="card" style={{ textAlign: 'center', padding: '40px 24px' }}>
          <h3 className="card-title" style={{ marginBottom: '8px' }}>
            Select two different experiments to compare
          </h3>
          <p style={{ fontSize: '14px', color: 'var(--text-secondary)', maxWidth: '520px', margin: '0 auto' }}>
            All charts show actual saved simulation results from the database.
          </p>
        </div>
      ) : (
        <section className="two-col-grid">
          {CHART_CONFIG.map((cfg) => (
            <ComparisonBarChart
              key={cfg.key}
              cfg={cfg}
              item={metrics[cfg.key]}
              runA={runA}
              runB={runB}
            />
          ))}
        </section>
      )}
    </div>
  );
}
