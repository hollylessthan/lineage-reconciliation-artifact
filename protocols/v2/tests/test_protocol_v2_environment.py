import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from protocol_v2_environment import (assert_running, enumerate_images, lock_images, pin,
                                      render_override, validate_lock)

DIGEST = "sha256:" + "a" * 64


class ImageLockTests(unittest.TestCase):
    def test_registry_with_port(self):
        image = "registry.example:5000/project/app:v1"
        self.assertEqual(pin(image, lambda _: "Name: app\nDigest: " + DIGEST + "\n"),
                         "registry.example:5000/project/app@" + DIGEST)

    def test_lock_coverage(self):
        images = ["postgres:16.6", "mysql:8.2"]
        locked = lock_images(images, lambda _: "Digest: " + DIGEST)
        validate_lock(images, locked)
        with self.assertRaises(ValueError):
            validate_lock(images, {"postgres:16.6": locked["postgres:16.6"]})

    def test_ambiguous_digest_rejected(self):
        with self.assertRaises(ValueError):
            pin("postgres:16", lambda _: "Digest: " + DIGEST + "\nDigest: " + DIGEST)

    def test_invalid_pin_rejected(self):
        with self.assertRaises(ValueError):
            validate_lock(["postgres:16"], {"postgres:16": "postgres:16"})

    def test_already_pinned(self):
        image = "postgres@" + DIGEST
        self.assertEqual(pin(image, lambda _: self.fail("registry lookup unnecessary")), image)


class DeploymentTests(unittest.TestCase):
    LOCK = {"postgres:16.6": "postgres@" + DIGEST,
            "acryldata/datahub-gms:v1.8.0": "acryldata/datahub-gms@sha256:" + "b" * 64}

    def test_running_match(self):
        recs = assert_running(self.LOCK, [
            {"name": "pg", "configured": "postgres:16.6", "repo_digests": ["postgres@" + DIGEST]},
            {"name": "gms", "configured": "acryldata/datahub-gms@sha256:" + "b" * 64,
             "repo_digests": ["docker.io/acryldata/datahub-gms@sha256:" + "b" * 64]}])
        self.assertTrue(all(r["match"] for r in recs))

    def test_moved_tag_rejected(self):
        with self.assertRaises(ValueError):
            assert_running(self.LOCK, [{"name": "pg", "configured": "postgres:16.6",
                                        "repo_digests": ["postgres@sha256:" + "c" * 64]}])

    def test_unlocked_container_rejected(self):
        with self.assertRaises(ValueError):
            assert_running(self.LOCK, [{"name": "x", "configured": "redis:7", "repo_digests": []}])

    def test_render_override(self):
        out = render_override(self.LOCK, {"gms": "acryldata/datahub-gms:v1.8.0"})
        self.assertEqual(out["services"]["gms"]["image"], self.LOCK["acryldata/datahub-gms:v1.8.0"])
        with self.assertRaises(ValueError):
            render_override(self.LOCK, {"kafka": "confluentinc/cp-kafka:8.2.2"})

    def test_enumerate(self):
        class R:
            stdout = "mysql:8.2\nacryldata/datahub-gms:v1.8.0\n"
        got = enumerate_images({"direct": ["postgres:16.6"], "compose": [{"args": ["-f", "x.yml"], "env": {}}]},
                               run=lambda *a, **k: R())
        self.assertEqual(got, ["acryldata/datahub-gms:v1.8.0", "mysql:8.2", "postgres:16.6"])


if __name__ == "__main__":
    unittest.main()
