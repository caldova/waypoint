"""save_invoice_review writes each day's review to its own dated file."""

from __future__ import annotations

import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import tools  # noqa: E402
from test_report_writer import DETAIL  # noqa: E402


class ReviewFileNameTest(unittest.IsolatedAsyncioTestCase):
    async def test_review_file_is_named_for_the_invoice_and_the_prepared_date(self) -> None:
        published: dict = {}

        async def publish(*, rendered_docx, rendered_markdown, title, activity):
            published["docx"] = rendered_docx
            published["text"] = zipfile.ZipFile(rendered_docx).read("word/document.xml").decode()
            return {
                "teams_link_url": "https://example.test/doc",
                "web_url": "https://example.test/doc",
                "share_status": "shared_link_created",
                "storage": "onedrive",
            }

        async def bundle(invoice_id, *, refresh):
            return DETAIL, None, 0

        async def no_status(*args, **kwargs):
            return None

        with tempfile.TemporaryDirectory() as state, mock.patch.multiple(
            tools,
            _review_invoice_id=lambda invoice_id: (invoice_id, None),
            _load_review_bundle=bundle,
            _publish_rendered_report=publish,
            _state_dir=lambda: Path(state),
            _now=lambda: "2026-12-03T16:20:00+00:00",
            report_status=no_status,
            record_review_document=lambda response: None,
        ):
            result = await tools._save_invoice_review_impl(
                None, invoice_id="INV-2026-08034", summary="Summary.", recommendation="Hold."
            )

        self.assertTrue(result["ok"], result)
        self.assertEqual(published["docx"].name, "invoice-review-INV-2026-08034-2026-12-03.docx")
        self.assertIn("Prepared Dec 3, 2026", published["text"])


if __name__ == "__main__":
    unittest.main()
