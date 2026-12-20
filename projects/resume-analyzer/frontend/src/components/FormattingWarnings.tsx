import { AlertTriangle, CheckCircle } from 'lucide-react'
import { cn } from '../lib/utils'
import type { FormattingIssue } from '../api/client'

interface FormattingWarningsProps {
  issues: FormattingIssue[]
}

const CATEGORY_LABELS: Record<string, string> = {
  table: 'Table Detected',
  image: 'Image Found',
  font: 'Unusual Font',
  column: 'Multi-Column Layout',
  layout: 'Complex Layout',
  text_box: 'Text Box Found',
  white_text: 'Invisible Text',
  special_char: 'Special Characters',
}

export function FormattingWarnings({ issues }: FormattingWarningsProps) {
  if (issues.length === 0) {
    return (
      <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-5">
        <div className="flex items-center gap-2">
          <div className="flex h-6 w-6 items-center justify-center rounded-full bg-emerald-100">
            <CheckCircle className="h-3.5 w-3.5 text-emerald-600" />
          </div>
          <span className="text-sm font-medium text-emerald-700">
            No formatting issues detected
          </span>
        </div>
        <p className="mt-1 text-xs text-emerald-600 ml-8">
          Your resume appears ATS-friendly
        </p>
      </div>
    )
  }

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-5">
      <h3 className="mb-3 text-sm font-semibold text-slate-800">
        ATS Formatting Warnings
        <span className="ml-2 text-xs font-normal text-slate-500">
          ({issues.length} issue{issues.length !== 1 ? 's' : ''})
        </span>
      </h3>
      <div className="space-y-2">
        {issues.map((issue, i) => (
          <div
            key={i}
            className={cn(
              'flex items-start gap-2 rounded-lg px-3 py-2',
              issue.severity === 'error' ? 'bg-red-50' : 'bg-amber-50',
            )}
          >
            <AlertTriangle
              className={cn(
                'mt-0.5 h-4 w-4 shrink-0',
                issue.severity === 'error' ? 'text-red-500' : 'text-amber-500',
              )}
            />
            <div className="min-w-0 flex-1">
              <p
                className={cn(
                  'text-xs font-medium',
                  issue.severity === 'error' ? 'text-red-700' : 'text-amber-700',
                )}
              >
                {CATEGORY_LABELS[issue.category] || issue.category}
                {issue.page && (
                  <span className="ml-1 font-normal text-slate-500">
                    (Page {issue.page})
                  </span>
                )}
              </p>
              <p
                className={cn(
                  'text-xs',
                  issue.severity === 'error' ? 'text-red-600' : 'text-amber-600',
                )}
              >
                {issue.message}
              </p>
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}
