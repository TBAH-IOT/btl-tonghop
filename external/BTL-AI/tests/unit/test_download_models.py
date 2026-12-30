"""Pinned public-model downloads using temporary files and no network access."""

import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import call, patch

from tools import download_models


class DownloadModelsTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.model = b"verified-model-fixture"
        self.license = "MIT License\nCopyright (c) Shiqi Yu\nPermission is hereby granted.\n"
        self.manifest = {
            "filename": "face_detection_test.onnx",
            "url": "https://model.invalid/face_detection_test.onnx",
            "size_bytes": len(self.model),
            "sha256": hashlib.sha256(self.model).hexdigest(),
            "license_url": "https://model.invalid/LICENSE",
        }
        (self.directory / "manifest.json").write_text(json.dumps(self.manifest), encoding="utf-8")
        self.target = self.directory / self.manifest["filename"]
        self.license_path = self.directory / "LICENSE.YuNet"
        patches = (
            patch.object(download_models, "DIRECTORY", self.directory),
            patch("tools.download_models.urllib.request.urlopen"),
            patch("sys.stdout", new_callable=io.StringIO),
        )
        for current_patch in patches:
            started = current_patch.start()
            self.addCleanup(current_patch.stop)
            if current_patch is patches[1]:
                self.urlopen = started

    def responses(self, model: bytes, license_text: str | None = None):
        payloads = [model]
        if license_text is not None:
            payloads.append(license_text.encode("utf-8"))
        self.urlopen.side_effect = [io.BytesIO(payload) for payload in payloads]

    def assert_no_partial_model(self):
        self.assertFalse(self.target.exists())
        self.assertEqual(list(self.directory.glob("*.part")), [])

    def test_existing_verified_model_does_not_access_network(self):
        self.target.write_bytes(self.model)
        self.assertEqual(download_models.main(), 0)
        self.urlopen.assert_not_called()
        self.assertEqual(self.target.read_bytes(), self.model)
        self.assertEqual(list(self.directory.glob("*.part")), [])

    def test_existing_bad_model_is_preserved_and_not_redownloaded(self):
        for content in (b"bad", b"x" * len(self.model)):
            with self.subTest(size=len(content)):
                self.target.write_bytes(content)
                with self.assertRaisesRegex(RuntimeError, "Model sai checksum"):
                    download_models.main()
                self.assertEqual(self.target.read_bytes(), content)
                self.urlopen.assert_not_called()
                self.assertFalse(self.license_path.exists())
                self.assertEqual(list(self.directory.glob("*.part")), [])

    def test_downloaded_wrong_hash_is_rejected_before_license_or_file_creation(self):
        self.responses(b"x" * len(self.model))
        with self.assertRaisesRegex(RuntimeError, "sai kích thước/SHA256"):
            download_models.main()
        self.urlopen.assert_called_once_with(self.manifest["url"], timeout=30)
        self.assert_no_partial_model()
        self.assertFalse(self.license_path.exists())

    def test_downloaded_wrong_size_is_rejected_before_license_or_file_creation(self):
        for content in (self.model[:-1], self.model + b"unexpected extra bytes"):
            with self.subTest(size=len(content)):
                self.urlopen.reset_mock()
                self.responses(content)
                with self.assertRaisesRegex(RuntimeError, "sai kích thước/SHA256"):
                    download_models.main()
                self.urlopen.assert_called_once_with(self.manifest["url"], timeout=30)
                self.assert_no_partial_model()
                self.assertFalse(self.license_path.exists())

    def test_wrong_license_does_not_publish_model_or_license(self):
        for license_text in ("MIT License\nSomeone Else", "Other License\nShiqi Yu", ""):
            with self.subTest(license=license_text):
                self.urlopen.reset_mock()
                self.responses(self.model, license_text)
                with self.assertRaisesRegex(RuntimeError, "License model không đúng"):
                    download_models.main()
                self.assertEqual(self.urlopen.call_args_list, [
                    call(self.manifest["url"], timeout=30),
                    call(self.manifest["license_url"], timeout=30),
                ])
                self.assert_no_partial_model()
                self.assertFalse(self.license_path.exists())

    def test_correct_model_and_mit_license_are_stored_without_partial_file(self):
        self.responses(self.model, self.license)
        self.assertEqual(download_models.main(), 0)
        self.assertEqual(self.target.read_bytes(), self.model)
        self.assertEqual(hashlib.sha256(self.target.read_bytes()).hexdigest(), self.manifest["sha256"])
        self.assertEqual(self.license_path.read_text(encoding="utf-8"), self.license)
        self.assertEqual(list(self.directory.glob("*.part")), [])
        self.assertEqual(self.urlopen.call_args_list, [
            call(self.manifest["url"], timeout=30),
            call(self.manifest["license_url"], timeout=30),
        ])

    def test_failed_atomic_publish_removes_temporary_model(self):
        self.responses(self.model, self.license)
        with patch.object(Path, "replace", side_effect=OSError("publish failed")):
            with self.assertRaisesRegex(OSError, "publish failed"):
                download_models.main()
        self.assert_no_partial_model()

    def test_recognition_manifest_requires_apache_license_and_uses_separate_filename(self):
        manifest = {**self.manifest, "license": "Apache-2.0", "license_filename": "LICENSE.SFace"}
        (self.directory / "sface_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        self.responses(self.model, self.license)
        with self.assertRaisesRegex(RuntimeError, "License model không đúng"):
            download_models.main("sface_manifest.json")
        self.assert_no_partial_model()
        apache = "Apache License\nVersion 2.0, January 2004\n"
        self.responses(self.model, apache)
        self.assertEqual(download_models.main("sface_manifest.json"), 0)
        self.assertEqual((self.directory / "LICENSE.SFace").read_text(), apache)
        self.assertFalse(self.license_path.exists())
        self.assertEqual(self.target.read_bytes(), self.model)

    def test_pad_manifest_rejects_unpinned_license_before_publishing(self):
        apache = "Apache License\nVersion 2.0, January 2004\n"
        manifest = {**self.manifest, "license": "Apache-2.0", "license_filename": "LICENSE.MiniFASNet",
                    "license_sha256": hashlib.sha256(apache.encode()).hexdigest()}
        (self.directory / "pad_manifest.json").write_text(json.dumps(manifest))
        self.responses(self.model, apache + "unexpected change")
        with self.assertRaisesRegex(RuntimeError, "License model sai SHA256"):
            download_models.main("pad_manifest.json")
        self.assert_no_partial_model()
        self.assertFalse((self.directory / "LICENSE.MiniFASNet").exists())
        self.responses(self.model, apache)
        self.assertEqual(download_models.main("pad_manifest.json"), 0)
        self.assertEqual((self.directory / "LICENSE.MiniFASNet").read_text(), apache)


if __name__ == "__main__":
    unittest.main()
