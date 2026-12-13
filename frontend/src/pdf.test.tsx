import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import PdfImport, { checkFile } from './components/PdfImport'
import NewIdea, { validate } from './pages/NewIdea'
import type { PdfUpload, UploadInfo } from './lib/types'

const info: UploadInfo = {
  max_bytes: 10 * 1024 * 1024, max_pages: 30, ocr_available: true, ocr_languages: ['English'], vision_available: true, max_vision_images: 6,
  providers: [{ provider: 'gemini', label: 'Language model (Gemini)', receives: 'text and images', policy: 'Free tier may be used to improve products.', url: 'https://ai.google.dev/gemini-api/terms' }],
  consent_version: '2026-12-12', retention: 'Your PDF is never saved.',
}
const upload: PdfUpload = {
  ticket: 't'.repeat(32), ticket_expires_minutes: 30, filename: 'idea.pdf', page_count: 2, seconds: 1, ocr_available: true,
  pages: [{ page: 1, kind: 'mixed', text: 'Lecture to Flashcards', notes: [] }, { page: 2, kind: 'text', text: 'More', notes: [] }],
  visuals: [
    { id: 'p1-v1', page: 1, kind: 'image', area_pct: 1, status: 'decorative_skipped', reason: 'the same picture appears on 3 pages (a logo or header)', ocr_text: '', ocr_words: 0, ai_candidate: false, preview: 'data:image/jpeg;base64,AA==' },
    { id: 'p2-v1', page: 2, kind: 'drawing', area_pct: 20, status: 'needs_ai', reason: 'a chart', ocr_text: '', ocr_words: 0, ai_candidate: true, preview: 'data:image/jpeg;base64,AA==' },
  ],
  draft: {
    method: 'local', omitted: ['1,200 characters from page 2 are not in the form'], flags: [],
    fields: { title: { value: 'Lecture to Flashcards', pages: [1], flags: [] }, description: { value: 'An app that turns lectures into flashcards.', pages: [1], flags: [] }, pdf_notes: { value: '[p. 2] More', pages: [2], flags: [] } },
  },
  limitations: ['OCR reads English only.'],
}

const uploadPdf = vi.fn()
const draftPdf = vi.fn()
vi.mock('./lib/api', async (orig) => {
  const real = await orig<typeof import('./lib/api')>()
  return { ...real, api: { ...real.api, uploadInfo: () => Promise.resolve(info), uploadPdf: (...a: unknown[]) => uploadPdf(...a), draftPdf: (...a: unknown[]) => draftPdf(...a), health: () => Promise.reject(new Error('offline')) } }
})

const pdf = (size = 1000, name = 'idea.pdf', type = 'application/pdf') => new File([new Uint8Array(size)], name, { type })

beforeEach(() => {
  uploadPdf.mockReset().mockResolvedValue(upload)
  draftPdf.mockReset()
  localStorage.clear()
})

