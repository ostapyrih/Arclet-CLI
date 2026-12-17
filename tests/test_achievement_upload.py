import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from arclet_cli.developer_upload import AWARD_DECLARATION_TYPE, upload_payload


class AchievementUploadTest(unittest.TestCase):
    def test_opt_in_transport_binds_exact_bytes(self):
        blob = bytes(12)
        self.assertEqual(upload_payload(blob,"sample",None,0),(blob,"application/octet-stream"))
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/"declarations.json"
            entry = dict(schema=1,game="sample",version=0,sha512=hashlib.sha512(blob).hexdigest(),achievements=[])
            body = json.dumps(entry).encode()
            p.write_bytes(body)
            payload, mime = upload_payload(blob,"sample",p,0)
            self.assertEqual(mime, AWARD_DECLARATION_TYPE)
            self.assertEqual(payload, len(body).to_bytes(4,"little")+body+blob)
            with self.assertRaisesRegex(ValueError,"do not match"):
                upload_payload(blob+b"modified","sample",p,0)

    def test_transport_limit_local(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/"too-big.json"
            p.write_bytes(bytes(32769))
            with self.assertRaisesRegex(ValueError,"32 KiB"):
                upload_payload(b"test","sample",p,0)


if __name__ == "__main__":
    unittest.main()
