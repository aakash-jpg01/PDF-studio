# PDF Studio — AI Summarizer, Quiz & PDF Tools

An instant, privacy-first PDF workspace with **no login, no signup, and no database**.  
Your files are deleted immediately after processing.

## Features

- **AI Summarizer**: Short / Medium / Detailed length; Bullet Points / Paragraph / Key Takeaways styles; automatic chunking for large PDFs; auto-OCR for scanned PDFs.
- **Page-wise / Chapter-wise Summary**: Structured section breakdown with page references.
- **Keywords & Headings**: Extracts important terms, definitions, and document outline.
- **Translation**: Translate summaries into English, Hindi, Gujarati, Marathi, Bengali, Tamil, Telugu, Spanish, French, German, Japanese, and Arabic.
- **Chat with PDF**: Ask questions strictly grounded in the PDF with page citation badges.
- **Quiz & Flashcards**: 5/10/15/20 questions, Easy/Medium/Hard, MCQ / True-False / Short Answer / Fill-in-the-Blanks / Mixed, custom page range, optional timer, instant explanations + page numbers, weak topics summary, retry wrong only, 3D flip flashcards, and PDF/DOCX exports (with & without answers).
- **PDF Tools**: Merge, Split (range or ZIP), Compress, Rotate, PDF to Word (`.docx`) / Text (`.txt`), and Scanned PDF OCR.
- **Modern UI**: Glassmorphism blue/purple design with Light & Dark mode toggle, responsive mobile/tablet/desktop layout, progress bars, and keyboard shortcuts.

## Run Locally

```bash
pip install -r requirements.txt
pip install -r requirements-optional.txt   # optional: stronger PyMuPDF compression locally
```

Create a `.env` file with your Gemini API key:

```env
GEMINI_API_KEY=your_gemini_api_key_here
```

Start the server:

```bash
python app.py
```

Open **http://127.0.0.1:5000**.

## Deploy on Vercel

1. Push this repository to GitHub.
2. Go to [vercel.com](https://vercel.com), click **Add New → Project**, and import `PDF-Summarizer`.
3. Under **Environment Variables**, add:
   - **Name**: `GEMINI_API_KEY`
   - **Value**: your Gemini API key
4. Click **Deploy**.

> **Note:** Vercel Serverless Functions enforce a **4.5 MB** max upload payload size, so PDF Studio automatically caps uploads at **4 MB on Vercel** (and **25 MB locally**). `PyMuPDF` is placed in `requirements-optional.txt` to keep the Vercel bundle well under the 250 MB serverless limit; PDF compression uses `pypdf` automatically on Vercel.
