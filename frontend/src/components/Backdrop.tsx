export function Backdrop() {
  return (
    <div className="kc-backdrop no-print" aria-hidden="true">
      <div className="kc-backdrop-mesh" />
      <div className="kc-backdrop-grid" />
      <svg
        className="kc-backdrop-contours"
        viewBox="0 0 1440 900"
        preserveAspectRatio="xMidYMid slice"
      >
        <defs>
          <linearGradient id="kc-arc-em" x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stopColor="#123c34" stopOpacity="0.14" />
            <stop offset="100%" stopColor="#1f6b5a" stopOpacity="0.02" />
          </linearGradient>
          <linearGradient id="kc-arc-au" x1="100%" y1="0%" x2="0%" y2="100%">
            <stop offset="0%" stopColor="#d96f24" stopOpacity="0.16" />
            <stop offset="100%" stopColor="#f2a541" stopOpacity="0.02" />
          </linearGradient>
        </defs>
        <g fill="none" strokeWidth="1.2">
          <circle cx="1320" cy="110" r="240" stroke="url(#kc-arc-au)" />
          <circle cx="1320" cy="110" r="350" stroke="url(#kc-arc-au)" strokeDasharray="4 8" />
          <circle cx="1320" cy="110" r="470" stroke="url(#kc-arc-au)" />
          <circle cx="110" cy="810" r="260" stroke="url(#kc-arc-em)" />
          <circle cx="110" cy="810" r="390" stroke="url(#kc-arc-em)" strokeDasharray="3 9" />
          <path
            d="M -60,290 C 260,210 520,380 860,280 C 1140,198 1310,260 1520,185"
            stroke="url(#kc-arc-em)"
            strokeWidth="1.4"
          />
          <path
            d="M -60,330 C 280,255 540,415 880,320 C 1160,242 1320,295 1520,225"
            stroke="url(#kc-arc-au)"
            strokeWidth="1.1"
          />
        </g>
      </svg>
      <div className="kc-backdrop-grain" />
    </div>
  );
}
