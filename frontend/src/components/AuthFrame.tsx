"use client";
import { useT } from "@/lib/i18n";
import { LangToggle } from "./AppShell";
import { LogoMark } from "./Logo";

export function AuthFrame({ title, children }: { title: string; children: React.ReactNode }) {
  const { t } = useT();
  return (
    <div className="grid min-h-screen lg:grid-cols-[1.12fr_1fr]">
      <section className="kc-auth-hero relative hidden overflow-hidden p-12 text-white lg:flex lg:flex-col lg:justify-between">
        <div className="kc-auth-grid pointer-events-none absolute inset-0 opacity-60" aria-hidden="true" />
        <div className="kc-backdrop-grain pointer-events-none" aria-hidden="true" />

        <div className="relative z-10 flex items-center gap-3 text-xl font-bold tracking-tight">
          <span className="rounded-xl ring-1 ring-white/20 shadow-lg">
            <LogoMark size={44} />
          </span>
          <span>{t.appName}</span>
        </div>

        <div className="relative z-10 my-auto max-w-xl py-8">
          <div className="mb-9 overflow-hidden rounded-2xl border border-white/14 bg-white/[0.05] p-6 shadow-[0_24px_60px_-24px_rgba(0,0,0,0.6)] backdrop-blur-md">
            <div className="mb-4 flex items-center justify-between text-xs tracking-wider text-white/65 uppercase">
              <span>P10 / P50 / P90</span>
              <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-400/25 bg-emerald-400/12 px-2.5 py-0.5 font-semibold text-emerald-300">
                <span className="size-1.5 rounded-full bg-emerald-300" aria-hidden="true" />
                Live · 14d
              </span>
            </div>
            <svg viewBox="0 0 600 220" className="w-full" aria-hidden="true">
              <defs>
                <linearGradient id="kc-band" x1="0%" y1="0%" x2="100%" y2="0%">
                  <stop offset="0%" stopColor="#1f7a66" stopOpacity="0.32" />
                  <stop offset="60%" stopColor="#2ca58d" stopOpacity="0.48" />
                  <stop offset="100%" stopColor="#f2a541" stopOpacity="0.28" />
                </linearGradient>
                <linearGradient id="kc-line" x1="0%" y1="0%" x2="100%" y2="0%">
                  <stop offset="0%" stopColor="#f4b562" />
                  <stop offset="100%" stopColor="#ff8b38" />
                </linearGradient>
                <filter id="kc-glow" x="-15%" y="-15%" width="130%" height="130%">
                  <feGaussianBlur stdDeviation="4" result="blur" />
                  <feMerge>
                    <feMergeNode in="blur" />
                    <feMergeNode in="SourceGraphic" />
                  </feMerge>
                </filter>
              </defs>
              {[45, 95, 145, 195].map((y) => (
                <line key={y} x1="0" y1={y} x2="600" y2={y} stroke="#ffffff" strokeOpacity="0.08" strokeDasharray="3 6" />
              ))}
              {[58, 164, 270, 376, 482].map((x, i) => (
                <rect key={x} x={x} y={176 - i * 16} width="32" height={34 + i * 16} rx="6" fill="#ffffff" opacity="0.1" />
              ))}
              <path
                d="M0,152 C115,134 215,104 328,82 C428,62 518,48 600,32 L600,104 C518,118 428,132 328,150 C215,170 115,186 0,200 Z"
                fill="url(#kc-band)"
              />
              <path
                d="M0,176 C115,158 215,126 328,112 C428,95 518,76 600,62"
                fill="none"
                stroke="url(#kc-line)"
                strokeWidth="4.5"
                strokeLinecap="round"
                filter="url(#kc-glow)"
              />
              <circle cx="600" cy="62" r="7" fill="#ffd28a" filter="url(#kc-glow)" />
            </svg>
            <div className="mt-4 grid grid-cols-3 gap-2 border-t border-white/10 pt-3.5 text-xs">
              <div className="rounded-lg bg-white/[0.04] px-3 py-2">
                <div className="text-white/50">Oracle 23ai</div>
                <div className="mt-0.5 font-semibold text-white">FIFO Ledger</div>
              </div>
              <div className="rounded-lg bg-white/[0.04] px-3 py-2">
                <div className="text-white/50">Open-Meteo</div>
                <div className="mt-0.5 font-semibold text-[#f6be6f]">Weather Sync</div>
              </div>
              <div className="rounded-lg bg-white/[0.04] px-3 py-2">
                <div className="text-white/50">POS & Chain</div>
                <div className="mt-0.5 font-semibold text-emerald-300">Multi-Branch</div>
              </div>
            </div>
          </div>

          <p className="max-w-lg text-3xl leading-[1.2] font-bold tracking-[-0.02em] text-white xl:text-[34px]">
            {t.tagline}
          </p>
        </div>

        <p className="relative z-10 text-sm text-white/60">{t.subtitle}</p>
      </section>

      <section className="relative flex flex-col p-6 sm:p-10">
        <div className="flex justify-end"><LangToggle variant="light" /></div>
        <div className="m-auto w-full max-w-md">
          <div className="mb-6 lg:hidden">
            <div className="flex items-center gap-2.5 text-lg font-bold tracking-tight text-navy">
              <LogoMark size={34} /> {t.appName}
            </div>
            <p className="mt-1 text-sm text-muted">{t.subtitle}</p>
          </div>
          <div className="panel relative overflow-hidden p-7 shadow-[0_24px_56px_-24px_rgba(15,42,36,0.22)] sm:p-8">
            <div className="absolute inset-x-0 top-0 h-1 bg-gradient-to-r from-navy via-blue to-accent" aria-hidden="true" />
            <h1 className="mb-6 text-2xl font-bold tracking-[-0.02em] text-ink">{title}</h1>
            {children}
          </div>
        </div>
      </section>
    </div>
  );
}
