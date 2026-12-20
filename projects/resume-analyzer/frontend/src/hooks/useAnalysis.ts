import { useMutation } from '@tanstack/react-query'
import toast from 'react-hot-toast'
import { uploadAndAnalyze, type AnalysisResponse } from '../api/client'

export function useAnalysis() {
  return useMutation({
    mutationFn: ({ file, jobDescription }: { file: File; jobDescription: string }) =>
      uploadAndAnalyze(file, jobDescription),

    onMutate: () => {
      toast.loading('Analyzing resume...', { id: 'analysis' })
    },

    onSuccess: (data: AnalysisResponse) => {
      toast.success(`Score: ${data.overall_score}/100`, { id: 'analysis' })
    },

    onError: (error: Error) => {
      toast.error(error.message || 'Analysis failed', { id: 'analysis' })
    },
  })
}
