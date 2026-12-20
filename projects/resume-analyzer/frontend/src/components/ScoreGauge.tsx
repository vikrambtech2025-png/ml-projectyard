import { useEffect, useState } from 'react'
import { cn, getScoreColor, getScoreLabel } from '../lib/utils'

interface ScoreGaugeProps {
  score: number
  label?: string
  size?: 'sm' | 'md' | 'lg'
  className?: string
}

export function ScoreGauge({
  score,
  label,
  size = 'lg',
  className,
}: ScoreGaugeProps) {
  const [animatedScore, setAnimatedScore] = useState(0)

  useEffect(() => {
    const timeout = setTimeout(() => setAnimatedScore(score), 100)
    return () => clearTimeout(timeout)
  }, [score])

  const radius = size === 'lg' ? 80 : size === 'md' ? 60 : 40
  const strokeWidth = size === 'lg' ? 12 : size === 'md' ? 10 : 6
  const viewBox = `0 0 ${radius * 2 + 40} ${radius + 40}`
  const centerX = radius + 20
  const centerY = radius + 20
  const arcLength = Math.PI * radius
  const offset = arcLength - (animatedScore / 100) * arcLength

  const color =
    animatedScore >= 70
      ? '#22c55e'
      : animatedScore >= 40
        ? '#eab308'
        : '#ef4444'

  const textSize = size === 'lg' ? 'text-4xl' : size === 'md' ? 'text-2xl' : 'text-lg'
  const subtextSize = size === 'lg' ? 'text-sm' : 'text-xs'

  return (
    <div className={cn('flex flex-col items-center', className)}>
      <svg
        viewBox={viewBox}
        className="w-full max-w-[200px]"
        role="img"
        aria-label={`Score: ${score} out of 100 — ${getScoreLabel(score)}`}
      >
        <title>{`Resume match score: ${score} out of 100`}</title>
        {/* Background arc */}
        <path
          d={`M ${centerX - radius} ${centerY} A ${radius} ${radius} 0 0 1 ${centerX + radius} ${centerY}`}
          fill="none"
          stroke="#e2e8f0"
          strokeWidth={strokeWidth}
          strokeLinecap="round"
        />
        {/* Animated score arc */}
        <path
          d={`M ${centerX - radius} ${centerY} A ${radius} ${radius} 0 0 1 ${centerX + radius} ${centerY}`}
          fill="none"
          stroke={color}
          strokeWidth={strokeWidth}
          strokeLinecap="round"
          strokeDasharray={arcLength}
          strokeDashoffset={offset}
          style={{ transition: 'stroke-dashoffset 1.2s cubic-bezier(0.4, 0, 0.2, 1)' }}
        />
        {/* Score text */}
        <text
          x={centerX}
          y={centerY - 8}
          textAnchor="middle"
          className={cn(textSize, 'font-bold')}
          fill="currentColor"
        >
          {animatedScore}
        </text>
        <text
          x={centerX}
          y={centerY + 14}
          textAnchor="middle"
          className={subtextSize}
          fill="#94a3b8"
        >
          / 100
        </text>
      </svg>
      {(label || size !== 'sm') && (
        <p className={cn('mt-2 font-medium', getScoreColor(score))}>
          {label || getScoreLabel(score)}
        </p>
      )}
    </div>
  )
}

interface MiniScoreProps {
  label: string
  score: number
  className?: string
}

export function MiniScore({ label, score, className }: MiniScoreProps) {
  return (
    <div className={cn('flex items-center gap-3', className)}>
      <div className="flex-1">
        <div className="flex items-center justify-between mb-1">
          <span className="text-xs font-medium text-slate-600">{label}</span>
          <span className={cn('text-xs font-bold', getScoreColor(score))}>{score}</span>
        </div>
        <div className="h-2 rounded-full bg-slate-100 overflow-hidden">
          <div
            className={cn(
              'h-full rounded-full transition-all duration-700',
              score >= 70 ? 'bg-emerald-500' : score >= 40 ? 'bg-amber-500' : 'bg-red-500',
            )}
            style={{ width: `${score}%` }}
          />
        </div>
      </div>
    </div>
  )
}
