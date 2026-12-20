from unittest import TestCase
from unittest.mock import Mock, patch
from urllib import error, request
from arclet_cli.project_sync import transfer_body


class TransferTest(TestCase):
    @patch("arclet_cli.project_sync.request.build_opener")
    def test_only_counts_and_status_leave_adapter(self, opener):
        report = Mock()
        req = request.Request("https://example.org/private", data=b"private",
                              headers={"Authorization": "Bearer secret"})
        response = opener.return_value.open.return_value.__enter__.return_value
        response.read.return_value = b"document"
        response.status = 200
        self.assertEqual(transfer_body(req, 30, report, 10), b"document")
        response.read.assert_called_once_with(10)
        report.assert_called_once_with(7, 8, 200)
        report.reset_mock()
        opener.return_value.open.side_effect = error.HTTPError(req.full_url, 403, "secret", {}, None)
        with self.assertRaises(error.HTTPError):
            transfer_body(req, 5, report)
        report.assert_called_once_with(7, None, 403)
