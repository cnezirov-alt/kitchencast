export function LogoMark({ size = 32 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 200 200" aria-hidden="true">
      <rect x="20" y="20" width="160" height="160" rx="28" fill="#123c34" />
      <path d="M42,132 a58,58 0 0 1 116,0 z" fill="#1f6b5a" />
      <rect x="34" y="132" width="132" height="10" rx="5" fill="#ffffff" />
      <circle cx="100" cy="68" r="7" fill="#ffffff" />
      <path d="M58,120 L80,104 L98,112 L122,88 L142,80" fill="none" stroke="#f2a541" strokeWidth="9"
            strokeLinecap="round" strokeLinejoin="round" />
      <circle cx="142" cy="80" r="9" fill="#f2a541" />
    </svg>
  );
}
