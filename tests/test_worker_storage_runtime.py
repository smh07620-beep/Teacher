"""Focused regressions for the Flask-free local-worker storage adapter."""
import tempfile
import unittest
import re
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from teacher_app.storage.worker_runtime import WorkerMaterialStorageAdapter


ROOT = Path(__file__).parents[1]


class _Request:
    def __init__(self, result):
        self.result = result

    def execute(self):
        return self.result


class _DriveFiles:
    def __init__(self):
        self.created = []
        self.deleted = []

    def create(self, *, body, media_body=None, fields=""):
        self.created.append((body, media_body, fields))
        if body.get("mimeType") == "application/vnd.google-apps.folder":
            return _Request({"id": "folder-1", "name": body["name"]})
        return _Request({"id": "source-1", "name": body["name"]})

    def delete(self, *, fileId):
        self.deleted.append(fileId)
        return _Request({})


class _DriveService:
    def __init__(self):
        self.files_api = _DriveFiles()

    def files(self):
        return self.files_api


class _IdempotentDriveFiles:
    def __init__(self):
        self.created = []
        self.updated = []
        self.items = {}
        self.folder_count = 0
        self.file_count = 0

    def create(self, *, body, media_body=None, fields=""):
        is_folder = body.get("mimeType") == "application/vnd.google-apps.folder"
        if is_folder:
            self.folder_count += 1
            item_id = f"folder-{self.folder_count}"
        else:
            self.file_count += 1
            item_id = f"file-{self.file_count}"
        item = {
            "id": item_id,
            "name": body.get("name", ""),
            "mimeType": body.get("mimeType", "application/octet-stream"),
            "parents": list(body.get("parents") or []),
            "appProperties": dict(body.get("appProperties") or {}),
        }
        self.items[item_id] = item
        self.created.append((dict(body), media_body, fields, item_id))
        return _Request(dict(item))

    def list(self, *, q, spaces, fields, pageSize):
        parent_match = re.search(r"'([^']*)' in parents", q)
        parent = parent_match.group(1) if parent_match else ""
        properties = dict(re.findall(r"key='([^']+)' and value='([^']*)'", q))
        mime_match = re.search(r"mimeType = '([^']+)'", q)
        mime_type = mime_match.group(1) if mime_match else ""
        matches = []
        for item in self.items.values():
            if parent and parent not in item.get("parents", []):
                continue
            if mime_type and item.get("mimeType") != mime_type:
                continue
            if any(item.get("appProperties", {}).get(key) != value for key, value in properties.items()):
                continue
            matches.append(dict(item))
        return _Request({"files": matches})

    def update(self, *, fileId, body, media_body=None, fields=""):
        item = self.items[fileId]
        item["name"] = body.get("name", item.get("name", ""))
        item["appProperties"] = dict(body.get("appProperties") or item.get("appProperties") or {})
        self.updated.append((fileId, dict(body), media_body, fields))
        return _Request(dict(item))

    def delete(self, *, fileId):
        self.items.pop(fileId, None)
        return _Request({})


class _IdempotentDriveService:
    def __init__(self):
        self.files_api = _IdempotentDriveFiles()

    def files(self):
        return self.files_api


