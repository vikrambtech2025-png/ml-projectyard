import { useState } from 'react'
import { Toaster } from 'react-hot-toast'
import { FileSearch, Zap, Clock, BarChart3 } from 'lucide-react'
import { useAnalysis } from './hooks/useAnalysis'
import { FileUploadZone } from './components/FileUploadZone'
import { JobDescriptionInput } from './components/JobDescriptionInput'
import { ScoreGauge, MiniScore } from './components/ScoreGauge'
import { KeywordPanel } from './components/KeywordPanel'
import { SectionChecklist } from './components/SectionChecklist'
import { FormattingWarnings } from './components/FormattingWarnings'
import { LLMSuggestions } from './components/LLMSuggestions'
import { ErrorBoundary } from './components/ErrorBoundary'
import type { AnalysisResponse } from './api/client'

export default function App() {
  const [selectedFile, setSelectedFile] = useState<File | null>(null)
  const [jobDescription, setJobDescription] = useState('')
  const [result, setResult] = useState<AnalysisResponse | null>(null)

  const analysis = useAnalysis()

  const canAnalyze = selectedFile && jobDescription.trim().length >= 10 && !analysis.isPending

  const handleAnalyze = async () => {
    if (!selectedFile || jobDescription.trim().length < 10) return

    setResult(null)
    try {
      const data = await analysis.mutateAsync({
        file: selectedFile,
        jobDescription,
      })
      setResult(data)
    } catch {
      // Error handled by useAnalysis hook
    }
  }

  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-50 via-blue-50/30 to-slate-50">
      <Toaster
        position="top-right"
        toastOptions={{
          duration: 4000,
          style: { fontSize: '14px', borderRadius: '12px' },
        }}
      />

      {/* Header */}
      <header className="border-b border-slate-200 bg-white/80 backdrop-blur-sm sticky top-0 z-50">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-6 py-4">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-blue-600">
              <FileSearch className="h-5 w-5 text-white" />
            </div>
            <div>
              <h1 className="text-lg font-bold text-slate-900">Resume Analyzer</h1>
              <p className="text-xs text-slate-500">ATS-Style Resume Checker</p>
            </div>
          </div>
          <div className="flex items-center gap-2 text-xs text-slate-500">
            <Zap className="h-3.5 w-3.5" />
            <span>v1.0</span>
          </div>
        </div>
      </header>

      {/* Main Content */}
      <main className="mx-auto max-w-6xl px-6 py-8">
        <ErrorBoundary>
          {/* Input Section */}
          <div className="mb-8 grid gap-6 lg:grid-cols-2">
            <div className="space-y-4">
              <h2 className="text-sm font-semibold text-slate-800">1. Upload Resume</h2>
              <FileUploadZone
                onFileSelect={setSelectedFile}
                selectedFile={selectedFile}
                onClearFile={() => {
                  setSelectedFile(null)
                  setResult(null)
                }}
                disabled={analysis.isPending}
              />
            </div>

            <div className="space-y-4">
              <h2 className="text-sm font-semibold text-slate-800">2. Job Description</h2>
              <JobDescriptionInput
                value={jobDescription}
                onChange={setJobDescription}
                disabled={analysis.isPending}
              />
            </div>
          </div>

          {/* Analyze Button */}
          <div className="mb-8 flex justify-center">
            <button
              onClick={handleAnalyze}
              disabled={!canAnalyze}
              className="group relative inline-flex items-center gap-2 rounded-xl bg-blue-600 px-8 py-3 text-sm font-semibold text-white shadow-lg shadow-blue-200 transition-all hover:bg-blue-700 hover:shadow-xl disabled:cursor-not-allowed disabled:opacity-50 disabled:shadow-none"
            >
              {analysis.isPending ? (
                <>
                  <div className="h-4 w-4 animate-spin rounded-full border-2 border-white border-t-transparent" />
                  Analyzing...
                </>
              ) : (
                <>
                  <BarChart3 className="h-4 w-4" />
                  Analyze Resume
                </>
              )}
            </button>
          </div>

          {/* Results Section */}
          {result && (
            <div className="space-y-6 animate-in fade-in slide-in-from-bottom-4 duration-500">
              {/* Score Overview */}
              <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
                <div className="grid items-center gap-6 md:grid-cols-[auto_1fr]">
                  <ScoreGauge score={result.overall_score} />
                  <div className="space-y-4">
                    <div>
                      <h3 className="text-sm font-semibold text-slate-800">Overall Match Score</h3>
                      <p className="text-xs text-slate-500">
                        How well your resume matches this job description
                      </p>
                    </div>
                    <div className="grid gap-4 sm:grid-cols-3">
                      <MiniScore label="Keywords" score={result.keyword_score} />
                      <MiniScore label="Sections" score={result.section_score} />
                      <MiniScore label="ATS Ready" score={result.ats_score} />
                    </div>
                    <div className="flex items-center gap-4 text-xs text-slate-500">
                      <span className="flex items-center gap-1">
                        <Clock className="h-3 w-3" />
                        {result.processing_time_ms.toFixed(0)}ms
                      </span>
                      <span>{result.resume_text_length.toLocaleString()} characters</span>
                      {result.resume_pages && <span>{result.resume_pages} page(s)</span>}
                    </div>
                  </div>
                </div>
              </div>

              {/* Detailed Results */}
              <div className="grid gap-6 lg:grid-cols-2">
                <KeywordPanel
                  matched={result.matched_keywords}
                  missing={result.missing_keywords}
                  weak={result.weak_keywords}
                />
                <div className="space-y-6">
                  <SectionChecklist sections={result.sections} />
                  <FormattingWarnings issues={result.formatting_issues} />
                </div>
              </div>

              {/* LLM Suggestions */}
              {result.llm_suggestions && (
                <LLMSuggestions suggestions={result.llm_suggestions} />
              )}
            </div>
          )}
        </ErrorBoundary>
      </main>

      {/* Footer */}
      <footer className="mt-12 border-t border-slate-200 bg-white/50 py-4">
        <p className="text-center text-xs text-slate-400">
          Resume Analyzer MVP &middot; ATS-style scoring &middot; All processing happens locally
        </p>
      </footer>
    </div>
  )
}
