import logging
import os

from dotenv import load_dotenv
from langchain_aws import BedrockEmbeddings, ChatBedrockConverse
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_pinecone import PineconeVectorStore

logger = logging.getLogger(__name__)


class QueryError(RuntimeError):
    """A safe, expected error that can be returned to an API client."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


PROMPT = ChatPromptTemplate.from_template("""Answer the question using only the context below.

Context:
{context}

Question: {question}
""")


def _chat_model_id() -> str:
    """Return an inference-profile ID for Nova's on-demand inference."""
    configured_model = os.getenv(
        "AWS_BEDROCK_CHAT_MODEL_ID", "amazon.nova-lite-v1:0"
    )
    if not configured_model.startswith("amazon.nova-"):
        return configured_model
    return f"apac.{configured_model}"


def _format_documents(documents) -> str:
    return "\n\n".join(document.page_content for document in documents)


def ask(question: str) -> str:
    """Answer a question using relevant notes retrieved from Pinecone."""
    if not isinstance(question, str) or not question.strip():
        raise QueryError("INVALID_QUESTION",
                         "Question must be a non-empty string")

    load_dotenv()
    region_name = "ap-south-1"
    index_name = os.getenv("PINECONE_INDEX")
    if not index_name:
        logger.error("PINECONE_INDEX is not configured")
        raise QueryError("SERVICE_NOT_CONFIGURED",
                         "Query service is not configured")

    try:
        embedding = BedrockEmbeddings(
            model_id="amazon.titan-embed-text-v2:0",
            dimensions=512,
            normalize=True,
            region_name=region_name,
        )
        docsearch = PineconeVectorStore.from_existing_index(
            index_name=index_name,
            embedding=embedding,
            namespace="default",
        )
        documents = docsearch.as_retriever(search_kwargs={"k": 3}).invoke(
            question.strip()
        )
        if not documents:
            raise QueryError(
                "NO_CONTEXT", "No relevant notes were found for this question"
            )

        llm = ChatBedrockConverse(
            model_id=_chat_model_id(),
            region_name=region_name,
            temperature=0.2,
            max_tokens=512,
        )
        chain = PROMPT | llm | StrOutputParser()
        answer = chain.invoke(
            {
                "question": question.strip(),
                "context": _format_documents(documents),
            }
        )
        logger.info("Question answered successfully")
        return answer
    except QueryError:
        raise
    except Exception as exc:
        logger.exception("Unexpected query failure")
        raise QueryError(
            "QUERY_FAILED", "Unable to answer the question at this time"
        ) from exc
