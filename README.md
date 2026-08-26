# My Notes RAG

A serverless Retrieval-Augmented Generation (RAG) API for uploading personal text notes and asking questions grounded in their content.

The application validates and stores uploaded notes in Amazon S3, splits them into searchable chunks, creates embeddings with Amazon Bedrock, and indexes the vectors in Pinecone. When a user asks a question, the API retrieves the most relevant chunks and asks Amazon Nova to answer using that context.

## Features

- Upload UTF-8 `.txt` notes through a REST API
- Validate filenames, file types, encoding, content, and upload size
- Preserve original documents in a private Amazon S3 bucket
- Generate unique S3 object keys to prevent accidental overwrites
- Split documents into overlapping chunks for better retrieval
- Generate 512-dimensional embeddings with Amazon Titan Text Embeddings V2
- Store and search document vectors in Pinecone
- Retrieve the three most relevant chunks for each question
- Generate grounded answers with Amazon Nova Lite
- Return consistent JSON success and error responses
- Run locally as a Flask application
- Deploy serverlessly with AWS Lambda and API Gateway
- Provision AWS resources with CloudFormation
- Support CloudWatch logging, AWS X-Ray tracing, and API throttling

## How it works

### Document ingestion

```text
Text file
   |
   v
Flask validation
   |
   +------> Original file stored in Amazon S3
   |
   v
Recursive text splitting
   |
   v
Amazon Titan embeddings
   |
   v
Pinecone vector index
```

The application splits each document into chunks of 1,000 characters with an overlap of 100 characters. Every chunk includes its S3 source URI as metadata.

### Question answering

```text
Question
   |
   v
Question embedding
   |
   v
Pinecone similarity search
   |
   v
Top 3 relevant chunks
   |
   v
Grounded prompt + Amazon Nova
   |
   v
JSON answer
```

The model is instructed to answer using only the retrieved context. This reduces unsupported answers, although RAG does not guarantee that every generated response is correct.

## Technology stack

| Component | Technology |
|---|---|
| API | Python and Flask |
| RAG orchestration | LangChain |
| Document storage | Amazon S3 |
| Embedding model | Amazon Titan Text Embeddings V2 |
| Chat model | Amazon Nova Lite |
| Vector database | Pinecone |
| Compute | AWS Lambda |
| API gateway | Amazon API Gateway HTTP API |
| Infrastructure | AWS CloudFormation |
| Monitoring | Amazon CloudWatch and AWS X-Ray |

## Project structure

```text
.
├── server.py              # Flask routes, validation, and API errors
├── storage.py             # Validated document uploads to S3
├── ingest.py              # Chunking, embedding, and Pinecone ingestion
├── query.py               # Retrieval and grounded answer generation
├── lambda_handler.py      # AWS Lambda WSGI adapter
├── cloudformation.yaml    # Serverless AWS infrastructure
├── pyproject.toml         # Project metadata and dependencies
├── uv.lock                # Locked Python dependencies
└── wb.txt                 # Example text document
```

## Prerequisites

Before running the application, you need:

- Python 3.11 or later
- AWS credentials configured locally
- Amazon Bedrock model access in `ap-south-1`
- A private S3 bucket
- A Pinecone account, API key, and existing index
- A Pinecone index configured for 512-dimensional vectors

The Lambda deployment uses Python 3.12 on the ARM64 architecture.

## Installation

### Using uv

```bash
uv sync
```

Run commands inside the managed environment with `uv run`, for example:

```bash
uv run python server.py
```

### Using pip

Create and activate a virtual environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

Install the project and its dependencies:

```bash
pip install -e .
```

## Configuration

Create a local `.env` file or export the required environment variables. Never commit real credentials to Git.

```dotenv
PINECONE_API_KEY=your-pinecone-api-key
PINECONE_INDEX=your-pinecone-index
S3_DOCUMENT_BUCKET=your-private-s3-bucket
AWS_DEFAULT_REGION=ap-south-1
AWS_BEDROCK_CHAT_MODEL_ID=amazon.nova-lite-v1:0
MAX_UPLOAD_BYTES=4000000
LOG_LEVEL=INFO
PORT=5000
```

| Variable | Required | Purpose | Default |
|---|---:|---|---|
| `PINECONE_API_KEY` | Yes | Authenticates with Pinecone | None |
| `PINECONE_INDEX` | Yes | Existing Pinecone index name | None |
| `S3_DOCUMENT_BUCKET` | Yes | Bucket for original uploaded notes | None |
| `AWS_DEFAULT_REGION` | Recommended | Region used by the S3 client | `us-east-1` |
| `AWS_BEDROCK_CHAT_MODEL_ID` | No | Bedrock chat model or inference profile | `amazon.nova-lite-v1:0` |
| `MAX_UPLOAD_BYTES` | No | Maximum accepted upload size | 5 MiB locally |
| `LOG_LEVEL` | No | Application logging level | `INFO` |
| `PORT` | No | Local Flask port | `5000` |

The current embedding and query code uses the `ap-south-1` Bedrock region and the `amazon.titan-embed-text-v2:0` embedding model directly. Nova model IDs beginning with `amazon.nova-` are converted to the corresponding `apac.` inference profile ID.

AWS authentication follows the standard `boto3` credential chain. For local development, credentials may come from the AWS CLI profile or environment. In Lambda, the execution role supplies AWS permissions.

## Run locally

Start the Flask development server:

```bash
uv run python server.py
```

The API will be available at:

```text
http://localhost:5000
```

## API reference

### Health check

```http
GET /health
```

Example request:

```bash
curl http://localhost:5000/health
```

Response:

```json
{
  "status": "ok"
}
```

### Upload and ingest a note

