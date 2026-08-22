import argparse
import logging
import os
from pathlib import Path

from dotenv import load_dotenv
from langchain_aws import BedrockEmbeddings
from langchain_core.documents import Document
from langchain_pinecone import PineconeVectorStore
from langchain_text_splitters import RecursiveCharacterTextSplitter

logger = logging.getLogger(__name__)


def ingest_document(
    file_path: str | os.PathLike[str], *, source: str | None = None
) -> dict[str, object]:
    """Split a UTF-8 text file and store its chunks in Pinecone."""
    path = Path(file_path)

    try:
        load_dotenv()
        index_name = os.getenv("PINECONE_INDEX")
        if not index_name:
            raise ValueError("PINECONE_INDEX is not configured")
        if not path.exists():
            raise FileNotFoundError(f"Document not found: {path}")
        if not path.is_file():
            raise ValueError(f"Document path is not a file: {path}")

        try:
            content = path.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError("Document must be valid UTF-8 text") from exc
        if not content.strip():
            raise ValueError("Document is empty")

        document_source = source or str(path)
        logger.info("Starting document ingestion", extra={"source": document_source})
        embedding = BedrockEmbeddings(
            model_id=os.getenv(
                "AWS_BEDROCK_EMBEDDING_MODEL_ID",
                "amazon.titan-embed-text-v2:0",
            ),
            dimensions=512,
            normalize=True,
            region_name=os.getenv("AWS_DEFAULT_REGION", "us-east-1"),
        )
        documents = [
            Document(
                page_content=content,
                metadata={"source": document_source},
            )
        ]

        text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=1000, chunk_overlap=100
        )
        docs = text_splitter.split_documents(documents)
        logger.info("Split document into %d chunks", len(docs))

        PineconeVectorStore.from_documents(
            docs,
            index_name=index_name,
            embedding=embedding,
            namespace="default",
        )
        logger.info(
            "Document ingestion completed",
            extra={"source": document_source, "index": index_name, "chunks": len(docs)},
        )

        return {
            "status": "success",
            "message": "Document ingested successfully",
            "index_name": index_name,
            "chunks": len(docs),
        }

    except (FileNotFoundError, OSError, ValueError) as exc:
        logger.warning("Document ingestion rejected: %s", exc)
        return {
            "status": "error",
            "error": {"code": "INVALID_DOCUMENT", "message": str(exc)},
        }
    except Exception:
        logger.exception("Unexpected document ingestion failure")
        return {
            "status": "error",
            "error": {
                "code": "INGESTION_FAILED",
                "message": "Unable to ingest the document",
            },
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Ingest a document into Pinecone")
    parser.add_argument("file_path", help="Path to the UTF-8 text document")
    args = parser.parse_args()

    result = ingest_document(args.file_path)
    logging.basicConfig(level=logging.INFO)
    print(result.get("message") or result["error"]["message"])
    raise SystemExit(0 if result["status"] == "success" else 1)
