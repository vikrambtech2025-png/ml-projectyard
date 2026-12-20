import { useCallback } from 'react'
import { useDropzone } from 'react-dropzone'
import toast from 'react-hot-toast'
import { Upload, FileText, X } from 'lucide-react'
import { cn } from '../lib/utils'

interface FileUploadZoneProps {
  onFileSelect: (file: File) => void
  selectedFile: File | null
  onClearFile: () => void
  disabled?: boolean
}

export function FileUploadZone({
  onFileSelect,
  selectedFile,
  onClearFile,
  disabled = false,
}: FileUploadZoneProps) {
  const onDrop = useCallback(
    (acceptedFiles: File[]) => {
      if (acceptedFiles.length > 0) {
        onFileSelect(acceptedFiles[0])
      }
    },
    [onFileSelect],
  )

  const onDropRejected = useCallback((fileRejections: Array<{ file: File; errors: readonly { message: string }[] }>) => {
    for (const rejection of fileRejections) {
      for (const error of rejection.errors) {
        if (error.message.includes('too large')) {
          toast.error('File is too large. Maximum size is 10MB.')
        } else if (error.message.includes('File type')) {
          toast.error('Unsupported file type. Please use PDF or DOCX.')
        } else {
          toast.error(error.message)
        }
      }
    }
  }, [])

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    onDrop,
    onDropRejected,
    accept: {
      'application/pdf': ['.pdf'],
      'application/vnd.openxmlformats-officedocument.wordprocessingml.document': ['.docx'],
    },
    maxFiles: 1,
    maxSize: 10 * 1024 * 1024,
    disabled,
  })

  const formatSize = (bytes: number) => {
    if (bytes < 1024) return `${bytes} B`
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
  }

  if (selectedFile) {
    return (
      <div className="rounded-xl border-2 border-emerald-200 bg-emerald-50 p-6">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="rounded-lg bg-emerald-100 p-2">
              <FileText className="h-6 w-6 text-emerald-600" />
            </div>
            <div>
              <p className="text-sm font-medium text-emerald-900">{selectedFile.name}</p>
              <p className="text-xs text-emerald-600">{formatSize(selectedFile.size)}</p>
            </div>
          </div>
          {!disabled && (
            <button
              onClick={(e) => {
                e.stopPropagation()
                onClearFile()
              }}
              aria-label="Remove file"
              className="rounded-lg p-1 text-emerald-600 hover:bg-emerald-100"
            >
              <X className="h-5 w-5" />
            </button>
          )}
        </div>
      </div>
    )
  }

  return (
    <div
      {...getRootProps()}
      className={cn(
        'cursor-pointer rounded-xl border-2 border-dashed p-8 text-center transition-all',
        isDragActive
          ? 'border-blue-400 bg-blue-50'
          : 'border-slate-300 bg-white hover:border-blue-300 hover:bg-slate-50',
        disabled && 'pointer-events-none opacity-50',
      )}
    >
      <input {...getInputProps()} />
      <div className="flex flex-col items-center gap-3">
        <div
          className={cn(
            'rounded-full p-3',
            isDragActive ? 'bg-blue-100' : 'bg-slate-100',
          )}
        >
          <Upload
            className={cn(
              'h-6 w-6',
              isDragActive ? 'text-blue-600' : 'text-slate-500',
            )}
          />
        </div>
        <div>
          <p className="text-sm font-medium text-slate-700">
            {isDragActive ? 'Drop your resume here' : 'Drag & drop your resume'}
          </p>
          <p className="mt-1 text-xs text-slate-500">
            or click to browse &middot; PDF or DOCX &middot; Max 10MB
          </p>
        </div>
      </div>
    </div>
  )
}
