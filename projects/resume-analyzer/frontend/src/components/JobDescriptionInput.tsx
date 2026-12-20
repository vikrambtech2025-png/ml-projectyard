import { useState } from 'react'
import toast from 'react-hot-toast'
import { Clipboard, FileUp } from 'lucide-react'
import { cn } from '../lib/utils'

interface JobDescriptionInputProps {
  value: string
  onChange: (value: string) => void
  disabled?: boolean
}

export function JobDescriptionInput({
  value,
  onChange,
  disabled = false,
}: JobDescriptionInputProps) {
  const [mode, setMode] = useState<'paste' | 'upload'>('paste')
  const charCount = value.length
  const maxChars = 50000

  const handleFileUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (!file) return

    const reader = new FileReader()
    reader.onload = (event) => {
      const text = event.target?.result as string
      onChange(text.slice(0, maxChars))
    }
    reader.onerror = () => {
      toast.error('Failed to read file. Please try again.')
    }
    reader.readAsText(file)
    e.target.value = ''
  }

  const handlePaste = async () => {
    try {
      const text = await navigator.clipboard.readText()
      onChange((value + text).slice(0, maxChars))
    } catch {
      toast.error('Clipboard access denied. Please paste manually.')
    }
  }

  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between">
        <label className="text-sm font-medium text-slate-700">Job Description</label>
        <div className="flex gap-1">
          <button
            type="button"
            onClick={() => setMode('paste')}
            disabled={disabled}
            className={cn(
              'rounded-md px-2 py-1 text-xs font-medium transition-colors',
              mode === 'paste'
                ? 'bg-blue-100 text-blue-700'
                : 'text-slate-500 hover:bg-slate-100',
            )}
          >
            <Clipboard className="inline h-3 w-3 mr-1" />
            Paste
          </button>
          <button
            type="button"
            onClick={() => setMode('upload')}
            disabled={disabled}
            className={cn(
              'rounded-md px-2 py-1 text-xs font-medium transition-colors',
              mode === 'upload'
                ? 'bg-blue-100 text-blue-700'
                : 'text-slate-500 hover:bg-slate-100',
            )}
          >
            <FileUp className="inline h-3 w-3 mr-1" />
            Upload
          </button>
        </div>
      </div>

      {mode === 'paste' ? (
        <div className="relative">
          <textarea
            value={value}
            onChange={(e) => onChange(e.target.value.slice(0, maxChars))}
            placeholder="Paste the job description here..."
            disabled={disabled}
            rows={10}
            className={cn(
              'w-full resize-none rounded-xl border border-slate-200 bg-white px-4 py-3 text-sm',
              'placeholder:text-slate-400 focus:border-blue-300 focus:outline-none focus:ring-2 focus:ring-blue-100',
              'disabled:cursor-not-allowed disabled:opacity-50',
            )}
          />
          <div className="absolute bottom-2 right-3 text-xs text-slate-400">
            {charCount.toLocaleString()} / {maxChars.toLocaleString()}
          </div>
        </div>
      ) : (
        <div className="rounded-xl border border-dashed border-slate-300 bg-white p-6 text-center">
          <FileUp className="mx-auto h-8 w-8 text-slate-400" />
          <p className="mt-2 text-sm text-slate-600">Upload a .txt file with the job description</p>
          <input
            type="file"
            accept=".txt,.text"
            onChange={handleFileUpload}
            disabled={disabled}
            className="mt-3 text-sm text-slate-500 file:mr-3 file:rounded-lg file:border-0 file:bg-blue-50 file:px-3 file:py-1.5 file:text-sm file:font-medium file:text-blue-700 hover:file:bg-blue-100"
          />
        </div>
      )}

      {value.length === 0 && mode === 'paste' && (
        <button
          type="button"
          onClick={handlePaste}
          className="text-xs text-blue-600 hover:text-blue-700"
        >
          <Clipboard className="inline h-3 w-3 mr-1" />
          Paste from clipboard
        </button>
      )}
    </div>
  )
}
