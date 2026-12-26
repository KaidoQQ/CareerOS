import React from "react";

// Each ribbon has a moving centreline and a second wave that twists its edges.
const ribbons = [
  { period: 10, phase: 0.3, direction: 1, height: 101 },
  { period: 13, phase: 2.4, direction: -1, height: 144 },
  { period: 16, phase: 4.1, direction: 1, height: 166 },
];

function strand({ phase, direction, height }, edge, time) {
  const turn = 2 * Math.PI * time;
  const travel = turn * direction;
  const amplitude = 54 + 20 * Math.sin(turn + phase);
  const width = 39 + 15 * Math.cos(turn * 2 + phase);
  const points = Array.from({ length: 10 }, (_, i) => {
    const x = i / 9;
    const crest = 9 * x - travel + phase;
    const twist = 7 * x + travel - phase;
    const y = height + amplitude * Math.sin(crest)
      + 15 * Math.cos(13 * x + travel + phase)
      + edge * width * Math.cos(twist);
    return Math.round(y);
  });
  // Cubic interpolation keeps adjacent segments tangent through every pose.
  const slope = points.map((_, i) =>
    Math.round((points[Math.min(i + 1, 9)] - points[Math.max(i - 1, 0)]) / 6));
  let path = 'M0 ' + points[0];
  for (let i = 1; i < points.length; i++) {
    path += 'c40 ' + slope[i - 1] + ' 80 ' + (points[i] - points[i - 1] - slope[i])
      + ' 120 ' + (points[i] - points[i - 1]);
  }
  return path;
}

const motion = typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)");
function subscribe(callback) {
  motion.addEventListener("change", callback);
  return () => motion.removeEventListener("change", callback);
}

export const CopperWave = React.memo(function CopperWave({ count = 36 }) {
  const animated = React.useSyncExternalStore(subscribe, () => !motion.matches, () => true);
  return (
    <svg xmlns="http://www.w3.org/2000/svg" className="copper-wave" viewBox="0 0 1080 260"
      preserveAspectRatio="none" aria-hidden="true">
      <defs>
        <linearGradient id="silk" gradientUnits="userSpaceOnUse" x2="1080">
          <stop stopColor="#ff9751" stopOpacity=".36" />
          <stop offset=".34" stopColor="#ff7138" stopOpacity=".32" />
          <stop offset=".65" stopColor="#ff833b" />
          <stop offset=".86" stopColor="#ffce91" />
          <stop offset="1" stopColor="#ff883c" />
        </linearGradient>
      </defs>
      {ribbons.map(ribbon => (
        <g key={ribbon.phase} fill="none" stroke="url(#silk)">
          {Array.from({ length: count }, (_, i) => {
            const u = i / (count - 1);
            const frame = t => strand(ribbon, u * 2 - 1, t);
            const start = frame(0);
            const poses = animated && [start, ...Array.from({ length: 15 }, (_, j) => frame((j + 1) / 16)), start];
            return (
              <path key={i} d={start} opacity={(0.68 - u * .58).toFixed(2)} strokeWidth={i ? 1 : 2}>
                {animated && <animate attributeName="d" dur={ribbon.period + "s"} repeatCount="indefinite"
                  values={poses.join(";")} />}
              </path>
            );
          })}
        </g>
      ))}
    </svg>
  );
});
