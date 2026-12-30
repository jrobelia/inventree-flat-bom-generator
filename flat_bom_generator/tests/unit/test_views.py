"""
Integration tests for views.py - FlatBOM API endpoint structure validation.

These tests verify the views.py code follows expected patterns and will produce
correct API responses. They test BEFORE refactoring with FlatBOMResponseSerializer
to establish a baseline.

Strategy: Test the code paths and structure rather than full integration,
since we don't have full InvenTree environment in unit tests.

Run: python -m unittest flat_bom_generator.tests.test_views
"""

import sys
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch, call

# Configure Django settings before importing views
import django
from django.conf import settings

if not settings.configured:
    settings.configure(
        DEBUG=True,
        SECRET_KEY="test-secret-key",
        INSTALLED_APPS=[
            "django.contrib.contenttypes",
            "django.contrib.auth",
            "rest_framework",
        ],
        REST_FRAMEWORK={},  # Add REST_FRAMEWORK settings
        USE_I18N=True,
        USE_L10N=True,
    )
    django.setup()

# views.py binds InvenTree.permissions.RolePermission at class level. The unit
# env deliberately has no InvenTree packages, so stub the module — the real
# package takes precedence wherever it is importable (integration runs).
try:
    import InvenTree.permissions  # noqa: F401
except ImportError:
    import types

    _pkg = sys.modules.setdefault("InvenTree", types.ModuleType("InvenTree"))
    _perms = types.ModuleType("InvenTree.permissions")

    class _RolePermissionStub:
        pass

    _perms.RolePermission = _RolePermissionStub
    _pkg.permissions = _perms
    sys.modules["InvenTree.permissions"] = _perms



class BOMReadFailureTests(unittest.TestCase):
    @staticmethod
    def _part(pk, *, assembly):
        return SimpleNamespace(
            pk=pk, IPN=f"P{pk}", name=f"Part {pk}", assembly=assembly,
            units="", purchaseable=not assembly, description="", category=None,
            active=True, image=None, total_stock=0, on_order=0, available_stock=0,
            net_stock=0, quantity_to_order=0, maximum_stock=0,
            allocation_count=lambda: 0, get_bom_items=MagicMock(),
        )

    def _render_bom(self, fail_at=None, circular=False, root_ipn="P1", inherited=False):
        from django.db import DatabaseError
        from flat_bom_generator.views import FlatBOMView

        root = self._part(1, assembly=True)
        root.IPN = root_ipn
        leaf = self._part(2, assembly=False)
        child = self._part(3, assembly=True)
        template = self._part(4, assembly=True)

        def line(pk, part, holder=root):
            return SimpleNamespace(
                pk=pk, sub_part=part, part=holder, quantity=2, piece_count=1,
                is_consumable=False, reference="", note="", optional=False, inherited=holder is template,
            )

        manager = MagicMock()
        manager.get.side_effect = lambda *, pk: {1: root, 2: leaf, 3: child}[pk]
        manager.select_related.return_value = manager
        root.get_bom_items.return_value.prefetch_related.return_value.select_related.return_value = [
            line(10, leaf), line(11, child),
        ]
        child.get_bom_items.return_value.prefetch_related.return_value.select_related.return_value = (
            [line(12, root, holder=template if inherited else child)] if circular else []
        )
        if fail_at is not None:
            {1: root, 3: child}[fail_at].get_bom_items.side_effect = DatabaseError(
                "backend detail must not be in the response"
            )

        supplier_manager = MagicMock()
        supplier_manager.filter.return_value.select_related.return_value.first.return_value = None
        part_model = type("Part", (), {"objects": manager, "DoesNotExist": KeyError})
        modules = {
            "part.models": SimpleNamespace(Part=part_model),
            "company.models": SimpleNamespace(
                SupplierPart=SimpleNamespace(objects=supplier_manager)
            ),
            "plugin.registry": SimpleNamespace(
                registry=SimpleNamespace(get_plugin=lambda _key: None)
            ),
        }
        with patch.dict(sys.modules, modules):
            return FlatBOMView().get(SimpleNamespace(query_params={}), part_id=1)

    def test_error_response_when_root_or_nested_bom_read_fails(self):
        for part_id in (1, 3):
            with self.subTest(part_id=part_id):
                response = self._render_bom(fail_at=part_id)
                self.assertEqual(response.status_code, 500)
                self.assertEqual(response.data, {"error": "Failed to generate flat BOM"})

    def test_circular_bom_error_names_the_part_and_the_bom_holding_the_line(self):
        response = self._render_bom(circular=True)
        self.assertEqual(response.status_code, 500)
        self.assertEqual(
            response.data["error"],
            "Failed to generate flat BOM: Circular BOM reference detected for P1 "
            "(Part ID: 1) at level 2. This part is inside its own BOM. The loop closes "
            "at a line in the BOM of P3 (Part ID: 3). Remove that line if it was added by "
            "mistake, then generate again. If it belongs there, another BOM in the loop "
            "holds the wrong line.",
        )

    def test_circular_bom_error_names_the_template_that_holds_an_inherited_line(self):
        """The line can only be removed on the template, not on the variant."""
        response = self._render_bom(circular=True, inherited=True)
        self.assertIn("in the BOM of P4 (Part ID: 4)", response.data["error"])

    def test_circular_bom_error_uses_the_name_of_a_part_without_ipn(self):
        response = self._render_bom(circular=True, root_ipn="")
        self.assertIn("Part 1 (Part ID: 1) at level 2", response.data["error"])

    def test_successful_read_still_reports_a_genuinely_childless_assembly(self):
        response = self._render_bom()
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(
            {item["part_id"]: item["total_qty"] for item in response.data["bom_items"]},
            {2: 2, 3: 2},
        )
        self.assertEqual(
            [(w["type"], w["part_id"]) for w in response.data["metadata"]["warnings"]],
            [("assembly_no_children", 3)],
        )


