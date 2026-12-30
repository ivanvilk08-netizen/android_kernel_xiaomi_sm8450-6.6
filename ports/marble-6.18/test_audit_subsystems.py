#!/usr/bin/env python3
"""Unit tests for the Marble 6.18 module-output audit."""
from __future__ import annotations
import tempfile
import unittest
from pathlib import Path

import audit_subsystems as audit


class AuditSubsystemsTests(unittest.TestCase):
    def fixtures(self):
        manifests = {
            "vendor_boot": [],
            "vendor_dlkm": sorted(audit.EXPECTED_EXTERNAL),
        }
        outputs = sorted(audit.EXPECTED_EXTERNAL | audit.OPTIONAL_VARIANT_OUTPUTS)
        return manifests, outputs

    def test_only_manifested_marble_outputs_are_required(self):
        manifests, outputs = self.fixtures()
        required, optional = audit.validate_techpack_outputs(manifests, outputs)
        self.assertEqual(set(required), audit.EXPECTED_EXTERNAL)
        self.assertEqual(set(optional), audit.OPTIONAL_VARIANT_OUTPUTS)

    def test_unclassified_non_manifest_output_fails_closed(self):
        manifests, outputs = self.fixtures()
        outputs.append("unexpected-board-module.ko")
        with self.assertRaises(SystemExit):
            audit.validate_techpack_outputs(manifests, outputs)

    def test_expected_external_module_must_be_in_manifest(self):
        manifests, outputs = self.fixtures()
        manifests["vendor_dlkm"].remove("qca_cld3_qca6490.ko")
        with self.assertRaises(SystemExit):
            audit.validate_techpack_outputs(manifests, outputs)

    def test_every_installed_external_output_must_be_built(self):
        manifests, outputs = self.fixtures()
        required, _ = audit.validate_techpack_outputs(manifests, outputs)
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for name in required:
                (root / name).write_bytes(b"test")
            audit.check_built_outputs(root, required)
            (root / required[0]).unlink()
            with self.assertRaises(SystemExit):
                audit.check_built_outputs(root, required)


if __name__ == "__main__":
    unittest.main()
