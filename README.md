# Personal Knowledge Worker

A fully local, privacy-first RAG (Retrieval-Augmented Generation) application that connects to your Google Drive, vectorizes your personal documents, and provides a conversational Q&A interface — all without sending data to any external AI service.

## How It Works

```
Google Drive "Personal" folder
        │
        ▼
   Fetch & Extract Text (PDFs, Docs, Sheets, Slides, .docx, .txt, .md)
        │
        ▼
   Chunk with LangChain (1000 chars, 200 overlap)
        │
        ▼
   Embed with HuggingFace all-MiniLM-L6-v2 (local)
        │
        ▼
   Store in ChromaDB (local vector database)
        │
        ▼
   Query via Gradio UI → Retrieve top-10 chunks → Generate answer with Ollama llama3.2 (local)
```

## Privacy

Everything runs on your machine:

- **Embeddings**: HuggingFace `all-MiniLM-L6-v2` — computed locally
- **LLM**: Ollama `llama3.2` — runs on `localhost:11434`
- **Vector store**: ChromaDB — persisted to a local directory
- **No data** is sent to OpenAI, Anthropic, or any other cloud AI provider

The only external call is the Google Drive API to fetch your files.

## Architecture

| File | Purpose |
|------|---------|
| `google_auth.py` | OAuth2 authentication for Google Drive (read-only) |
| `ingest.py` | Fetch files from Drive → extract text → chunk → embed → store in ChromaDB |
| `answer.py` | RAG pipeline: retrieve context from ChromaDB, generate answers with Ollama |
| `app.py` | Gradio two-column UI with chat and retrieved context display |

## Tech Stack

- **LangChain** — document processing, text splitting, retrieval chain
- **ChromaDB** — local vector database
- **HuggingFace Embeddings** — `all-MiniLM-L6-v2` (384 dimensions)
- **Ollama** — local LLM inference (`llama3.2`)
- **Gradio** — web UI
- **Google Drive API** — file fetching (OAuth2, read-only scope)
- **PyPDF2 / python-docx** — document text extraction

## Prerequisites

1. **Python 3.11+**
2. **Ollama** installed and running with `llama3.2`:
   ```bash
   brew install ollama
   ollama serve
   ollama pull llama3.2
   ```
3. **Google Cloud project** with Drive API enabled and OAuth 2.0 Desktop credentials downloaded (see [Setup](#google-cloud-setup) below)
4. A folder named **"Personal"** in your Google Drive with documents in it

## Installation

```bash
pip install google-api-python-client google-auth-oauthlib google-auth-httplib2 \
    PyPDF2 python-docx langchain langchain-chroma langchain-huggingface \
    langchain-openai chromadb gradio
```

## Google Cloud Setup

1. Go to [console.cloud.google.com](https://console.cloud.google.com/)
2. Create a new project
3. Enable the **Google Drive API**
4. Go to **Credentials** → **Create Credentials** → **OAuth 2.0 Client ID**
   - Application type: **Desktop app**
   - Download the JSON file
5. Rename it to `google_credentials.json` and place it in `credentials/`
6. Go to **OAuth consent screen** → Add your Google account as a test user

## Usage

### 1. Ingest your documents

```bash
python -m ingest
```

This authenticates with Google (opens browser on first run), fetches all files from your "Personal" folder, and builds the vector store.

### 2. Launch the UI

```bash
python -m app
```

Opens a Gradio chat interface where you can ask questions about your documents. The right panel shows which document chunks were used to generate each answer.

## Supported File Types

| Type | Method |
|------|--------|
| Google Docs | Exported as plain text |
| Google Sheets | Exported as CSV |
| Google Slides | Exported as plain text |
| PDF | Text extraction via PyPDF2 |
| .docx | Text extraction via python-docx |
| .txt / .md | Direct download |

Files with less than 50 characters of extracted text are skipped.

## Screenshot

The Gradio UI provides a two-column layout:
- **Left**: Conversational chat with the knowledge worker
- **Right**: Retrieved document context showing which sources informed each answer
