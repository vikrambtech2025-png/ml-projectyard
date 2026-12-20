import { useState } from 'react'
import { ChevronDown, ChevronUp, Check, X, AlertTriangle } from 'lucide-react'
import { cn } from '../lib/utils'
import type { KeywordResult } from '../api/client'

interface KeywordPanelProps {
  matched: KeywordResult[]
  missing: KeywordResult[]
  weak: KeywordResult[]
}

const SECTION_COLORS = {
  emerald: 'bg-emerald-50 text-emerald-700 ring-emerald-200',
  amber: 'bg-amber-50 text-amber-700 ring-amber-200',
  red: 'bg-red-50 text-red-700 ring-red-200',
} as const

export function KeywordPanel({ matched, missing, weak }: KeywordPanelProps) {
  const [showMatched, setShowMatched] = useState(true)
  const [showMissing, setShowMissing] = useState(true)
  const [showWeak, setShowWeak] = useState(true)

  const total = matched.length + missing.length + weak.length

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-5">
      <h3 className="mb-4 text-sm font-semibold text-slate-800">
        Keyword Analysis
        <span className="ml-2 text-xs font-normal text-slate-500">
          ({total} keywords found)
        </span>
      </h3>

      {/* Matched Keywords */}
      <KeywordSection
        title="Matched"
        count={matched.length}
        icon={<Check className="h-3.5 w-3.5" />}
        color="emerald"
        isOpen={showMatched}
        onToggle={() => setShowMatched(!showMatched)}
      >
        <div className="flex flex-wrap gap-1.5">
          {matched.map((kw) => (
            <span
              key={kw.keyword}
              className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2.5 py-1 text-xs font-medium text-emerald-700 ring-1 ring-emerald-200"
            >
              {kw.keyword}
              {kw.score < 1 && (
                <span className="text-emerald-500">{Math.round(kw.score * 100)}%</span>
              )}
            </span>
          ))}
        </div>
      </KeywordSection>

      {/* Weak Keywords */}
      {weak.length > 0 && (
        <KeywordSection
          title="Weak Matches"
          count={weak.length}
          icon={<AlertTriangle className="h-3.5 w-3.5" />}
          color="amber"
          isOpen={showWeak}
          onToggle={() => setShowWeak(!showWeak)}
        >
          <div className="flex flex-wrap gap-1.5">
            {weak.map((kw) => (
              <span
                key={kw.keyword}
                className="inline-flex items-center gap-1 rounded-full bg-amber-50 px-2.5 py-1 text-xs font-medium text-amber-700 ring-1 ring-amber-200"
              >
                {kw.keyword}
                <span className="text-amber-500">{Math.round(kw.score * 100)}%</span>
              </span>
            ))}
          </div>
        </KeywordSection>
      )}

      {/* Missing Keywords */}
      <KeywordSection
        title="Missing"
        count={missing.length}
        icon={<X className="h-3.5 w-3.5" />}
        color="red"
        isOpen={showMissing}
        onToggle={() => setShowMissing(!showMissing)}
      >
        <div className="flex flex-wrap gap-1.5">
          {missing.map((kw) => (
            <span
              key={kw.keyword}
              className="inline-flex items-center rounded-full bg-red-50 px-2.5 py-1 text-xs font-medium text-red-700 ring-1 ring-red-200"
            >
              {kw.keyword}
            </span>
          ))}
        </div>
      </KeywordSection>
    </div>
  )
}

function KeywordSection({
  title,
  count,
  icon,
  color,
  isOpen,
  onToggle,
  children,
}: {
  title: string
  count: number
  icon: React.ReactNode
  color: 'emerald' | 'amber' | 'red'
  isOpen: boolean
  onToggle: () => void
  children: React.ReactNode
}) {
  return (
    <div className="mb-3 last:mb-0">
      <button
        onClick={onToggle}
        aria-expanded={isOpen}
        aria-controls={`keyword-section-${title.toLowerCase().replace(/\s+/g, '-')}`}
        className="flex w-full items-center justify-between rounded-lg px-3 py-2 text-left hover:bg-slate-50"
      >
        <div className="flex items-center gap-2">
          {icon}
          <span className="text-xs font-medium text-slate-700">{title}</span>
          <span
            className={cn(
              'inline-flex items-center rounded-full px-1.5 py-0.5 text-[10px] font-bold ring-1',
              SECTION_COLORS[color],
            )}
          >
            {count}
          </span>
        </div>
        {isOpen ? (
          <ChevronUp className="h-3.5 w-3.5 text-slate-400" />
        ) : (
          <ChevronDown className="h-3.5 w-3.5 text-slate-400" />
        )}
      </button>
      {isOpen && count > 0 && (
        <div id={`keyword-section-${title.toLowerCase().replace(/\s+/g, '-')}`} className="px-3 py-2">
          {children}
        </div>
      )}
    </div>
  )
}