class WorkerStorageRuntimeTests(unittest.TestCase):
    def test_qpdf_check_rejects_structurally_invalid_pdf(self):
        adapter = WorkerMaterialStorageAdapter()
        with tempfile.TemporaryDirectory() as temp_name:
            pdf = Path(temp_name) / "source.pdf"
            pdf.write_bytes(b"%PDF-1.7\n")
            invalid = SimpleNamespace(returncode=2, stdout=b"", stderr=b"invalid xref")
            with patch("teacher_app.storage.worker_runtime.shutil.which", return_value="qpdf"), patch(
                "teacher_app.storage.worker_runtime.subprocess.run", return_value=invalid
            ):
                with self.assertRaisesRegex(RuntimeError, "qpdf"):
                    adapter._linearize_pdf_in_place(pdf)

    def test_qpdf_checks_before_and_after_linearization(self):
        adapter = WorkerMaterialStorageAdapter()
        calls = []
        with tempfile.TemporaryDirectory() as temp_name:
            pdf = Path(temp_name) / "source.pdf"
            pdf.write_bytes(b"%PDF-1.7\n")

            def run(args, **_kwargs):
                calls.append(list(args))
                if "--linearize" in args:
                    Path(args[-1]).write_bytes(b"%PDF-1.7\nlinearized")
                return SimpleNamespace(returncode=0, stdout=b"", stderr=b"")

            with patch("teacher_app.storage.worker_runtime.shutil.which", return_value="qpdf"), patch(
                "teacher_app.storage.worker_runtime.subprocess.run", side_effect=run
            ):
                self.assertTrue(adapter._linearize_pdf_in_place(pdf))
        self.assertEqual(sum("--check" in call for call in calls), 2)
        self.assertEqual(sum("--linearize" in call for call in calls), 1)

    def test_runtime_module_has_no_flask_or_legacy_app_dependency(self):
        source = ROOT.joinpath(
            "teacher_app", "storage", "worker_runtime.py"
        ).read_text(encoding="utf-8")
        self.assertNotIn("from flask", source)
        self.assertNotIn("import app", source)
        self.assertNotIn("boto3.client", source)
        self.assertNotIn("GoogleCredentials", source)


    def test_r2_publication_uses_deterministic_keys_and_manifest(self):
        adapter = WorkerMaterialStorageAdapter()
        calls = []

        class R2:
            def upload_file(self, filename, bucket, key, ExtraArgs=None):
                calls.append((Path(filename).name, bucket, key, dict(ExtraArgs or {})))

        with tempfile.TemporaryDirectory() as temp_name:
            temp = Path(temp_name)
            source = temp / "source.txt"
            source.write_text("worker material", encoding="utf-8")
            with patch(
                "teacher_app.storage.worker_runtime.providers.r2_client",
                return_value=R2(),
            ), patch(
                "teacher_app.storage.worker_runtime.providers.R2_BUCKET_NAME",
                "bucket",
            ):
                first = adapter.upload_source_to_r2(
                    "material-1",
                    source,
                    publish_key="pub-" + "a" * 64,
                    source_sha256="b" * 64,
                )
                second = adapter.upload_source_to_r2(
                    "material-1",
                    source,
                    publish_key="pub-" + "a" * 64,
                    source_sha256="b" * 64,
                )

        self.assertEqual(first[0], "materials/material-1/source.txt")
        self.assertEqual(first[0], second[0])
        self.assertEqual(first[2]["r2Objects"], second[2]["r2Objects"])
        self.assertEqual(first[2]["r2Objects"][0]["key"], first[0])
        self.assertGreater(first[2]["r2Objects"][0]["bytes"], 0)
        self.assertEqual([item[2] for item in calls], [first[0], first[0]])
        self.assertEqual(calls[0][3]["Metadata"]["smh-object-key"], "source")

    def test_r2_tree_reports_real_transferred_bytes(self):
        adapter = WorkerMaterialStorageAdapter()
        progress = []

        class R2:
            def upload_file(self, filename, bucket, key, ExtraArgs=None, Callback=None):
                size = Path(filename).stat().st_size
                if Callback is not None:
                    first = max(1, size // 2)
                    Callback(first)
                    Callback(size - first)

        with tempfile.TemporaryDirectory() as temp_name:
            temp = Path(temp_name)
            source = temp / "source.pdf"
            source.write_bytes(b"0123456789")
            slides = temp / "slides"
            slides.mkdir()
            slide = slides / "slide-01.png"
            slide.write_bytes(b"abcde")
            derivative = temp / "index.txt"
            derivative.write_bytes(b"xyz")
            with patch(
                "teacher_app.storage.worker_runtime.providers.r2_client",
                return_value=R2(),
            ), patch(
                "teacher_app.storage.worker_runtime.providers.R2_BUCKET_NAME",
                "bucket",
            ):
                adapter.upload_material_tree_to_r2(
                    "material-progress",
                    source,
                    slides,
                    1,
                    derivatives={"index.txt": derivative},
                    publish_key="pub-" + "a" * 64,
                    source_sha256="b" * 64,
                    progress_callback=lambda current, total, label: progress.append(
                        (current, total, label)
                    ),
                )

        self.assertTrue(progress)
        self.assertEqual(progress[-1][0], progress[-1][1])
        self.assertEqual(progress[-1][1], 18)
        self.assertTrue(any(label == "原始教材" for _current, _total, label in progress))
        self.assertTrue(any("預覽第 1/1 頁" in label for _current, _total, label in progress))
        self.assertTrue(any("index.txt" in label for _current, _total, label in progress))





if __name__ == "__main__":
    unittest.main()