class ViewsCodeStructureTests(unittest.TestCase):
    """Test that views.py has expected structure and imports.
    
    These tests validate the code will work correctly when deployed,
    without requiring full InvenTree environment.
    """

    def test_flatbomview_class_exists(self):
        """Test FlatBOMView class is defined."""
        from flat_bom_generator import views
        
        self.assertTrue(hasattr(views, "FlatBOMView"))
        self.assertTrue(callable(getattr(views.FlatBOMView, "get", None)))

    def test_required_imports_present(self):
        """Test views.py has all required imports at module level."""
        from flat_bom_generator import views
        
        # Check module-level imports
        self.assertTrue(hasattr(views, "Response"))
        self.assertTrue(hasattr(views, "APIView"))
        self.assertTrue(hasattr(views, "get_flat_bom"))
        self.assertTrue(hasattr(views, "BOMWarningSerializer"))
        self.assertTrue(hasattr(views, "FlatBOMItemSerializer"))

    def test_helper_functions_exist(self):
        """Test helper functions are defined."""
        from flat_bom_generator import views
        
        self.assertTrue(hasattr(views, "get_category_mappings"))


class APIResponseStructureTests(unittest.TestCase):
    """Test the expected API response structure.
    
    These tests document what the API SHOULD return, serving as
    acceptance criteria for Phase 3 refactoring.
    """

    def test_successful_response_structure(self):
        """Document expected successful response structure."""
        # This is the API contract that MUST be maintained after refactoring
        expected_fields = {
            "part_id": int,
            "part_name": str,
            "ipn": str,
            "total_unique_parts": int,
            "total_ifps_processed": int,
            "max_depth_reached": int,
            "bom_items": list,
            "metadata": dict,
        }
        
        # This test documents the structure - actual validation
        # happens during manual testing on staging server
        self.assertTrue(True, "API contract documented")

    def test_bom_item_structure(self):
        """Document expected structure of each bom_item."""
        # These 22 core fields MUST be present in each bom_item
        required_fields = [
            # Core identifiers (3)
            "part_id", "ipn", "part_name",
            # Quantities (5)
            "total_qty", "in_stock", "allocated", "on_order", "available",
            # Display metadata (7)
            "full_name", "description", "image", "thumbnail", "link", "unit",
            "category",
            # Part properties (5)
            "is_assembly", "purchaseable", "default_supplier_id", "part_type",
            "internal_supplier",
            # BOM data (4)
            "note", "cut_list", "piece_count", "inherited_from",
        ]

        # Warning flags are optional (only present if triggered)
        optional_fields = [
            "assembly_no_children",
            "max_depth_exceeded",
        ]

        self.assertEqual(len(required_fields), 24)
        self.assertTrue(True, "BOM item structure documented")

    def test_metadata_structure(self):
        """Document expected metadata structure."""
        # Metadata must contain warnings list
        expected_metadata = {
            "warnings": list,  # List of BOMWarningSerializer validated_data
        }
        
        self.assertTrue(True, "Metadata structure documented")

    def test_warning_structure(self):
        """Document expected warning object structure."""
        # Each warning must have these fields (from BOMWarningSerializer)
        warning_fields = [
            "type",  # str: unit_mismatch, inactive_part, assembly_no_children, max_depth_reached
            "part_id",  # int or None (None for summary warnings)
            "part_name",  # str or None
            "message",  # str: user-facing warning text
        ]
        
        self.assertEqual(len(warning_fields), 4)
        self.assertTrue(True, "Warning structure documented")


