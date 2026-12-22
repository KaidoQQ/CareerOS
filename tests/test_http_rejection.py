import io
from email.message import Message
import unittest
from unittest.mock import Mock

from job_studio.http_rejection import discard_rejected_body


class RejectionTests(unittest.TestCase):
    def test_only_bounded_unambiguous_rejected_posts_are_drained(self):
        for headers, count in [
            ([("Content-Length", "2")], 2),
            ([("Content-Length", "2"), ("Content-Length", "2")], 0),
            ([("Content-Length", "2"), ("Transfer-Encoding", "chunked")], 0),
            ([("Content-Length", "2"), ("Expect", "100-continue")], 0),
            ([("Content-Length", "200001")], 0),
            ([("Content-Length", "-1")], 0),
            ([("Content-Length", "bad")], 0),
        ]:
            with self.subTest(headers=headers):
                handler = Mock(command="POST", headers=Message(), rfile=io.BytesIO(b"{}extra"))
                for key, value in headers:
                    handler.headers[key] = value
                discard_rejected_body(handler)
                self.assertTrue(handler.close_connection)
                self.assertEqual(handler.rfile.tell(), count)
                if count:
                    handler.connection.settimeout.assert_called_once_with(2)
