"""A BOM read failure must reach the caller as an error, never as a smaller BOM.

Issue #55: get_bom_items() caught every exception and returned an empty list, so
a sub-assembly whose read failed looked childless: its demand vanished from the
totals and it was flagged with a false "assembly has no BOM items" warning.
get_flat_bom() did the same at the top level, so the view's own error handling
(HTTP 500 with a message) never fired for traversal errors.

These tests are pure Python: the upstream InvenTree modules are faked, so they
run without a Django app.
"""

import sys
import types
import unittest
from unittest.mock import MagicMock, patch


def _raise_on_read(pk):
    """A part whose BOM lines cannot be read."""

    part = MagicMock(pk=pk, IPN="UNREADABLE", name="Unreadable assembly", units="")
    part.get_bom_items.side_effect = RuntimeError("database is gone")
    return part


def _fake_modules(part):
    """Stand-ins for the upstream ``part.models`` and ``company.models`` modules."""

    part_models = types.ModuleType("part.models")
    manager = MagicMock()
    manager.select_related.return_value.get.return_value = part
    part_models.Part = types.SimpleNamespace(objects=manager)

    company_models = types.ModuleType("company.models")
    company_models.SupplierPart = MagicMock()

    return {"part.models": part_models, "company.models": company_models}


class BomReadFailureTests(unittest.TestCase):
    def test_get_bom_items_lets_a_read_failure_raise(self):
        """get_bom_items must not convert a failure into an empty list."""
        from flat_bom_generator import bom_traversal

        part = _raise_on_read(9001)
        with patch.dict(sys.modules, _fake_modules(part)):
            with self.assertRaises(RuntimeError):
                bom_traversal.get_bom_items(part)

    def test_traverse_bom_stops_instead_of_flagging_no_children(self):
        """A failed read aborts the traversal; it never becomes a childless node."""
        from flat_bom_generator import bom_traversal

        part = _raise_on_read(9001)
        with patch.dict(sys.modules, _fake_modules(part)):
            with patch.object(
                bom_traversal, "get_bom_items", side_effect=RuntimeError("read failed")
            ):
                with self.assertRaises(RuntimeError):
                    bom_traversal.traverse_bom(part, imp_counter={"count": 0})

    def test_get_flat_bom_propagates_a_traversal_failure(self):
        """get_flat_bom must raise, so the view can answer 500 with a message."""
        from flat_bom_generator import bom_traversal

        part = MagicMock(pk=9002, IPN="TOP", units="")
        with patch.dict(sys.modules, _fake_modules(part)):
            with patch.object(
                bom_traversal, "traverse_bom", side_effect=RuntimeError("read failed")
            ):
                with self.assertRaises(RuntimeError):
                    bom_traversal.get_flat_bom(9002)

    def test_get_flat_bom_returns_three_values(self):
        """The always-empty warnings element is gone from the result tuple."""
        from flat_bom_generator import bom_traversal

        part = MagicMock(pk=9003, IPN="TOP", units="")
        with patch.dict(sys.modules, _fake_modules(part)):
            with patch.object(bom_traversal, "traverse_bom", return_value={"part_id": 9003}):
                with patch.object(bom_traversal, "get_leaf_parts_only", return_value=[]):
                    with patch.object(bom_traversal, "deduplicate_and_sum", return_value=[]):
                        result = bom_traversal.get_flat_bom(9003)

        self.assertIsInstance(result, tuple)
        self.assertEqual(len(result), 3)
        flat_bom, ifp_count, max_depth = result
        self.assertEqual(flat_bom, [])
        self.assertEqual(ifp_count, 0)
        self.assertEqual(max_depth, 0)


if __name__ == "__main__":
    unittest.main()
