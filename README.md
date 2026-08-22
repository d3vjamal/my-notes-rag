# My Notes RAG

My Notes RAG is a small Flask API that stores text notes in Pinecone and answers questions using only the retrieved note content. Amazon Bedrock provides both the embeddings and chat model.

## How it works

1. `POST /ingest` accepts only a non-empty, UTF-8 `.txt` file.
2. The validated file is stored in a private S3 bucket under a unique object key.
3. The service splits the file into overlapping chunks and embeds them with Amazon Titan.
4. The chunks are stored in the configured Pinecone index with their S3 URI as the source.
5. `POST /ask` retrieves the three most relevant chunks and sends that context to an Amazon Bedrock chat model.

## Requirements

- Python 3.11 or newer
- AWS credentials with access to the configured Bedrock models
- A private S3 bucket and permission to upload objects to `uploads/*`
- A Pinecone account and index compatible with 512-dimension vectors
- [uv](https://docs.astral.sh/uv/) for dependency management

Create a `.env` file:

```dotenv
AWS_DEFAULT_REGION=us-east-1
AWS_BEDROCK_EMBEDDING_MODEL_ID=amazon.titan-embed-text-v2:0
AWS_BEDROCK_CHAT_MODEL_ID=amazon.nova-lite-v1:0
PINECONE_API_KEY=your-api-key
PINECONE_INDEX=your-index-name
S3_DOCUMENT_BUCKET=your-private-document-bucket
LOG_LEVEL=INFO
MAX_UPLOAD_BYTES=5242880
```

Do not commit `.env`; it is already ignored by Git.

## Run locally

```bash
uv sync
uv run python server.py
```

The API listens on `http://localhost:5000` by default.

Check service health:

```bash
curl http://localhost:5000/health
```

Ingest a text note:

```bash
curl -X POST http://localhost:5000/ingest \
  -F "file=@wb.txt"
```

The upload is rejected unless it has a `.txt` filename and contains valid,
non-empty UTF-8 text. The API stores accepted files as
`s3://<bucket>/uploads/<generated-id>.txt`; it never uses a client-provided S3
key. The AWS identity running the service needs only this S3 permission:

```json
{
  "Effect": "Allow",
  "Action": "s3:PutObject",
  "Resource": "arn:aws:s3:::your-private-document-bucket/uploads/*"
}
```

Ask a question:

```bash
curl -X POST http://localhost:5000/ask \
  -H "Content-Type: application/json" \
  -d '{"question":"What does this note explain?"}'
```

## API errors

Errors use one consistent JSON structure and do not expose internal exception details:

```json
{
  "status": "error",
  "error": {
    "code": "INVALID_QUESTION",
    "message": "Question must be a non-empty string"
  }
}
```

Detailed exceptions are written to application logs for diagnosis. Uploaded files are size-limited, sanitized, written to secure temporary paths, and removed after every request.
