"""HTTP/1.0 rejection handling for local clients on Windows."""


def discard_rejected_body(handler):
    # Closing a socket containing unread bytes can reset it before the client
    # sees the rejection. Never parse the body, trust ambiguous framing or wait
    # indefinitely for a caller that stopped uploading.
    if handler.command != "POST":
        return
    handler.close_connection = True
    lengths = handler.headers.get_all("Content-Length", [])
    if len(lengths) != 1 or "Transfer-Encoding" in handler.headers or "Expect" in handler.headers:
        return
    try:
        size = int(lengths[0])
        if 0 < size <= 200_000:
            handler.connection.settimeout(2)
            handler.rfile.read(size)
    except (ValueError, OSError):
        pass
