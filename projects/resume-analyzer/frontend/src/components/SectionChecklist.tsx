import { Check, X } from 'lucide-react'
import { cn } from '../lib/utils'
import type { SectionStatus } from '../api/client'

interface SectionChecklistProps {
  sections: SectionStatus[]
}

const SECTION_LABELS: Record<string, string> = {
  experience: 'Work Experience',
  education: 'Education',
  skills: 'Skills',
  summary: 'Professional Summary',
  certifications: 'Certifications',
  projects: 'Projects',
}

export function SectionChecklist({ sections }: SectionChecklistProps) {
  const expected = sections.filter((s) =>
    ['experience', 'education', 'skills', 'summary'].includes(s.name),
  )
  const bonus = sections.filter(
    (s) => !['experience', 'education', 'skills', 'summary'].includes(s.name) && s.found,
  )

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-5">
      <h3 className="mb-3 text-sm font-semibold text-slate-800">Resume Sections</h3>
      <ul className="space-y-2 list-none p-0 m-0">
        {expected.map((section) => (
          <li key={section.name} className="flex items-center gap-2">
            {section.found ? (
              <div className="flex h-5 w-5 items-center justify-center rounded-full bg-emerald-100">
                <Check className="h-3 w-3 text-emerald-600" />
              </div>
            ) : (
              <div className="flex h-5 w-5 items-center justify-center rounded-full bg-red-100">
                <X className="h-3 w-3 text-red-600" />
              </div>
            )}
            <span
              className={cn(
                'text-sm',
                section.found ? 'text-slate-700' : 'text-red-600 font-medium',
              )}
            >
              {SECTION_LABELS[section.name] || section.name}
            </span>
            {!section.found && (
              <span className="text-[10px] font-medium text-red-500">Missing</span>
            )}
          </li>
        ))}
        {bonus.map((section) => (
          <li key={section.name} className="flex items-center gap-2">
            <div className="flex h-5 w-5 items-center justify-center rounded-full bg-blue-100">
              <Check className="h-3 w-3 text-blue-600" />
            </div>
            <span className="text-sm text-slate-500">
              {SECTION_LABELS[section.name] || section.name}
            </span>
            <span className="text-[10px] font-medium text-blue-500">Bonus</span>
          </li>
        ))}
      </ul>
    </div>
  )
}
