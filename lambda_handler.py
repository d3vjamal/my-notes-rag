import serverless_wsgi

from server import app


def handler(event, context):
    """Translate an API Gateway HTTP API event into a Flask request."""
    return serverless_wsgi.handle_request(app, event, context)
