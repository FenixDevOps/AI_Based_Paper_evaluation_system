import { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import {
  CheckCircle2,
  FileImage,
  FileText,
  Info,
  Trash2,
} from 'lucide-react';
import { useApp } from '../../context/AppContext';
import { formatDate, formatFileSize } from '../../utils/formatters';
import {
  FileUpload,
  PageTitle,
  PrimaryButton,
  SecondaryButton,
} from '../../components/common';

const ALLOWED_TYPES = ['application/pdf', 'image/jpeg', 'image/jpg', 'image/png'];
const ALLOWED_EXTS = ['.pdf', '.jpg', '.jpeg', '.png'];
const MAX_SIZE_BYTES = 15 * 1024 * 1024;

export function UploadAnswerSheetPage() {
  const { user, examinations, submissions, examTotalsMap, submitAnswerSheet } = useApp();
  const [searchParams] = useSearchParams();

  const openExams = examinations.filter((e) => e.status === 'active');
  const submittedExamIds = new Set(
    submissions
      .filter((s) => String(s.studentId) === String(user?.id))
      .map((s) => String(s.examId))
  );
  const [selectedExamId, setSelectedExamId] = useState(
    searchParams.get('exam') || openExams[0]?.id || ''
  );
  const [file, setFile] = useState(null);
  const [fileError, setFileError] = useState('');
  const [uploading, setUploading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [confirmation, setConfirmation] = useState(null);

  useEffect(() => {
    const paramExam = searchParams.get('exam');
    if (paramExam) setSelectedExamId(paramExam);
    else if (!selectedExamId && openExams.length > 0) {
      setSelectedExamId(openExams[0].id);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [searchParams, examinations]);

  const selectedExam = examinations.find((e) => String(e.id) === String(selectedExamId));
  const alreadySubmitted = selectedExam ? submittedExamIds.has(String(selectedExam.id)) : false;

  const handleFileSelect = (chosen) => {
    setFileError('');
    setConfirmation(null);
    const ext = `.${chosen.name.split('.').pop()?.toLowerCase()}`;
    if (!ALLOWED_TYPES.includes(chosen.type) && !ALLOWED_EXTS.includes(ext)) {
      setFileError('Invalid file format. Please upload a PDF, JPG, JPEG, or PNG answer sheet.');
      setFile(null);
      return;
    }
    if (chosen.size === 0) {
      setFileError('Selected file appears empty (0 bytes).');
      setFile(null);
      return;
    }
    if (chosen.size > MAX_SIZE_BYTES) {
      setFileError(`File exceeds 15 MB limit (${formatFileSize(chosen.size)}).`);
      setFile(null);
      return;
    }
    setFile(chosen);
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!selectedExam) {
      setFileError('Please select an examination.');
      return;
    }
    if (!file) {
      setFileError('Please select an answer sheet file before submitting.');
      return;
    }

    setUploading(true);
    setProgress(5);
    const result = await submitAnswerSheet({
      examId: selectedExam.id,
      file,
      onProgress: (pct) => setProgress(pct),
    });
    setUploading(false);
    if (!result?.ok) {
      setFileError(result?.error || 'Upload failed.');
      return;
    }
    setProgress(100);
    setConfirmation(result.submission);
    setFile(null);
  };

  if (confirmation) {
    return (
      <div className="max-w-2xl mx-auto">
        <div className="surface-card p-8 text-center">
          <div className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-full bg-green-50 text-status-success">
            <CheckCircle2 className="h-6 w-6" />
          </div>
          <h1 className="text-xl font-semibold text-navy-900">Answer Sheet Submitted</h1>
          <p className="mt-2 text-sm text-ink-muted">
            Your file <span className="font-medium text-navy-900">{confirmation.fileName}</span> has been securely uploaded for{' '}
            <span className="font-medium text-navy-900">{confirmation.examTitle}</span>.
          </p>
          <div className="mt-5 rounded-md border border-slate-200 bg-slate-50 px-4 py-3 text-left text-xs space-y-1.5">
            <p><span className="text-ink-muted">Submission ID:</span> <span className="font-mono font-medium text-navy-900">{confirmation.id}</span></p>
            <p><span className="text-ink-muted">Date:</span> <span className="font-medium text-navy-900">{formatDate(confirmation.submittedAt)}</span></p>
            <p><span className="text-ink-muted">OCR Status:</span> <span className="font-medium text-navy-900">{confirmation.ocrStatus || 'Uploaded'}</span></p>
            <p><span className="text-ink-muted">Evaluation Status:</span> <span className="font-medium text-status-warning">{confirmation.evaluationStatus || 'Awaiting teacher review'}</span></p>
          </div>
          <p className="mt-4 text-xs text-ink-muted">
            Your instructor will run OCR extraction, AI evaluation, and approve final marks before results are published.
          </p>
          <div className="mt-6 flex flex-wrap items-center justify-center gap-3">
            <SecondaryButton onClick={() => setConfirmation(null)}>
              Back to Upload
            </SecondaryButton>
            <Link to="/student/dashboard">
              <PrimaryButton>Return to Dashboard</PrimaryButton>
            </Link>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="max-w-3xl">
      <PageTitle
        title="Upload Answer Sheet"
        subtitle="Select your examination and upload a clear scan or PDF of your answer sheet."
      />

      <div className="mb-5 flex items-start gap-2.5 rounded-md border border-blue-200 bg-brand-50 px-4 py-3 text-xs text-brand-800">
        <Info className="mt-0.5 h-4 w-4 shrink-0 text-brand-600" />
        <p className="leading-relaxed">
          <strong>Secure Cloud Upload:</strong> Accepted PDF, JPG, JPEG, and PNG files (up to 15 MB) are stored privately in Supabase Storage. Only one submission is allowed per open examination.
        </p>
      </div>

      <form onSubmit={handleSubmit} className="surface-card p-6 space-y-6">
        <div>
          <label htmlFor="upload-exam" className="form-label">
            1. Select Open Examination *
          </label>
          <select
            id="upload-exam"
            value={selectedExamId}
            onChange={(e) => {
              setSelectedExamId(e.target.value);
              setFileError('');
            }}
            disabled={uploading || openExams.length === 0}
            className="form-input"
          >
            {openExams.length === 0 ? (
              <option value="">No active examinations available</option>
            ) : (
              openExams.map((exam) => (
                <option key={exam.id} value={exam.id}>
                  {exam.code} — {exam.title}
                  {submittedExamIds.has(String(exam.id)) ? ' (Already submitted)' : ''}
                </option>
              ))
            )}
          </select>
          {selectedExam && (
            <p className="mt-2 text-xs text-ink-muted">
              {selectedExam.questions.length} question(s) · {examTotalsMap[selectedExam.id] || 0} marks · Due {formatDate(selectedExam.dueDate)}
            </p>
          )}
          {alreadySubmitted && (
            <p className="mt-2 rounded border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800">
              You have already submitted an answer sheet for this examination. Duplicate submissions are disabled.
            </p>
          )}
        </div>

        <div>
          <p className="form-label">2. Upload File (PDF, JPG, JPEG, or PNG) *</p>
          <FileUpload onFileSelect={handleFileSelect} error={fileError} disabled={uploading} />
        </div>

        {file && (
          <div className="flex items-center justify-between gap-3 rounded-md border border-slate-200 bg-slate-50 px-4 py-3">
            <div className="flex items-center gap-3 min-w-0">
              {file.type === 'application/pdf' ? (
                <FileText className="h-5 w-5 shrink-0 text-status-error" />
              ) : (
                <FileImage className="h-5 w-5 shrink-0 text-brand-600" />
              )}
              <div className="min-w-0">
                <p className="truncate text-sm font-medium text-navy-900">{file.name}</p>
                <p className="text-xs text-ink-muted">
                  {formatFileSize(file.size)} · {file.type || 'document'}
                </p>
              </div>
            </div>
            {!uploading && (
              <button
                type="button"
                onClick={() => setFile(null)}
                className="rounded p-1.5 text-slate-400 hover:bg-red-50 hover:text-status-error"
                aria-label="Remove file"
              >
                <Trash2 className="h-4 w-4" />
              </button>
            )}
          </div>
        )}

        {uploading && (
          <div>
            <div className="mb-1.5 flex items-center justify-between text-xs">
              <span className="font-medium text-navy-900">Uploading answer sheet...</span>
              <span className="tabular-nums text-ink-muted">{progress}%</span>
            </div>
            <div className="h-2 w-full overflow-hidden rounded-full bg-slate-200">
              <div
                className="h-full bg-brand-600 transition-all duration-200"
                style={{ width: `${progress}%` }}
              />
            </div>
          </div>
        )}

        <div className="flex items-center justify-end gap-3 border-t border-slate-200 pt-4">
          <Link to="/student/dashboard">
            <SecondaryButton disabled={uploading}>Cancel</SecondaryButton>
          </Link>
          <PrimaryButton type="submit" disabled={uploading || !file || !selectedExam || alreadySubmitted}>
            {uploading ? 'Submitting...' : 'Submit Answer Sheet'}
          </PrimaryButton>
        </div>
      </form>
    </div>
  );
}