```http
POST /ingest
Content-Type: multipart/form-data
```

The form must contain a field named `file` with a non-empty UTF-8 `.txt` file.

Example request:

```bash
curl -X POST http://localhost:5000/ingest \
  -F "file=@wb.txt"
```

Example success response:

```json
{
  "status": "success",
  "message": "Document ingested successfully",
  "index_name": "my-own-rag-db",
  "chunks": 1,
  "document": {
    "filename": "wb.txt",
    "bucket": "own-rag-app",
    "key": "uploads/generated-document-id.txt",
    "uri": "s3://own-rag-app/uploads/generated-document-id.txt"
  }
}
```

### Ask a question

```http
POST /ask
Content-Type: application/json
```

Request body:

```json
{
  "question": "What does Jamaluddin specialize in?"
}
```

Example request:

```bash
curl -X POST http://localhost:5000/ask \
  -H "Content-Type: application/json" \
  -d '{"question":"What does Jamaluddin specialize in?"}'
```

Example response:

```json
{
  "status": "success",
  "question": "What does Jamaluddin specialize in?",
  "answer": "Jamaluddin specializes in cloud-native backends and multi-agent AI systems."
}
```

## Error format

All expected API failures use a consistent structure:

```json
{
  "status": "error",
  "error": {
    "code": "INVALID_QUESTION",
    "message": "Question must be a non-empty string"
  }
}
```

Common errors include:

| HTTP status | Error code | Meaning |
|---:|---|---|
| `400` | `MISSING_FILE` | The multipart request has no `file` field |
| `400` | `EMPTY_FILE` | The uploaded file contains no data |
| `400` | `INVALID_TEXT_ENCODING` | The document is not valid UTF-8 |
| `400` | `INVALID_QUESTION` | The question is missing or empty |
| `413` | `FILE_TOO_LARGE` | The upload exceeds the configured limit |
| `415` | `INVALID_FILE_TYPE` | The uploaded file is not a `.txt` file |
| `415` | `INVALID_CONTENT_TYPE` | `/ask` did not receive JSON |
| `404` | `NO_CONTEXT` | No relevant notes were found |
| `503` | `SERVICE_NOT_CONFIGURED` | Required query configuration is missing |
| `503` | `STORAGE_FAILED` | The document could not be stored in S3 |
| `503` | `INGESTION_FAILED` | Document vectorization or indexing failed |
| `503` | `QUERY_FAILED` | Retrieval or answer generation failed |

## Command-line ingestion

A local text file can also be ingested without the HTTP upload route:

```bash
uv run python ingest.py wb.txt
```

This path adds the document to Pinecone but does not first upload it to S3.

## AWS deployment

`cloudformation.yaml` provisions the Lambda function, API Gateway HTTP API, routes, log group, execution role, tracing, throttling, and runtime configuration.

The template expects an existing:

- S3 bucket containing the packaged Lambda ZIP
- Private S3 bucket for uploaded documents
- Pinecone index

Required CloudFormation parameters include:

| Parameter | Description |
|---|---|
| `DeploymentPackageBucket` | S3 bucket containing the Lambda ZIP |
| `DeploymentPackageKey` | Object key of the Lambda ZIP |
| `DeploymentPackageVersion` | Optional immutable S3 object version |
| `DocumentBucketName` | Existing private document bucket |
| `PineconeApiKey` | Pinecone credential passed to Lambda |
| `PineconeIndex` | Existing Pinecone index name |
| `BedrockChatModelId` | Bedrock inference profile ID or ARN |
| `MaximumUploadBytes` | Upload limit, capped at 4,000,000 bytes |

Example deployment after building and uploading a Lambda-compatible ZIP:

```bash
aws cloudformation deploy \
  --template-file cloudformation.yaml \
  --stack-name my-notes-rag \
  --capabilities CAPABILITY_IAM \
  --parameter-overrides \
    DeploymentPackageBucket=your-package-bucket \
    DeploymentPackageKey=my-notes-rag/function.zip \
    DocumentBucketName=your-document-bucket \
    PineconeApiKey=your-pinecone-api-key \
    PineconeIndex=your-pinecone-index
```

After deployment, read the API URL from the stack outputs:

```bash
aws cloudformation describe-stacks \
  --stack-name my-notes-rag \
  --query "Stacks[0].Outputs[?OutputKey=='ApiUrl'].OutputValue" \
  --output text
```

> Passing secrets directly on a command line can expose them through shell history. For production, use a safer secret-management and deployment workflow.

## Security considerations

The application currently includes several defensive measures:

- Only validated UTF-8 text files are accepted
- Filenames are sanitized
- S3 keys are generated by the server
- The document bucket is expected to remain private
- The Lambda role can upload only beneath the `uploads/` prefix
- Detailed internal exceptions are logged instead of returned to clients
- Upload size and API request rates are limited

Before using the project in production, consider adding:

- API authentication and authorization
- Per-user Pinecone namespaces or metadata filters
- AWS Secrets Manager or Systems Manager Parameter Store
- S3 encryption, retention, and deletion policies
- A document deletion flow that also removes Pinecone vectors
- Content scanning and stricter input controls
- Retry, timeout, and idempotency strategies
- Source citations and an explicit insufficient-context response

## Current limitations

- Only UTF-8 `.txt` files are supported
- The API has no built-in authentication
- All vectors use the shared `default` Pinecone namespace
- Duplicate documents are not detected
- Documents cannot yet be updated or deleted through the API
- Answers do not currently return source citations
- Retrieval uses a fixed top-three result count
- Chunk size, embedding model, and Bedrock region are currently fixed in code
- No automated test suite is included yet

## License

No license has been specified for this project yet. Add a `LICENSE` file before distributing or accepting external contributions.
