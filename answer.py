from pathlib import Path

from langchain_openai import ChatOpenAI
from langchain_chroma import Chroma
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_core.messages import SystemMessage, HumanMessage, convert_to_messages
from langchain_core.documents import Document

EXERCISE_DIR = Path(__file__).parent
DB_NAME = str(EXERCISE_DIR / "personal_db")
RETRIEVAL_K = 10

SYSTEM_PROMPT = """
You are a personal knowledge assistant. You have access to the user's personal documents
from their Google Drive. Use the provided context to answer questions about the user,
their work, their files, and anything else contained in their documents.
Be helpful, specific, and reference document names when relevant.
If you don't know the answer or the context doesn't contain relevant information, say so.

Context:
{context}
"""

embeddings = HuggingFaceEmbeddings(model_name="all-MiniLM-L6-v2")
vectorstore = Chroma(persist_directory=DB_NAME, embedding_function=embeddings)
retriever = vectorstore.as_retriever(search_kwargs={"k": RETRIEVAL_K})

llm = ChatOpenAI(
    model_name="llama3.2",
    base_url="http://localhost:11434/v1",
    api_key="ollama",
    temperature=0.7,
)


def fetch_context(question: str) -> list[Document]:
    """Retrieve relevant context documents for a question."""
    return retriever.invoke(question)


def combined_question(question: str, history: list[dict] = []) -> str:
    """Combine conversation history with current question for better retrieval."""
    prior = "\n".join(m["content"] for m in history if m["role"] == "user")
    return prior + "\n" + question


def answer_question(question: str, history: list[dict] = []) -> tuple[str, list[Document]]:
    """
    Answer the given question with RAG.
    Returns (answer_text, retrieved_documents).
    """
    combined = combined_question(question, history)
    docs = fetch_context(combined)
    context = "\n\n".join(doc.page_content for doc in docs)
    system_prompt = SYSTEM_PROMPT.format(context=context)

    messages = [SystemMessage(content=system_prompt)]
    messages.extend(convert_to_messages(history))
    messages.append(HumanMessage(content=question))

    response = llm.invoke(messages)
    return response.content, docs
