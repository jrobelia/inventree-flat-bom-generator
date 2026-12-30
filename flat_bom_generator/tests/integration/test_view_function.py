"""Integration tests for FlatBOMView.get() on real database models.

The view is called directly, through as_view() so that DRF wraps the request and
checks permissions. Plugin URLs can be reached in tests too, after a setup these
tests do not need (TEST-PLAN.md, "API Endpoint Testing Strategy").

Other files own the view's other answers: warnings in test_warning_generation.py,
max_depth in test_query_parameters.py, refused requests in
test_error_scenarios.py and test_view_permissions.py.
"""

import json

from rest_framework.test import APIRequestFactory, force_authenticate
from InvenTree.unit_test import InvenTreeTestCase
from part.models import Part, PartCategory, BomItem
from stock.models import StockItem
from rest_framework import status
from plugin import registry

from flat_bom_generator.views import FlatBOMView


class FlatBOMViewIntegrationTests(InvenTreeTestCase):
    """The flat BOM report for one three-row BOM with stock."""
    
    @classmethod
    def setUpTestData(cls):
        """Create test data once for all tests.
        
        Activates the flat-bom-generator plugin for testing.
        
        BOM Structure:
            TLA-001 (Top Level Assembly)
            ├── IFP-001 (Subassembly) × 2
            │   ├── FAB-100 (Fabricated Part) × 4
            │   └── COML-100 (Commercial Part) × 2
            └── COML-200 (Commercial Part) × 10
        
        Leaf parts in flat BOM:
            - FAB-100: 8 (2 × 4)
            - COML-100: 4 (2 × 2)
            - COML-200: 10
        """
        super().setUpTestData()
        
        # Activate the flat-bom-generator plugin
        registry.set_plugin_state('flat-bom-generator', True)
        
        # Create test user for authentication (get_or_create handles --keepdb)
        from django.contrib.auth import get_user_model
        User = get_user_model()
        cls.user, created = User.objects.get_or_create(
            username='flatbom_testuser',
            defaults={
                'password': 'testpass',
                'email': 'flatbom_test@example.com'
            }
        )

        # Grant the 'bom' view permission FlatBOMView requires (role_required='bom')
        cls.user.groups.add(cls.group)
        cls.assignRole('bom.view')
        
        # Create categories
        cls.assemblies_cat = PartCategory.objects.create(
            name='Assemblies',
            description='Assembly parts'
        )
        cls.fab_cat = PartCategory.objects.create(
            name='Fab Parts',
            description='Fabricated parts'
        )
        cls.coml_cat = PartCategory.objects.create(
            name='Commercial Parts',
            description='Commercial off-the-shelf parts'
        )
        
        # Create parts
        cls.tla = Part.objects.create(
            name='Main Assembly',
            IPN='TLA-001',
            category=cls.assemblies_cat,
            description='Top level assembly for testing',
            active=True,
            assembly=True,
            is_template=False
        )
        
        cls.ifp = Part.objects.create(
            name='Subassembly',
            IPN='IFP-001',
            category=cls.assemblies_cat,
            description='Internal fab part subassembly',
            active=True,
            assembly=True,
            is_template=False
        )
        
        cls.fab = Part.objects.create(
            name='Bracket, Mounting',
            IPN='FAB-100',
            category=cls.fab_cat,
            description='Steel mounting bracket',
            active=True,
            purchaseable=True,
            is_template=False
        )
        
        cls.coml1 = Part.objects.create(
            name='Resistor, 10k',
            IPN='COML-100',
            category=cls.coml_cat,
            description='10k ohm resistor',
            active=True,
            purchaseable=True,
            is_template=False
        )
        
        cls.coml2 = Part.objects.create(
            name='Capacitor, 100uF',
            IPN='COML-200',
            category=cls.coml_cat,
            description='100 microfarad capacitor',
            active=True,
            purchaseable=True,
            is_template=False
        )
        
        # Create BOM relationships
        BomItem.objects.create(
            part=cls.tla,
            sub_part=cls.ifp,
            raw_amount='2',
            reference='U1, U2'
        )
        BomItem.objects.create(
            part=cls.tla,
            sub_part=cls.coml2,
            raw_amount='10',
            reference='C1-C10'
        )
        BomItem.objects.create(
            part=cls.ifp,
            sub_part=cls.fab,
            raw_amount='4',
            reference='BRK1-BRK4'
        )
        BomItem.objects.create(
            part=cls.ifp,
            sub_part=cls.coml1,
            raw_amount='2',
            reference='R1, R2'
        )
        
        # Create stock for shortfall calculations
        StockItem.objects.create(
            part=cls.fab,
            quantity=50,
            status=10  # OK status
        )
        StockItem.objects.create(
            part=cls.coml1,
            quantity=100,
            status=10
        )
        StockItem.objects.create(
            part=cls.coml2,
            quantity=5,  # Intentionally low for shortfall testing
            status=10
        )
    
    def setUp(self):
        """Set up API request factory for each test."""
        super().setUp()
        self.factory = APIRequestFactory()
        # Use as_view() to get the callable that properly wraps requests
        self.view = FlatBOMView.as_view()

    def _report(self):
        """Return the view's response data for the top level assembly."""
        request = self.factory.get(f'/fake-url/{self.tla.pk}/')
        force_authenticate(request, user=self.user)
        response = self.view(request, part_id=self.tla.pk)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        return response.data

    def _column(self, field):
        """Return {part pk: value} of one field, over exactly the expected rows."""
        bom_items = self._report()['bom_items']
        self.assertCountEqual(
            [item['part_id'] for item in bom_items],
            [self.fab.pk, self.coml1.pk, self.coml2.pk],
        )
        return {item['part_id']: item[field] for item in bom_items}

    def test_response_has_exactly_the_documented_keys(self):
        """The one test of the response's top-level keys."""
        data = self._report()

        self.assertEqual(
            set(data),
            {
                'part_id', 'part_name', 'ipn',
                'total_unique_parts', 'total_ifps_processed', 'max_depth_reached',
                'bom_items', 'metadata',
            },
        )
        self.assertEqual(data['metadata'], {'warnings': []})

    def test_rows_are_the_leaf_parts_with_multiplied_quantities(self):
        """One row per leaf part, none for the assemblies above them."""
        self.assertEqual(
            self._column('total_qty'),
            {
                self.fab.pk: 8.0,  # 2 subassemblies x 4
                self.coml1.pk: 4.0,  # 2 subassemblies x 2
                self.coml2.pk: 10.0,  # directly in the top level assembly
            },
        )

    def test_stock_columns_match_the_database(self):
        """Nothing is on order or allocated, so all stock is available."""
        stock = {self.fab.pk: 50.0, self.coml1.pk: 100.0, self.coml2.pk: 5.0}
        nothing = dict.fromkeys(stock, 0.0)

        self.assertEqual(self._column('in_stock'), stock)
        self.assertEqual(self._column('available'), stock)
        self.assertEqual(self._column('on_order'), nothing)
        self.assertEqual(self._column('allocated'), nothing)

    def test_statistics_describe_the_bom(self):
        """The header names the part and counts what was traversed."""
        data = self._report()

        self.assertEqual(data['part_id'], self.tla.pk)
        self.assertEqual(data['part_name'], self.tla.name)
        self.assertEqual(data['ipn'], self.tla.IPN)
        self.assertEqual(data['total_unique_parts'], 3)
        self.assertEqual(data['max_depth_reached'], 2)
        # The subassembly has no internal supplier, so it is not an Internal Fab part
        self.assertEqual(data['total_ifps_processed'], 0)

    def test_part_type_is_other_without_category_settings(self):
        """No category is configured in the plugin settings here."""
        self.assertEqual(set(self._column('part_type').values()), {'Other'})

    def test_image_fields_are_null_without_an_image(self):
        """None of these parts has an image."""
        self.assertEqual(set(self._column('image').values()), {None})
        self.assertEqual(set(self._column('thumbnail').values()), {None})

    def test_link_is_the_part_detail_page(self):
        """Each row links to its own part."""
        for part_id, link in self._column('link').items():
            self.assertRegex(link, rf'/part/{part_id}/?$')

    def test_view_requires_a_part_id(self):
        """The URL pattern always supplies part_id; a call without it is a bug."""
        request = self.factory.get('/fake-url/')
        force_authenticate(request, user=self.user)

        with self.assertRaisesRegex(TypeError, 'part_id'):
            self.view(request)

    def test_bom_items_include_net_stock_and_quantity_to_order(self):
        """API rows carry the upstream shortage fields, equal to Part's own properties.

        Ticket #15: net_stock and quantity_to_order are pass-through of the
        upstream Part properties (part/models.py:1575 / :1546 at 1.6.3) -
        never recomputed by the plugin.
        """
        parts = [
            Part.objects.get(pk=p.pk) for p in (self.fab, self.coml1, self.coml2)
        ]
        self.assertEqual(
            self._column('net_stock'), {p.pk: float(p.net_stock) for p in parts}
        )
        self.assertEqual(
            self._column('quantity_to_order'),
            {p.pk: float(p.quantity_to_order) for p in parts},
        )

    def test_shortage_fields_reflect_orders_and_demand(self):
        """Discriminating seeds prove the fields are not echoes of existing columns.

        - coml2: 5 in stock + 25 on an open PO line -> net_stock 30
          (in_stock alone would report 5)
        - coml1: 100 in stock + open sales-order line demanding 150 ->
          quantity_to_order 50 (upstream formula floors at 0)
        """
        from company.models import Company, SupplierPart
        from order.models import (
            PurchaseOrder,
            PurchaseOrderLineItem,
            SalesOrder,
            SalesOrderLineItem,
        )

        supplier = Company.objects.create(
            name='Shortage Seed Supplier', is_supplier=True
        )
        supplier_part = SupplierPart.objects.create(
            part=self.coml2, supplier=supplier, SKU='COML200-S'
        )
        po = PurchaseOrder.objects.create(
            supplier=supplier, description='restock PO'
        )
        PurchaseOrderLineItem.objects.create(
            part=supplier_part, order=po, quantity=25
        )

        self.coml1.salable = True
        self.coml1.save()
        customer = Company.objects.create(
            name='Shortage Seed Customer', is_customer=True
        )
        so = SalesOrder.objects.create(
            reference='SO-SHORTAGE-1', customer=customer
        )
        SalesOrderLineItem.objects.create(
            order=so, part=self.coml1, quantity=150
        )

        request = self.factory.get(f'/api/plugin/flat-bom-generator/flat-bom/{self.tla.pk}/')
        force_authenticate(request, user=self.user)
        response = self.view(request, part_id=self.tla.pk)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        items_by_id = {item['part_id']: item for item in response.data['bom_items']}

        coml2_item = items_by_id[self.coml2.pk]
        self.assertEqual(coml2_item['on_order'], 25)
        self.assertEqual(coml2_item['net_stock'], 30.0)  # 5 - 0 + 25
        self.assertEqual(
            coml2_item['net_stock'],
            coml2_item['in_stock'] - coml2_item['allocated'] + coml2_item['on_order'],
        )

        coml1_item = items_by_id[self.coml1.pk]
        self.assertEqual(coml1_item['quantity_to_order'], 50.0)  # 150 - max(100, 0) - 0 - 0

    def test_maximum_stock_fields_are_null_without_a_ceiling(self):
        """Upstream stores 0 for 'no maximum'; the row says null, not 0 (ticket #26)."""
        self.assertEqual(set(self._column('maximum_stock').values()), {None})
        self.assertEqual(set(self._column('exceeds_max_stock').values()), {None})

    def test_exceeds_max_stock_flag_tracks_ceiling(self):
        """The flag is net_stock + quantity_to_order > maximum_stock (ticket #26).

        - coml2: 5 in stock, no orders -> net 5 + 0 to-order vs ceiling 4 -> over
        - coml1: 100 in stock -> net 100 vs ceiling 150 -> under
        - fab: no ceiling -> null flag (never false-positive)
        """
        self.coml2.maximum_stock = 4
        self.coml2.save()
        self.coml1.maximum_stock = 150
        self.coml1.save()

        request = self.factory.get(f'/api/plugin/flat-bom-generator/flat-bom/{self.tla.pk}/')
        force_authenticate(request, user=self.user)
        response = self.view(request, part_id=self.tla.pk)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        items_by_id = {item['part_id']: item for item in response.data['bom_items']}

        over = items_by_id[self.coml2.pk]
        self.assertEqual(over['maximum_stock'], 4.0)
        self.assertTrue(over['exceeds_max_stock'])
        # net_stock + quantity_to_order (5 + 0) vs the ceiling
        self.assertGreater(
            over['net_stock'] + over['quantity_to_order'],
            over['maximum_stock'],
        )

        under = items_by_id[self.coml1.pk]
        self.assertEqual(under['maximum_stock'], 150.0)
        self.assertFalse(under['exceeds_max_stock'])

        unset = items_by_id[self.fab.pk]
        self.assertIsNone(unset['maximum_stock'])
        self.assertIsNone(unset['exceeds_max_stock'])

    def test_response_is_json_serializable(self):
        """Response data should be JSON serializable (no Django model objects)."""
        json.dumps(self._report())