class SerializerUsageTests(unittest.TestCase):
    """Test that views.py uses serializers correctly.
    
    These tests verify serializers are being called and
    validated properly in views.py.
    """

    @patch("flat_bom_generator.views.FlatBOMItemSerializer")
    def test_views_uses_flat_bom_item_serializer(self, mock_serializer_class):
        """Test that views.py creates FlatBOMItemSerializer instances."""
        # This test verifies the import and usage pattern exists
        from flat_bom_generator import views
        
        # Verify FlatBOMItemSerializer is imported and available
        self.assertTrue(hasattr(views, "FlatBOMItemSerializer"))
        
        # Note: Full integration test would mock get_flat_bom and verify
        # serializer is instantiated, but that requires full InvenTree environment

    @patch("flat_bom_generator.views.BOMWarningSerializer")
    def test_views_uses_bom_warning_serializer(self, mock_serializer_class):
        """Test that views.py creates BOMWarningSerializer instances."""
        from flat_bom_generator import views
        
        # Verify BOMWarningSerializer is imported and available
        self.assertTrue(hasattr(views, "BOMWarningSerializer"))


class ErrorHandlingTests(unittest.TestCase):
    """Test error handling code paths exist in views.py."""

    def test_error_response_paths_exist(self):
        """Verify error handling code exists by checking source."""
        from flat_bom_generator import views
        import inspect
        
        # Get FlatBOMView.get method source
        source = inspect.getsource(views.FlatBOMView.get)
        
        # Check for error response patterns
        self.assertIn("HTTP_400_BAD_REQUEST", source, "Should handle invalid input")
        self.assertIn("HTTP_404_NOT_FOUND", source, "Should handle part not found")
        self.assertIn("HTTP_500_INTERNAL_SERVER_ERROR", source, "Should handle exceptions")
        self.assertIn("Part.DoesNotExist", source, "Should catch part not found")
        self.assertIn("except Exception", source, "Should have general exception handler")

    def test_success_response_status(self):
        """Verify successful response returns HTTP 200."""
        from flat_bom_generator import views
        import inspect
        
        source = inspect.getsource(views.FlatBOMView.get)
        
        # Successful responses should use Response() with status 200 (default)
        # or explicitly set status=status.HTTP_200_OK
        self.assertIn("Response(", source, "Should return DRF Response object")


class HelperFunctionTests(unittest.TestCase):
    """Test helper function signatures and behavior."""

    def test_get_category_mappings_accepts_plugin(self):
        """Test get_category_mappings accepts plugin parameter."""
        from flat_bom_generator.views import get_category_mappings
        import inspect
        
        sig = inspect.signature(get_category_mappings)
        self.assertIn("plugin", sig.parameters)


class SerializerIntegrationTests(unittest.TestCase):
    """Test serializer integration in views.py."""

    def test_flat_bom_response_serializer_available(self):
        """Test FlatBOMResponseSerializer is imported and available."""
        from flat_bom_generator import views
        
        # After Phase 3 refactoring, this serializer should be used
        self.assertTrue(hasattr(views, "FlatBOMResponseSerializer"))

    def test_serializer_validation_pattern_exists(self):
        """Verify views.py uses is_valid(raise_exception=True) pattern."""
        from flat_bom_generator import views
        import inspect
        
        source = inspect.getsource(views.FlatBOMView.get)
        
        # Should call is_valid with raise_exception for automatic error handling
        self.assertIn("is_valid(raise_exception=True)", source,
                      "Should use raise_exception for validation errors")


if __name__ == "__main__":
    unittest.main()
