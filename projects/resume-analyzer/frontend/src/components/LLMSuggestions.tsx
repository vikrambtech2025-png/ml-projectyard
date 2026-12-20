import { Sparkles } from 'lucide-react'

interface LLMSuggestionsProps {
  suggestions: string
}

export function LLMSuggestions({ suggestions }: LLMSuggestionsProps) {
  const lines = suggestions
    .split('\n')
    .map((line) => line.trim())
    .filter((line) => line.length > 0)

  return (
    <div className="rounded-xl border border-purple-200 bg-gradient-to-br from-purple-50 to-blue-50 p-5">
      <div className="mb-3 flex items-center gap-2">
        <Sparkles className="h-4 w-4 text-purple-600" />
        <h3 className="text-sm font-semibold text-purple-800">AI-Powered Suggestions</h3>
      </div>
      <ol className="space-y-2 list-none p-0 m-0">
        {lines.map((line, i) => (
          <li key={i} className="flex items-start gap-2">
            <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-purple-100 text-[10px] font-bold text-purple-700">
              {i + 1}
            </span>
            <p className="text-sm leading-relaxed text-slate-700">
              {line.replace(/^\d+[\.\)]\s*/, '').replace(/^[-*]\s*/, '')}
            </p>
          </li>
        ))}
      </ol>
    </div>
  )
}
