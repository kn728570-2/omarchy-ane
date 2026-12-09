#!/usr/bin/env python3
"""Offline shell contract tests. The builder and archive are real; bootstrap is mocked."""
import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest

SCRIPT = pathlib.Path(__file__).resolve().with_name("build-debian-arm64-lab-root.sh")


class PortableRootTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="ane profile ")
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)
        self.bin = self.root / "mock bin"
        self.bin.mkdir()
        self.script = self.root / "relocated builder.sh"
        shutil.copyfile(SCRIPT, self.script)
        self.output = self.root / "new root.tar"
        self.env = dict(os.environ, PATH=str(self.bin) + ":/usr/bin:/bin",
                        HOME=str(self.root / "different home"))
        self.stub("uname", "echo aarch64")
        self.stub("dpkg", "echo arm64")
        self.stub("id", "echo 1000")
        self.stub("mmdebstrap", """
set -eu
for target do
    case "$target" in
        */rootfs.tar) break ;;
    esac
done
case "\${TEST_MODE:-good}" in
    failure) exit 12 ;;
    corrupt) printf invalid > "$target"; exit 0 ;;
    empty) : > "$target"; exit 0 ;;
    race) mkdir -- "$PUBLIC_OUTPUT" ;;
esac
tar -cf "$target" --files-from=/dev/null
""".replace("\\$", "$"))

    def stub(self, name, body):
        p = self.bin / name
        p.write_text("#!/bin/sh\n" + body + "\n")
        p.chmod(0o755)

    def run_builder(self, *args, **extra):
        return subprocess.run(["sh", str(self.script), *map(str, args)],
                              cwd=self.root, env=dict(self.env, **extra),
                              capture_output=True, text=True)

    def clean(self):
        self.assertEqual(list(self.root.glob(".debian-ane-root.*")), [])

    def test_help_and_invalid_arguments(self):
        self.assertEqual(self.run_builder("--help").returncode, 0)
        for args in [(), ("bad.img",), ("one.tar", "two.tar")]:
            self.assertNotEqual(self.run_builder(*args).returncode, 0)
        self.clean()

    def test_relocated_script_and_spaces(self):
        result = self.run_builder("new root.tar")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(self.output.is_file())
        self.assertIn("DEBIAN_ARM64_ROOT_ARCHIVE_CREATED", result.stdout)
        self.clean()

    def test_wrong_architecture(self):
        self.stub("uname", "echo x86_64")
        self.assertNotEqual(self.run_builder(self.output).returncode, 0)
        self.assertFalse(self.output.exists())
        self.clean()

    def test_root_refusal(self):
        self.stub("id", "echo 0")
        self.assertNotEqual(self.run_builder(self.output).returncode, 0)
        self.clean()

    def test_existing_destination_preserved(self):
        self.output.write_bytes(b"original")
        self.assertNotEqual(self.run_builder(self.output).returncode, 0)
        self.assertEqual(self.output.read_bytes(), b"original")
        self.clean()

    def test_dangling_symlink_refusal(self):
        target = self.root / "absent"
        self.output.symlink_to(target)
        self.assertNotEqual(self.run_builder(self.output).returncode, 0)
        self.assertFalse(target.exists())
        self.assertTrue(self.output.is_symlink())
        self.clean()

    def test_bootstrap_failures(self):
        for mode in ("failure", "corrupt", "empty"):
            with self.subTest(mode=mode):
                self.assertNotEqual(self.run_builder(self.output, TEST_MODE=mode).returncode, 0)
                self.assertFalse(self.output.exists())
                self.clean()

    def test_racing_directory_is_not_modified(self):
        result = self.run_builder(self.output, TEST_MODE="race",
                                  PUBLIC_OUTPUT=str(self.output))
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(list(self.output.iterdir()), [])
        self.clean()


if __name__ == "__main__":
    unittest.main()
