import logging
import os
import tempfile

from dotenv import load_dotenv
from flask import Flask, jsonify, request
from werkzeug.exceptions import BadRequest, RequestEntityTooLarge
from werkzeug.utils import secure_filename

from ingest import ingest_document
from query import QueryError, ask
from storage import StorageError, upload_text_file

load_dotenv()
logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger(__name__)

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = int(
    os.getenv("MAX_UPLOAD_BYTES", str(5 * 1024 * 1024))
)


def error_response(code: str, message: str, status: int):
    """Build a consistent JSON error response."""
    return jsonify({"status": "error", "error": {"code": code, "message": message}}), status


@app.get("/health")
def health():
    return jsonify({"status": "ok"}), 200


@app.post("/ask")
def query_rag():
    if not request.is_json:
        return error_response("INVALID_CONTENT_TYPE", "Expected application/json", 415)

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return error_response("INVALID_JSON", "Request body must be a JSON object", 400)

    question = data.get("question")
    if not isinstance(question, str) or not question.strip():
        return error_response(
            "INVALID_QUESTION", "Question must be a non-empty string", 400
        )

    try:
        answer = ask(question.strip())
        return jsonify({"status": "success", "question": question.strip(), "answer": answer})
    except QueryError as exc:
        status = 503 if exc.code in {
            "SERVICE_NOT_CONFIGURED", "QUERY_FAILED"} else 404
        return error_response(exc.code, str(exc), status)


@app.post("/ingest")
def ingest_file():
    temp_path: str | None = None
    try:
        if "file" not in request.files:
            return error_response("MISSING_FILE", "No file was provided", 400)

        uploaded_file = request.files["file"]
        filename = secure_filename(uploaded_file.filename or "")
        if not filename:
            return error_response("INVALID_FILENAME", "A valid filename is required", 400)
        if os.path.splitext(filename)[1].lower() != ".txt":
            return error_response(
                "INVALID_FILE_TYPE", "Only UTF-8 .txt files are accepted", 415
            )

        content = uploaded_file.read()
        if not content:
            return error_response("EMPTY_FILE", "Uploaded text file is empty", 400)
        try:
            decoded_content = content.decode("utf-8")
        except UnicodeDecodeError:
            return error_response(
                "INVALID_TEXT_ENCODING", "Text file must use UTF-8 encoding", 400
            )
        if not decoded_content.strip() or "\x00" in decoded_content:
            return error_response(
                "INVALID_TEXT_CONTENT", "File must contain valid non-empty text", 400
            )

        with tempfile.NamedTemporaryFile(delete=False, suffix=".txt") as temp_file:
            temp_path = temp_file.name
            temp_file.write(content)

        bucket, object_key = upload_text_file(temp_path, filename)
        source_uri = f"s3://{bucket}/{object_key}"
        result = ingest_document(temp_path, source=source_uri)
        if result["status"] == "error":
            error = result["error"]
            status = 400 if error["code"] == "INVALID_DOCUMENT" else 503
            return error_response(error["code"], error["message"], status)

        result["document"] = {
            "filename": filename,
            "bucket": bucket,
            "key": object_key,
            "uri": source_uri,
        }
        return jsonify(result), 201
    except StorageError as exc:
        return error_response("STORAGE_FAILED", str(exc), 503)
    except (BadRequest, RequestEntityTooLarge):
        raise
    except Exception:
        logger.exception("Unexpected upload handling failure")
        return error_response(
            "INTERNAL_ERROR", "An unexpected server error occurred", 500
        )
    finally:
        if temp_path:
            try:
                os.unlink(temp_path)
            except FileNotFoundError:
                pass
            except OSError:
                logger.exception("Failed to remove temporary upload")


@app.errorhandler(RequestEntityTooLarge)
def handle_large_upload(_error):
    return error_response("FILE_TOO_LARGE", "Uploaded file exceeds the size limit", 413)


@app.errorhandler(BadRequest)
def handle_bad_request(_error):
    return error_response("BAD_REQUEST", "The request could not be processed", 400)


@app.errorhandler(404)
def handle_not_found(_error):
    return error_response("NOT_FOUND", "Route not found", 404)


@app.errorhandler(405)
def handle_method_not_allowed(_error):
    return error_response("METHOD_NOT_ALLOWED", "Method not allowed", 405)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "5000")))
