-- Notes taken from the submitter's own PDF (PDF upload, docs/PDF_UPLOADS.md). Optional, up to
-- 3,000 characters, reviewed by the submitter before the idea is submitted. Mirrors backend/app/db.py.
alter table ideas add column if not exists pdf_notes text;
