import io
import os
from pathlib import Path

import PyPDF2
from docx import Document as DocxDocument
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_chroma import Chroma
from langchain_huggingface import HuggingFaceEmbeddings

from exercise.google_auth import authenticate_google

EXERCISE_DIR = Path(__file__).parent
DB_NAME = str(EXERCISE_DIR / "personal_db")
FOLDER_NAME = "Personal"

embeddings = HuggingFaceEmbeddings(model_name="all-MiniLM-L6-v2")

# MIME types we can export from Google native formats
GOOGLE_EXPORT_MAP = {
    "application/vnd.google-apps.document": "text/plain",
    "application/vnd.google-apps.spreadsheet": "text/csv",
    "application/vnd.google-apps.presentation": "text/plain",
}

# MIME types we can download directly and extract text from
DOWNLOADABLE_TYPES = {
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "text/plain",
    "text/markdown",
}


def extract_text_from_file(file_content: bytes, mime_type: str, file_name: str) -> str:
    """Extract text from various file types."""
    try:
        if mime_type in ("text/plain", "text/markdown", "text/csv"):
            return file_content.decode("utf-8", errors="ignore")

        if mime_type == "application/pdf" or file_name.endswith(".pdf"):
            pdf_reader = PyPDF2.PdfReader(io.BytesIO(file_content))
            return "\n".join(page.extract_text() or "" for page in pdf_reader.pages)

        if (
            mime_type
            == "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            or file_name.endswith(".docx")
        ):
            doc = DocxDocument(io.BytesIO(file_content))
            return "\n".join(para.text for para in doc.paragraphs)

        return ""
    except Exception as e:
        print(f"  Warning: Error extracting text from {file_name}: {e}")
        return ""


def find_folder_id(service, folder_name: str) -> str | None:
    """Find a folder by name in Google Drive and return its ID."""
    query = f"name='{folder_name}' and mimeType='application/vnd.google-apps.folder' and trashed=false"
    results = service.files().list(q=query, fields="files(id, name)").execute()
    files = results.get("files", [])
    if not files:
        return None
    return files[0]["id"]


def list_files_in_folder(service, folder_id: str) -> list[dict]:
    """Recursively list all files in a folder (including subfolders)."""
    all_files = []
    query = f"'{folder_id}' in parents and trashed=false"
    page_token = None

    while True:
        results = (
            service.files()
            .list(
                q=query,
                fields="nextPageToken, files(id, name, mimeType, modifiedTime)",
                pageToken=page_token,
            )
            .execute()
        )

        for f in results.get("files", []):
            if f["mimeType"] == "application/vnd.google-apps.folder":
                # Recurse into subfolder
                all_files.extend(list_files_in_folder(service, f["id"]))
            else:
                all_files.append(f)

        page_token = results.get("nextPageToken")
        if not page_token:
            break

    return all_files


def download_file(service, file_info: dict) -> bytes | None:
    """Download or export a file from Google Drive, returning raw bytes."""
    file_id = file_info["id"]
    mime_type = file_info["mimeType"]

    if mime_type in GOOGLE_EXPORT_MAP:
        export_mime = GOOGLE_EXPORT_MAP[mime_type]
        request = service.files().export_media(fileId=file_id, mimeType=export_mime)
    elif mime_type in DOWNLOADABLE_TYPES:
        request = service.files().get_media(fileId=file_id)
    else:
        print(f"  Skipping unsupported type: {file_info['name']} ({mime_type})")
        return None

    buf = io.BytesIO()
    downloader = MediaIoBaseDownload(buf, request)
    done = False
    while not done:
        _, done = downloader.next_chunk()

    return buf.getvalue()


def fetch_drive_files(creds) -> list[Document]:
    """Fetch files from the 'Personal' folder in Google Drive and return LangChain Documents."""
    service = build("drive", "v3", credentials=creds)

    print(f"Looking for '{FOLDER_NAME}' folder in Google Drive...")
    folder_id = find_folder_id(service, FOLDER_NAME)
    if not folder_id:
        print(f"ERROR: Folder '{FOLDER_NAME}' not found in Google Drive.")
        return []

    print(f"Found folder '{FOLDER_NAME}' (id: {folder_id}). Listing files...")
    files = list_files_in_folder(service, folder_id)
    print(f"Found {len(files)} files. Downloading and extracting text...")

    documents = []
    for i, f in enumerate(files, 1):
        mime_type = f["mimeType"]
        name = f["name"]

        # Determine effective MIME for text extraction
        effective_mime = GOOGLE_EXPORT_MAP.get(mime_type, mime_type)

        content_bytes = download_file(service, f)
        if content_bytes is None:
            continue

        text = extract_text_from_file(content_bytes, effective_mime, name)
        if len(text.strip()) < 50:
            print(f"  Skipping {name} (too little text: {len(text.strip())} chars)")
            continue

        doc = Document(
            page_content=text,
            metadata={
                "name": name,
                "mime_type": mime_type,
                "modified": f.get("modifiedTime", ""),
                "file_id": f["id"],
                "source": "Google Drive",
            },
        )
        documents.append(doc)
        print(f"  [{i}/{len(files)}] {name} - {len(text):,} chars")

    print(f"\nSuccessfully processed {len(documents)} documents")
    return documents


def create_chunks(documents: list[Document]) -> list[Document]:
    """Split documents into chunks for embedding."""
    text_splitter = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=200)
    chunks = text_splitter.split_documents(documents)
    print(f"Split {len(documents)} documents into {len(chunks)} chunks")
    return chunks


def create_embeddings(chunks: list[Document]):
    """Create embeddings and store in ChromaDB."""
    # Delete existing collection if present
    if os.path.exists(DB_NAME):
        print("Deleting old vector store...")
        Chroma(persist_directory=DB_NAME, embedding_function=embeddings).delete_collection()

    print("Creating embeddings and storing in ChromaDB...")
    vectorstore = Chroma.from_documents(
        documents=chunks, embedding=embeddings, persist_directory=DB_NAME
    )

    collection = vectorstore._collection
    count = collection.count()
    sample_embedding = collection.get(limit=1, include=["embeddings"])["embeddings"][0]
    dimensions = len(sample_embedding)
    print(f"There are {count:,} vectors with {dimensions:,} dimensions in the vector store")
    return vectorstore


if __name__ == "__main__":
    print("=== Personal Knowledge Worker - Ingestion Pipeline ===\n")

    print("Step 1: Authenticating with Google...")
    creds = authenticate_google()
    if not creds:
        raise SystemExit("Authentication failed. Cannot proceed.")

    print("\nStep 2: Fetching files from Google Drive...")
    documents = fetch_drive_files(creds)
    if not documents:
        raise SystemExit("No documents fetched. Cannot proceed.")

    print(f"\nStep 3: Chunking {len(documents)} documents...")
    chunks = create_chunks(documents)

    print(f"\nStep 4: Creating embeddings for {len(chunks)} chunks...")
    create_embeddings(chunks)

    print("\nIngestion complete!")