describe('PDF upload', () => {
  it('accepts only PDFs within the size limit, before anything is sent', () => {
    expect(checkFile(pdf())).toBeNull()
    expect(checkFile(pdf(10, 'photo.png', 'image/png'))).toMatch(/Only PDF/)
    expect(checkFile(pdf(10, 'idea.docx', 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'))).toMatch(/Only PDF/)
    expect(checkFile(pdf(10, 'notes.txt', 'text/plain'))).toMatch(/Only PDF/)
    expect(checkFile(pdf(10, 'fake.pdf', 'image/png'))).toMatch(/Only PDF/)
    expect(checkFile(pdf(11 * 1024 * 1024))).toMatch(/larger than 10 MB/)
    expect(checkFile(pdf(0))).toMatch(/empty/)
  })

  it('fills empty fields, keeps your own text, and lists every visual with its status', async () => {
    const apply = vi.fn()
    render(<PdfImport current={{ title: 'My own title', description: '' }} onApply={apply} />)
    fireEvent.change(screen.getByLabelText('Choose a PDF'), { target: { files: [pdf()] } })
    await waitFor(() => expect(apply).toHaveBeenCalled())
    expect(apply.mock.calls[0][0]).toEqual({ description: 'An app that turns lectures into flashcards.', pdf_notes: '[p. 2] More' })
    expect(screen.getByRole('button', { name: 'Replace your text with this' })).toBeInTheDocument()
    expect(screen.getByText(/Skipped as decorative/)).toBeInTheDocument()
    expect(screen.getByText(/Not interpreted yet/)).toBeInTheDocument()
    expect(screen.getByRole('note', { name: 'Extraction limitations' })).toHaveTextContent(/not in the form/)
    expect(screen.getAllByText(/p\. 1/).length).toBeGreaterThan(0)
  })

  it('sends nothing to an AI model until the person agrees', async () => {
    render(<PdfImport current={{}} onApply={() => {}} />)
    fireEvent.change(screen.getByLabelText('Choose a PDF'), { target: { files: [pdf()] } })
    const button = await screen.findByRole('button', { name: /Draft with AI/ })
    expect(button).toBeDisabled()
    expect(screen.getByText(/Free tier may be used/)).toBeInTheDocument()
    expect(screen.getByRole('checkbox', { name: /Send to the AI model/, checked: true })).toBeInTheDocument()  // the chart, by default
    fireEvent.click(button)
    expect(draftPdf).not.toHaveBeenCalled()
    draftPdf.mockResolvedValue({ draft: { ...upload.draft, method: 'ai', provider: 'gemini' }, visuals: [], limitations: [] })
    fireEvent.click(screen.getByRole('checkbox', { name: /I agree/ }))
    fireEvent.click(button)
    await waitFor(() => expect(draftPdf).toHaveBeenCalledTimes(1))
    const body = draftPdf.mock.calls[0][0]
    expect(body.consent).toBe(true)
    expect(body.include_visuals).toEqual(['p2-v1'])
  })

  it('shows the server message when a PDF is refused', async () => {
    const { ApiError } = await import('./lib/api')
    uploadPdf.mockRejectedValue(new ApiError(422, 'This PDF is password-protected. Remove the password and upload it again.'))
    render(<PdfImport current={{}} onApply={() => {}} />)
    fireEvent.change(screen.getByLabelText('Choose a PDF'), { target: { files: [pdf()] } })
    expect(await screen.findByRole('alert')).toHaveTextContent(/password-protected/)
  })

  it('has a 3,000-character notes field on the idea form', () => {
    render(<MemoryRouter><NewIdea /></MemoryRouter>)
    expect(screen.getByLabelText(/Notes from your PDF/)).toHaveAttribute('maxLength', '3000')
    const base = { title: 'A title', description: 'x'.repeat(30), problem: '', audience: '', solution: '', category: 'software' as const, tech_preferences: '' }
    expect(validate({ ...base, pdf_notes: 'n'.repeat(3001) })).toHaveProperty('pdf_notes')
    expect(validate({ ...base, pdf_notes: 'n'.repeat(3000) })).toEqual({})
  })
})

describe('choosing pictures for the AI model', () => {
  const many = {
    ...upload,
    visuals: Array.from({ length: 8 }, (_, i) => ({
      id: `p${i + 1}-v1`, page: i + 1, kind: 'image' as const, area_pct: 10 + i, status: (i < 2 ? 'needs_ai' : 'decorative_skipped') as 'needs_ai',
      reason: 'r', ocr_text: '', ocr_words: 0, ai_candidate: i < 2, preview: 'data:image/jpeg;base64,AA==',
    })),
  }

  it('selects the best six, clears, and goes back to the suggested ones', async () => {
    uploadPdf.mockResolvedValue(many)
    render(<PdfImport current={{}} onApply={() => {}} />)
    fireEvent.change(screen.getByLabelText('Choose a PDF'), { target: { files: [pdf()] } })
    expect(await screen.findByText('2 of 6 selected')).toBeInTheDocument()
    expect(screen.getByText(/at most 6 can be sent/)).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Select the best 6' }))
    expect(screen.getByText('6 of 6 selected')).toBeInTheDocument()
    const boxes = screen.getAllByRole('checkbox', { name: /Send to the AI model/ })
    // the two likely charts first, then the largest of the rest (pages 8, 7, 6, 5)
    const checked = boxes.map((b, i) => ((b as HTMLInputElement).checked ? i + 1 : 0)).filter(Boolean)
    expect(checked).toEqual([1, 2, 5, 6, 7, 8])
    fireEvent.click(screen.getByRole('button', { name: 'Clear' }))
    expect(screen.getByText('0 of 6 selected')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Only the suggested ones' }))
    expect(screen.getByText('2 of 6 selected')).toBeInTheDocument()
  })

  it('says "Select all" when every picture fits', async () => {
    render(<PdfImport current={{}} onApply={() => {}} />)
    fireEvent.change(screen.getByLabelText('Choose a PDF'), { target: { files: [pdf()] } })
    fireEvent.click(await screen.findByRole('button', { name: 'Select all (2)' }))
    expect(screen.getByText('2 of 6 selected')).toBeInTheDocument()
  })
})

describe('title candidates', () => {
  it('lets the person pick another title the PDF suggests', async () => {
    const withAlts = { ...upload, draft: { ...upload.draft, fields: { ...upload.draft.fields,
      title: { value: 'GCACE — Grounded, Calibrated Control', pages: [1], flags: [], alternatives: ['Scoring with a Shifting Scale'] } } } }
    uploadPdf.mockResolvedValue(withAlts)
    const onApply = vi.fn()
    render(<PdfImport current={{}} onApply={onApply} />)
    fireEvent.change(screen.getByLabelText('Choose a PDF'), { target: { files: [pdf()] } })
    fireEvent.click(await screen.findByRole('button', { name: 'Scoring with a Shifting Scale' }))
    expect(onApply).toHaveBeenLastCalledWith({ title: 'Scoring with a Shifting Scale' })
    expect(screen.getByRole('button', { name: 'GCACE — Grounded, Calibrated Control' })).toBeInTheDocument()
  })
})
