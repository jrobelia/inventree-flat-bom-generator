"""
Integration tests for error scenarios in FlatBOMGenerator.

The view's answers when the part or a query parameter is wrong.
"""

from InvenTree.unit_test import InvenTreeTestCase
from part.models import Part
from rest_framework import status
from rest_framework.request import Request
from rest_framework.test import APIRequestFactory

from flat_bom_generator.views import FlatBOMView


class DatabaseExceptionTests(InvenTreeTestCase):
    """Test error handling for database exceptions."""

    def setUp(self):
        """Set up test data."""
        super().setUp()
        self.factory = APIRequestFactory()
        self.view = FlatBOMView()

    def test_part_does_not_exist(self):
        """Test response when part_id doesn't exist in database."""
        # Part ID 999999 should not exist
        django_request = self.factory.get("/fake-url/999999/")
        django_request.user = self.user
        request = Request(django_request)
        self.view.request = request

        response = self.view.get(request, part_id=999999)

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(response.data["error"], "Part not found")

    def test_part_is_not_assembly(self):
        """Test response when part exists but is not an assembly."""
        # Create a non-assembly part
        part = Part.objects.create(
            name="Non-Assembly Part",
            description="Test part",
            assembly=False,  # Not an assembly
            active=True,
        )

        django_request = self.factory.get(f"/fake-url/{part.pk}/")
        django_request.user = self.user
        request = Request(django_request)
        self.view.request = request

        response = self.view.get(request, part_id=part.pk)

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["error"], "Part is not an assembly")



class InvalidQueryParameterTests(InvenTreeTestCase):
    """Test error handling for invalid query parameters."""

    def setUp(self):
        """Set up test data."""
        super().setUp()
        self.factory = APIRequestFactory()
        self.view = FlatBOMView()

        # Create a test assembly
        self.assembly = Part.objects.create(
            name="Test Assembly", description="Test assembly", assembly=True, active=True
        )

    def test_non_integer_max_depth(self):
        """Test that non-integer max_depth returns 400 error."""
        django_request = self.factory.get(f"/fake-url/{self.assembly.pk}/?max_depth=invalid")
        django_request.user = self.user
        request = Request(django_request)
        self.view.request = request

        response = self.view.get(request, part_id=self.assembly.pk)

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["error"], "Invalid max_depth parameter")

    def test_float_max_depth(self):
        """Test that float max_depth returns 400 error."""
        django_request = self.factory.get(f"/fake-url/{self.assembly.pk}/?max_depth=3.5")
        django_request.user = self.user
        request = Request(django_request)
        self.view.request = request

        response = self.view.get(request, part_id=self.assembly.pk)

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["error"], "Invalid max_depth parameter")
