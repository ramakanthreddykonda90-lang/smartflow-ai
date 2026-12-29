import React, { useState, useEffect } from 'react';
import { getSignalColors } from '../utils/signals';

const INITIAL_VEHICLES = [
  { id: 1, approach: 'north', lane: 0, pos: 50, color: '#2563eb' },
  { id: 2, approach: 'north', lane: 1, pos: 105, color: '#ffffff' },
  { id: 3, approach: 'south', lane: 0, pos: 340, color: '#16a34a' },
  { id: 4, approach: 'south', lane: 1, pos: 290, color: '#eab308' },
  { id: 5, approach: 'east', lane: 0, pos: 330, color: '#dc2626' },
  { id: 6, approach: 'east', lane: 1, pos: 280, color: '#2563eb' },
  { id: 7, approach: 'west', lane: 0, pos: 70, color: '#64748b' },
  { id: 8, approach: 'west', lane: 1, pos: 120, color: '#16a34a' },
];

export default function IntersectionView({
  currentPhase = 0,
  phaseName = 'North-South Green',
  phaseDuration = 0,
  metrics = null,
  isSimulating = false,
  strategy = 'dqn',
  effectiveMode = null,
  signalState = '',
  scenario = null,
}) {
  const signals = getSignalColors(currentPhase);
  const queues = metrics?.queue_lengths || { north: 0, south: 0, east: 0, west: 0 };
  const livePositions = Array.isArray(metrics?.vehicle_positions) ? metrics.vehicle_positions : null;
  const usingLivePositions = isSimulating && livePositions !== null;
  const [vehicles, setVehicles] = useState(INITIAL_VEHICLES);

  const incidentActive = Boolean(scenario?.incident_active);
  const affectedEdge = incidentActive ? scenario?.affected_edge : null;
  const scenarioType = scenario?.scenario_type || 'normal';
  const isRainActive = incidentActive && scenarioType === 'heavy_rain';

  const getApproachTag = (dir) => {
    if (!incidentActive) return null;
    if (isRainActive) return { text: 'RAIN', bg: '#dbeafe', color: '#1e40af' };
    if (affectedEdge === `${dir}_in`) {
      if (scenarioType === 'accident') return { text: 'ACCIDENT', bg: '#fee2e2', color: '#991b1b' };
      if (scenarioType === 'waterlogging') return { text: 'FLOODED', bg: '#e0f2fe', color: '#075985' };
      if (scenarioType === 'road_construction') return { text: 'WORK ZONE', bg: '#fef3c7', color: '#92400e' };
    }
    return null;
  };

  useEffect(() => {
    if (!isSimulating || usingLivePositions) return;

    const interval = setInterval(() => {
      setVehicles((prev) =>
        prev.map((veh) => {
          let { approach, pos } = veh;
          const nsGreen = signals.ns === 'green';
          const nsYellow = signals.ns === 'yellow';
          const ewGreen = signals.ew === 'green';
          const ewYellow = signals.ew === 'yellow';

          if (approach === 'north') {
            const stopLine = 148;
            const canPass = nsGreen || (nsYellow && pos > stopLine - 24);
            if (!canPass && pos >= stopLine - 22 && pos <= stopLine) {
              return veh;
            }
            pos = pos + 2.2;
            if (pos > 395) pos = 8;
          } else if (approach === 'south') {
            const stopLine = 252;
            const canPass = nsGreen || (nsYellow && pos < stopLine + 24);
            if (!canPass && pos <= stopLine + 22 && pos >= stopLine) {
              return veh;
            }
            pos = pos - 2.2;
            if (pos < 0) pos = 388;
          } else if (approach === 'east') {
            const stopLine = 252;
            const canPass = ewGreen || (ewYellow && pos < stopLine + 24);
            if (!canPass && pos <= stopLine + 22 && pos >= stopLine) {
              return veh;
            }
            pos = pos - 2.2;
            if (pos < 0) pos = 388;
          } else if (approach === 'west') {
            const stopLine = 148;
            const canPass = ewGreen || (ewYellow && pos > stopLine - 24);
            if (!canPass && pos >= stopLine - 22 && pos <= stopLine) {
              return veh;
            }
            pos = pos + 2.2;
            if (pos > 395) pos = 8;
          }

          return { ...veh, pos };
        })
      );
    }, 50);

    return () => clearInterval(interval);
  }, [signals.ns, signals.ew, isSimulating, usingLivePositions]);

  const renderLightHead = (color, orientation = 'vertical') => {
    const light = (active, onColor, offColor) => (
      <div
        style={{
          width: '11px',
          height: '11px',
          borderRadius: '50%',
          background: active ? onColor : offColor,
          boxShadow: active ? `0 0 6px ${onColor}` : 'none',
        }}
      />
    );

    return (
      <div
        style={{
          display: 'flex',
          flexDirection: orientation === 'vertical' ? 'column' : 'row',
          gap: '4px',
          padding: '4px',
          background: '#1e293b',
          borderRadius: '8px',
          border: '1px solid #334155',
        }}
        aria-label={`Traffic light ${color}`}
      >
        {light(color === 'red', '#ef4444', '#451a1a')}
        {light(color === 'yellow', '#eab308', '#423512')}
        {light(color === 'green', '#22c55e', '#143822')}
      </div>
    );
  };

  const controllerLabel =
    effectiveMode === 'fixed_time_fallback'
      ? 'Fixed-Time Fallback'
      : strategy === 'dqn'
      ? 'SmartFlow AI'
      : 'Fixed-Time';

  return (
    <div className="card">
      <div className="card-header">
        <div>
          <h3 className="card-title">Traffic Intersection</h3>
          <p className="card-subtitle">
            {controllerLabel} &middot; {phaseName} ({phaseDuration}s)
            {signalState ? ` · TraCI Live` : ''}
          </p>
        </div>
        <div style={{ display: 'flex', gap: '8px', alignItems: 'center' }}>
          <span className={`badge ${signals.ns === 'green' ? 'badge-green' : signals.ns === 'yellow' ? 'badge-yellow' : 'badge-red'}`}>
            <span className={`dot dot-${signals.ns}`} />
            N-S: {signals.ns.toUpperCase()}
          </span>
          <span className={`badge ${signals.ew === 'green' ? 'badge-green' : signals.ew === 'yellow' ? 'badge-yellow' : 'badge-red'}`}>
            <span className={`dot dot-${signals.ew}`} />
            E-W: {signals.ew.toUpperCase()}
          </span>
        </div>
      </div>

      <div style={{ display: 'flex', justifyContent: 'center' }}>
        <div
          style={{
            position: 'relative',
            width: '100%',
            maxWidth: '400px',
            aspectRatio: '1 / 1',
            background: '#e8f1e4',
            borderRadius: '10px',
            border: '1px solid var(--border)',
            overflow: 'hidden',
          }}
        >
          {/* Scale inner 400x400 diagram cleanly with responsive wrapper */}
          <div
            style={{
              position: 'absolute',
              inset: 0,
            }}
          >
            {/* North-South Road */}
            <div
              style={{
                position: 'absolute',
                top: 0,
                left: '36%',
                width: '28%',
                height: '100%',
                background: '#475569',
              }}
            >
              <div
                style={{
                  position: 'absolute',
                  top: 0,
                  left: '50%',
                  height: '100%',
                  borderLeft: '2px dashed rgba(255, 255, 255, 0.7)',
                }}
              />
            </div>

            {/* East-West Road */}
            <div
              style={{
                position: 'absolute',
                top: '36%',
                left: 0,
                width: '100%',
                height: '28%',
                background: '#475569',
              }}
            >
              <div
                style={{
                  position: 'absolute',
                  top: '50%',
                  left: 0,
                  width: '100%',
                  borderTop: '2px dashed rgba(255, 255, 255, 0.7)',
                }}
              />
            </div>

            {/* Center Box */}
            <div
              style={{
                position: 'absolute',
                top: '36%',
                left: '36%',
                width: '28%',
                height: '28%',
                background: '#334155',
              }}
            />

            {/* White Stop Lines */}
            <div style={{ position: 'absolute', top: '35.5%', left: '36%', width: '14%', height: '3px', background: '#ffffff' }} />
            <div style={{ position: 'absolute', bottom: '35.5%', right: '36%', width: '14%', height: '3px', background: '#ffffff' }} />
            <div style={{ position: 'absolute', bottom: '36%', left: '35.5%', width: '3px', height: '14%', background: '#ffffff' }} />
            <div style={{ position: 'absolute', top: '36%', right: '35.5%', width: '3px', height: '14%', background: '#ffffff' }} />

            {/* Visual Lane Hazard Marker when Accident / Waterlogging / Construction is active */}
            {incidentActive && affectedEdge && (() => {
              const target = scenario?.affected_target || '';
              const lane1 = target.endsWith('_1');
              const markerColor =
                scenarioType === 'accident'
                  ? 'rgba(220, 38, 38, 0.88)'
                  : scenarioType === 'waterlogging'
                  ? 'rgba(14, 165, 233, 0.82)'
                  : 'rgba(217, 119, 6, 0.9)';
              const styleByEdge = {
                north_in: { top: '18%', left: lane1 ? '44%' : '37%', width: '6%', height: '12px' },
                south_in: { bottom: '18%', left: lane1 ? '50.5%' : '57.5%', width: '6%', height: '12px' },
                west_in: { left: '18%', top: lane1 ? '50.5%' : '57.5%', width: '12px', height: '6%' },
                east_in: { right: '18%', top: lane1 ? '43.5%' : '36.5%', width: '12px', height: '6%' },
              }[affectedEdge];
              if (!styleByEdge) return null;
              return (
                <div
                  title={scenario?.status_message || 'Affected lane'}
                  style={{
                    position: 'absolute',
                    ...styleByEdge,
                    background: markerColor,
                    border: '1px solid #ffffff',
                    borderRadius: '3px',
                    zIndex: 4,
                  }}
                />
              );
            })()}

            {/* Signal Heads */}
            <div style={{ position: 'absolute', top: '23%', left: '28%' }}>
              {renderLightHead(signals.ns, 'vertical')}
            </div>
            <div style={{ position: 'absolute', bottom: '23%', right: '28%' }}>
              {renderLightHead(signals.ns, 'vertical')}
            </div>
            <div style={{ position: 'absolute', bottom: '28%', left: '23%' }}>
              {renderLightHead(signals.ew, 'horizontal')}
            </div>
            <div style={{ position: 'absolute', top: '28%', right: '23%' }}>
              {renderLightHead(signals.ew, 'horizontal')}
            </div>

            {/* Vehicles (real SUMO TraCI positions when running, schematic when idle) */}
            {usingLivePositions
              ? livePositions.map((v) => (
                  <div
                    key={v.id}
                    title={`${v.id} (${v.speed} m/s)`}
                    style={{
                      position: 'absolute',
                      left: `${v.x}%`,
                      top: `${v.y}%`,
                      width: '12px',
                      height: '20px',
                      borderRadius: '3px',
                      background: v.stopped ? '#dc2626' : '#2563eb',
                      border: '1px solid rgba(255, 255, 255, 0.9)',
                      transform: `translate(-50%, -50%) rotate(${v.angle}deg) translateY(50%)`,
                      transition: 'top 0.35s linear, left 0.35s linear',
                    }}
                  />
                ))
              : vehicles.map((v) => {
                  let leftPct = 0;
                  let topPct = 0;
                  let rot = 0;

                  if (v.approach === 'north') {
                    leftPct = v.lane === 0 ? 39 : 44.5;
                    topPct = (v.pos / 400) * 100;
                    rot = 180;
                  } else if (v.approach === 'south') {
                    leftPct = v.lane === 0 ? 52.5 : 58;
                    topPct = (v.pos / 400) * 100;
                    rot = 0;
                  } else if (v.approach === 'west') {
                    leftPct = (v.pos / 400) * 100;
                    topPct = v.lane === 0 ? 52 : 57.5;
                    rot = 90;
                  } else if (v.approach === 'east') {
                    leftPct = (v.pos / 400) * 100;
                    topPct = v.lane === 0 ? 38.5 : 44;
                    rot = 270;
                  }

                  return (
                    <div
                      key={v.id}
                      style={{
                        position: 'absolute',
                        left: `${leftPct}%`,
                        top: `${topPct}%`,
                        width: '10px',
                        height: '18px',
                        borderRadius: '3px',
                        background: v.color,
                        border: '1px solid rgba(15, 23, 42, 0.25)',
                        transform: `translate(-50%, -50%) rotate(${rot}deg)`,
                        transition: 'top 0.05s linear, left 0.05s linear',
                      }}
                    />
                  );
                })}

            {/* Direction Labels */}
            {[
              { dir: 'north', label: 'North', style: { top: '10px', left: '10px' } },
              { dir: 'east', label: 'East', style: { top: '10px', right: '10px' } },
              { dir: 'west', label: 'West', style: { bottom: '10px', left: '10px' } },
              { dir: 'south', label: 'South', style: { bottom: '10px', right: '10px' } },
            ].map(({ dir, label, style }) => {
              const tag = getApproachTag(dir);
              return (
                <div
                  key={dir}
                  style={{
                    position: 'absolute',
                    ...style,
                    background: tag ? tag.bg : 'rgba(255, 255, 255, 0.92)',
                    border: tag ? `1px solid ${tag.color}` : '1px solid var(--border)',
                    borderRadius: '6px',
                    padding: '4px 8px',
                    fontSize: '12px',
                    color: tag ? tag.color : 'var(--text-primary)',
                    display: 'flex',
                    flexDirection: 'column',
                    gap: '1px',
                  }}
                >
                  <div>
                    <strong>{label}</strong> &middot; {queues[dir] || 0} waiting
                  </div>
                  {tag && (
                    <span style={{ fontSize: '10px', fontWeight: 700, letterSpacing: '0.03em' }}>
                      {tag.text}
                    </span>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      </div>

      {/* Signal Legend */}
      <div
        style={{
          display: 'flex',
          justifyContent: 'center',
          gap: '16px',
          marginTop: '14px',
          fontSize: '12px',
          color: 'var(--text-muted)',
        }}
      >
        <span style={{ display: 'inline-flex', alignItems: 'center', gap: '6px' }}>
          <span className="dot dot-red" /> Stop
        </span>
        <span style={{ display: 'inline-flex', alignItems: 'center', gap: '6px' }}>
          <span className="dot dot-yellow" /> Prepare to stop
        </span>
        <span style={{ display: 'inline-flex', alignItems: 'center', gap: '6px' }}>
          <span className="dot dot-green" /> Go
        </span>
      </div>
    </div>
  );
}
