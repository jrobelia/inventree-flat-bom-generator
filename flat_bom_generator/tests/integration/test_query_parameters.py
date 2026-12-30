"""Integration tests for the max_depth query parameter of FlatBOMView.

Each test asserts what the parameter does to the rows, to the depth reached or
to the warnings, on the multi-level BOMs in complex_bom.yaml. Values that are
not whole numbers are refused; test_error_scenarios.py covers those.
"""

import os

from django.core.management import call_command
from InvenTree.unit_test import InvenTreeTestCase
from part.models import BomItem
from rest_framework.test import APIRequestFactory, force_authenticate

from flat_bom_generator.views import FlatBOMView

# complex_bom.yaml: a chain of single-child assemblies, SYSTEM at level 0,
# then one part per level (pk = SYSTEM + level) down to the resistor.
SYSTEM = 9050
RESISTOR = 9056
RESISTOR_LEVEL = RESISTOR - SYSTEM

# complex_bom.yaml: an assembly holding two subassemblies. setUpTestData adds
# the resistor beside them, a row that no depth limit cuts off.
MAIN_ASSEMBLY = 9001
SUBASSEMBLIES = [9002, 9003]


class MaxDepthQueryParameterTests(InvenTreeTestCase):
    """What max_depth does to the flat BOM, seen through the view."""

    @classmethod
    def setUpTestData(cls):
        """Load the BOM fixture and grant the role FlatBOMView requires."""
        super().setUpTestData()

        fixture_path = os.path.join(
            os.path.dirname(os.path.dirname(__file__)), 'fixtures', 'complex_bom.yaml'
        )
        call_command('loaddata', fixture_path, verbosity=0)
        BomItem.objects.create(
            part_id=MAIN_ASSEMBLY, sub_part_id=RESISTOR, raw_amount='1'
        )

        cls.user.groups.add(cls.group)
        cls.assignRole('bom.view')

    def _flat_bom(self, part_id, **query_params):
        """Return the view's response data for a part."""
        request = APIRequestFactory().get(f'/fake-url/{part_id}/', query_params)
        force_authenticate(request, user=self.user)
        response = FlatBOMView.as_view()(request, part_id=part_id)
        self.assertEqual(response.status_code, 200)
        return response.data

    @staticmethod
    def _part_ids(data):
        return [item['part_id'] for item in data['bom_items']]

    def test_no_max_depth_reaches_every_level(self):
        """Without the parameter the whole BOM is expanded."""
        data = self._flat_bom(SYSTEM)

        self.assertEqual(self._part_ids(data), [RESISTOR])
        self.assertEqual(data['max_depth_reached'], RESISTOR_LEVEL)
        self.assertEqual(data['metadata']['warnings'], [])

    def test_max_depth_zero_means_no_limit(self):
        """max_depth=0 returns the same report as no limit."""
        self.assertEqual(
            self._flat_bom(SYSTEM, max_depth=0), self._flat_bom(SYSTEM)
        )

    def test_max_depth_at_or_beyond_the_deepest_level_changes_nothing(self):
        """A limit the BOM never exceeds returns the same report as no limit."""
        unlimited = self._flat_bom(SYSTEM)

        for max_depth in (RESISTOR_LEVEL, RESISTOR_LEVEL + 1, 1000):
            with self.subTest(max_depth=max_depth):
                self.assertEqual(
                    self._flat_bom(SYSTEM, max_depth=max_depth), unlimited
                )

    def test_max_depth_stops_at_that_level(self):
        """The assembly at the limit becomes the row, in place of what is below it."""
        for max_depth in range(1, RESISTOR_LEVEL):
            with self.subTest(max_depth=max_depth):
                data = self._flat_bom(SYSTEM, max_depth=max_depth)

                self.assertEqual(self._part_ids(data), [SYSTEM + max_depth])
                self.assertEqual(data['max_depth_reached'], max_depth)

    def test_negative_max_depth_expands_nothing(self):
        """A negative limit stops at the part itself, which becomes the only row.

        This records what the API does today, not a decision: the panel's field
        starts at 0 and never sends one.
        """
        data = self._flat_bom(SYSTEM, max_depth=-1)

        self.assertEqual(self._part_ids(data), [SYSTEM])
        self.assertEqual(data['max_depth_reached'], 0)

    def test_assembly_cut_off_by_the_limit_is_not_called_empty(self):
        """It is marked max_depth_exceeded, never assembly_no_children."""
        data = self._flat_bom(MAIN_ASSEMBLY, max_depth=1)

        self.assertEqual(
            {i['part_id']: i['max_depth_exceeded'] for i in data['bom_items']},
            {**dict.fromkeys(SUBASSEMBLIES, True), RESISTOR: False},
        )
        for item in data['bom_items']:
            self.assertFalse(item['assembly_no_children'], item['ipn'])

    def test_one_warning_counts_the_assemblies_cut_off(self):
        """One summary warning covers every assembly the limit cut off."""
        for part_id, cut_off in ((SYSTEM, 1), (MAIN_ASSEMBLY, len(SUBASSEMBLIES))):
            with self.subTest(cut_off=cut_off):
                warnings = self._flat_bom(part_id, max_depth=1)['metadata']['warnings']

                self.assertEqual(
                    [w['type'] for w in warnings], ['max_depth_reached']
                )
                self.assertIsNone(warnings[0]['part_id'])
                # The view writes "1 assemblies" (#74 leaves its wording alone),
                # so accept the singular too.
                self.assertRegex(
                    warnings[0]['message'],
                    rf'stopped at depth 1\. {cut_off} assembl(y|ies) not fully expanded',
                )
