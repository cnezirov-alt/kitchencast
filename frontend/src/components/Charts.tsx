"use client";

export function PairBars({ data, labels }: {
  data: { label: string; a: number; b: number }[]; labels: [string, string];
}) {
  const W = 720, H = 240, padL = 44, padR = 20, padY = 36;
  const max = Math.max(1, ...data.flatMap((d) => [d.a, d.b]));
  const bw = Math.max(6, Math.min(22, (W - padL - padR) / Math.max(1, data.length) / 2.8));
  const x = (i: number) => padL + (i + 0.5) * ((W - padL - padR) / Math.max(1, data.length));
  const y = (v: number) => H - padY - (v / max) * (H - padY * 2);
  const labelEvery = data.length > 10 ? 3 : data.length > 7 ? 2 : 1;
  return (
    <figure>
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label={`${labels[0]} / ${labels[1]}`}>
        <defs>
          <linearGradient id="kc-bar-actual" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#1b6152" />
            <stop offset="100%" stopColor="#0f362f" />
          </linearGradient>
          <linearGradient id="kc-bar-forecast" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#f09a43" />
            <stop offset="100%" stopColor="#d96f24" />
          </linearGradient>
        </defs>
        {[0, 0.5, 1].map((f) => {
          const val = Math.round(max * f);
          const yy = y(val);
          return (
            <g key={f}>
              <line x1={padL} y1={yy} x2={W - padR} y2={yy} stroke={f === 0 ? "#d2ccc0" : "#e9e4d9"} />
              <text x={padL - 6} y={yy + 4} textAnchor="end" fontSize="11" fill="#55655e">{val}</text>
            </g>
          );
        })}
        {data.map((d, i) => (
          <g key={d.label}>
            <rect x={x(i) - bw} y={y(d.a)} width={bw} height={H - padY - y(d.a)} fill="url(#kc-bar-actual)" rx="3" />
            <rect x={x(i)} y={y(d.b)} width={bw} height={H - padY - y(d.b)} fill="url(#kc-bar-forecast)" rx="3" />
            {i % labelEvery === 0 && (
              <text x={x(i)} y={H - padY + 16} textAnchor="middle" fontSize="11" fill="#55655e">{d.label}</text>
            )}
          </g>
        ))}
      </svg>
      <figcaption className="mt-2 flex gap-5 text-sm text-muted">
        <span className="inline-flex items-center gap-1.5">
          <span className="inline-block size-3 rounded-xs bg-navy" />
          {labels[0]}
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="inline-block size-3 rounded-xs bg-accent" />
          {labels[1]}
        </span>
      </figcaption>
    </figure>
  );
}

export function HBars({ data, format, empty }: { data: { label: string; value: number }[]; format: (v: number) => string; empty?: string }) {
  if (data.length === 0) return <p className="text-sm text-muted">{empty ?? "—"}</p>;
  const max = Math.max(1, ...data.map((d) => Math.abs(d.value)));
  return (
    <ul className="space-y-2.5">
      {data.map((d) => (
        <li key={d.label} className="grid grid-cols-[160px_1fr_auto] items-center gap-3 text-sm">
          <span className="truncate font-medium text-ink">{d.label}</span>
          <span className="h-3 overflow-hidden rounded-full bg-[#e9e3d7]">
            <span
              className="block h-3 rounded-full bg-gradient-to-r from-[#d96f24] to-[#f09a43]"
              style={{ width: `${(Math.abs(d.value) / max) * 100}%` }}
            />
          </span>
          <span className="font-medium tabular-nums text-ink">{format(d.value)}</span>
        </li>
      ))}
    </ul>
  );
}
