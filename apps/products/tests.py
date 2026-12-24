from decimal import Decimal

from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from common.exceptions import ServiceException
from products.models import Product
from products.services import CreateProductService


User = get_user_model()


class ProductModelTests(APITestCase):
    def setUp(self):
        self.merchant = User.objects.create_user(
            email="merchant@example.com",
            username="merchant",
            password="StrongPass123!",
            role=User.Role.MERCHANT,
        )

    def test_product_availability_properties(self):
        active = Product.objects.create(
            merchant=self.merchant,
            name="Active Phone",
            slug="active-phone",
            price=Decimal("499.99"),
            stock=5,
            status=Product.Status.ACTIVE,
        )
        inactive = Product.objects.create(
            merchant=self.merchant,
            name="Inactive Phone",
            slug="inactive-phone",
            price=Decimal("399.99"),
            stock=5,
            status=Product.Status.INACTIVE,
        )
        out_of_stock = Product.objects.create(
            merchant=self.merchant,
            name="Out of Stock",
            slug="out-of-stock",
            price=Decimal("299.99"),
            stock=0,
            status=Product.Status.ACTIVE,
        )

        self.assertTrue(active.is_active)
        self.assertTrue(active.is_in_stock)
        self.assertTrue(active.is_available)
        self.assertFalse(inactive.is_available)
        self.assertFalse(out_of_stock.is_in_stock)
        self.assertFalse(out_of_stock.is_available)
        self.assertEqual(str(active), "Active Phone — merchant@example.com")


class CreateProductServiceTests(APITestCase):
    def setUp(self):
        self.merchant = User.objects.create_user(
            email="merchant@example.com",
            username="merchant",
            password="StrongPass123!",
            role=User.Role.MERCHANT,
        )

    def test_create_product_generates_slug_and_sets_owner(self):
        product = CreateProductService.run(
            merchant=self.merchant,
            name="iPhone 15",
            price=Decimal("999.99"),
            description="A smartphone",
            stock=10,
        )

        self.assertEqual(product.name, "iPhone 15")
        self.assertEqual(product.slug, "iphone-15")
        self.assertEqual(product.merchant, self.merchant)
        self.assertEqual(product.status, Product.Status.ACTIVE)

    def test_duplicate_name_generates_unique_slug(self):
        CreateProductService.run(
            merchant=self.merchant,
            name="iPhone 15",
            price=Decimal("999.99"),
        )
        product = CreateProductService.run(
            merchant=self.merchant,
            name="iPhone 15",
            price=Decimal("899.99"),
        )

        self.assertEqual(product.slug, "iphone-15-1")

    def test_negative_stock_is_rejected(self):
        with self.assertRaises(ServiceException) as context:
            CreateProductService.run(
                merchant=self.merchant,
                name="Negative Stock",
                price=Decimal("100.00"),
                stock=-1,
            )

        self.assertIn("Stock cannot be negative", str(context.exception))
        self.assertFalse(Product.objects.filter(name="Negative Stock").exists())

    def test_negative_price_is_rejected(self):
        with self.assertRaises(ServiceException) as context:
            CreateProductService.run(
                merchant=self.merchant,
                name="Negative Price",
                price=Decimal("-1.00"),
            )

        self.assertIn("Price cannot be negative", str(context.exception))
        self.assertFalse(Product.objects.filter(name="Negative Price").exists())


class ProductAPITests(APITestCase):
    def setUp(self):
        self.merchant = User.objects.create_user(
            email="merchant@example.com",
            username="merchant",
            password="StrongPass123!",
            role=User.Role.MERCHANT,
        )
        self.other_merchant = User.objects.create_user(
            email="other@example.com",
            username="other-merchant",
            password="StrongPass123!",
            role=User.Role.MERCHANT,
        )
        self.admin = User.objects.create_user(
            email="admin@example.com",
            username="admin",
            password="StrongPass123!",
            role=User.Role.ADMIN,
        )

        self.active_product = Product.objects.create(
            merchant=self.merchant,
            name="Active Laptop",
            slug="active-laptop",
            description="Fast laptop",
            price=Decimal("1200.00"),
            stock=8,
            status=Product.Status.ACTIVE,
        )
        self.inactive_product = Product.objects.create(
            merchant=self.merchant,
            name="Inactive Laptop",
            slug="inactive-laptop",
            description="Old laptop",
            price=Decimal("800.00"),
            stock=3,
            status=Product.Status.INACTIVE,
        )
        self.other_product = Product.objects.create(
            merchant=self.other_merchant,
            name="Tablet",
            slug="tablet",
            description="Android tablet",
            price=Decimal("500.00"),
            stock=4,
            status=Product.Status.ACTIVE,
        )

    def test_public_user_can_list_active_products(self):
        response = self.client.get(reverse("list-products"))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        names = [product["name"] for product in response.data]
        self.assertIn("Active Laptop", names)
        self.assertIn("Tablet", names)
        self.assertNotIn("Inactive Laptop", names)

    def test_public_user_can_get_active_product_detail(self):
        response = self.client.get(
            reverse("product-detail", kwargs={"product_id": self.active_product.id})
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["name"], "Active Laptop")

    def test_public_user_cannot_create_product(self):
        response = self.client.post(
            reverse("create-product"),
            {
                "name": "Unauthorized Product",
                "price": "100.00",
                "stock": 5,
            },
            format="json",
        )

        self.assertIn(
            response.status_code,
            (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN),
        )
        self.assertFalse(
            Product.objects.filter(name="Unauthorized Product").exists()
        )

    def test_merchant_can_create_product(self):
        self.client.force_authenticate(self.merchant)

        response = self.client.post(
            reverse("create-product"),
            {
                "name": "Wireless Mouse",
                "price": "25.50",
                "description": "Bluetooth mouse",
                "stock": 20,
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        product = Product.objects.get(name="Wireless Mouse")
        self.assertEqual(product.merchant, self.merchant)
        self.assertEqual(product.slug, "wireless-mouse")

    def test_regular_user_cannot_create_product(self):
        regular_user = User.objects.create_user(
            email="regular@example.com",
            username="regular",
            password="StrongPass123!",
        )
        self.client.force_authenticate(regular_user)

        response = self.client.post(
            reverse("create-product"),
            {
                "name": "Regular User Product",
                "price": "50.00",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_merchant_only_lists_own_products(self):
        self.client.force_authenticate(self.merchant)

        response = self.client.get(reverse("list-products"))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        names = [product["name"] for product in response.data]
        self.assertIn("Active Laptop", names)
        self.assertIn("Inactive Laptop", names)
        self.assertNotIn("Tablet", names)

    def test_admin_lists_all_products(self):
        self.client.force_authenticate(self.admin)

        response = self.client.get(reverse("list-products"))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        names = [product["name"] for product in response.data]
        self.assertIn("Active Laptop", names)
        self.assertIn("Inactive Laptop", names)
        self.assertIn("Tablet", names)

    def test_product_search_filters_by_name(self):
        response = self.client.get(
            reverse("list-products"),
            {"search": "tablet"},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["name"], "Tablet")

    def test_product_ordering_by_price(self):
        response = self.client.get(
            reverse("list-products"),
            {"ordering": "price"},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        prices = [Decimal(product["price"]) for product in response.data]
        self.assertEqual(prices, sorted(prices))

    def test_unknown_product_returns_not_found(self):
        response = self.client.get(
            reverse("product-detail", kwargs={"product_id": 999999})
        )

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
