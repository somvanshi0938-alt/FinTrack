export default function BrandLogo({ compact = false, lightText = true }) {
  return (
    <div className="flex items-center gap-2.5 select-none">
      <div className="w-9 h-9 rounded-lg bg-gradient-to-br from-emerald-500 to-teal-600 flex items-center justify-center shadow-sm">
        <svg viewBox="0 0 24 24" className="w-5 h-5 text-white" fill="none" stroke="currentColor" strokeWidth="2.2">
          <path d="M4 17l5-5 4 4 7-8" strokeLinecap="round" strokeLinejoin="round" />
          <path d="M16 8h4v4" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </div>
      {!compact && (
        <div className="leading-tight">
          <span className={`font-bold text-lg tracking-tight ${lightText ? "text-white" : "text-slate-900 dark:text-white"}`}>
            FinTrack<span className="text-emerald-400">K</span>
          </span>
          <p className={`text-[10px] uppercase tracking-widest ${lightText ? "text-slate-400" : "text-slate-500"}`}>
            Finance Intelligence
          </p>
        </div>
      )}
    </div>
  );
}
