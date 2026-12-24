from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase


User = get_user_model()


class UserModelTests(APITestCase):
    def test_merchant_and_admin_role_properties(self):
        merchant = User.objects.create_user(
            email="merchant@example.com",
            username="merchant",
            password="StrongPass123!",
            role=User.Role.MERCHANT,
        )
        admin = User.objects.create_user(
            email="admin@example.com",
            username="admin",
            password="StrongPass123!",
            role=User.Role.ADMIN,
        )

        self.assertTrue(merchant.is_merchant)
        self.assertFalse(merchant.is_super_admin)
        self.assertTrue(admin.is_super_admin)
        self.assertEqual(str(merchant), "merchant@example.com")


class RegistrationAPITests(APITestCase):
    def setUp(self):
        self.url = reverse("register")

    def test_register_user_returns_created(self):
        response = self.client.post(
            self.url,
            {
                "email": "newuser@example.com",
                "username": "newuser",
                "password": "StrongPass123!",
                "confirm_password": "StrongPass123!",
                "phone": "01700000000",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["email"], "newuser@example.com")
        self.assertNotIn("password", response.data)

        user = User.objects.get(email="newuser@example.com")
        self.assertTrue(user.check_password("StrongPass123!"))
        self.assertEqual(user.role, User.Role.MERCHANT)

    def test_register_rejects_password_mismatch(self):
        response = self.client.post(
            self.url,
            {
                "email": "mismatch@example.com",
                "username": "mismatch",
                "password": "StrongPass123!",
                "confirm_password": "Different123!",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(User.objects.filter(email="mismatch@example.com").exists())

    def test_register_rejects_duplicate_email(self):
        User.objects.create_user(
            email="duplicate@example.com",
            username="existing",
            password="StrongPass123!",
        )

        response = self.client.post(
            self.url,
            {
                "email": "duplicate@example.com",
                "username": "other",
                "password": "StrongPass123!",
                "confirm_password": "StrongPass123!",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(User.objects.filter(email="duplicate@example.com").count(), 1)


class LoginAndProfileAPITests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email="profile@example.com",
            username="profile-user",
            password="StrongPass123!",
            phone="01711111111",
            role=User.Role.MERCHANT,
        )

    def test_login_returns_user_and_tokens(self):
        response = self.client.post(
            reverse("login"),
            {
                "email": "profile@example.com",
                "password": "StrongPass123!",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["user"]["email"], "profile@example.com")
        self.assertIn("access", response.data["tokens"])
        self.assertIn("refresh", response.data["tokens"])

    def test_login_rejects_invalid_credentials(self):
        response = self.client.post(
            reverse("login"),
            {
                "email": "profile@example.com",
                "password": "WrongPassword123!",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_profile_requires_authentication(self):
        response = self.client.get(reverse("profile"))

        self.assertIn(
            response.status_code,
            (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN),
        )

    def test_authenticated_user_can_view_profile(self):
        self.client.force_authenticate(self.user)

        response = self.client.get(reverse("profile"))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["email"], "profile@example.com")
        self.assertEqual(response.data["phone"], "01711111111")

    def test_authenticated_user_can_update_profile(self):
        self.client.force_authenticate(self.user)

        response = self.client.put(
            reverse("profile"),
            {
                "username": "updated-profile",
                "phone": "01722222222",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.user.refresh_from_db()
        self.assertEqual(self.user.username, "updated-profile")
        self.assertEqual(self.user.phone, "01722222222")

    def test_change_password(self):
        self.client.force_authenticate(self.user)

        response = self.client.post(
            reverse("change-password"),
            {
                "old_password": "StrongPass123!",
                "new_password": "NewStrongPass123!",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("NewStrongPass123!"))

    def test_change_password_rejects_wrong_old_password(self):
        self.client.force_authenticate(self.user)

        response = self.client.post(
            reverse("change-password"),
            {
                "old_password": "WrongPassword123!",
                "new_password": "NewStrongPass123!",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("StrongPass123!"))


class AdminUserAPITests(APITestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            email="admin@example.com",
            username="admin",
            password="StrongPass123!",
            role=User.Role.ADMIN,
        )
        self.merchant = User.objects.create_user(
            email="merchant@example.com",
            username="merchant",
            password="StrongPass123!",
            role=User.Role.MERCHANT,
        )

    def test_admin_can_deactivate_user(self):
        target = User.objects.create_user(
            email="target@example.com",
            username="target",
            password="StrongPass123!",
        )
        self.client.force_authenticate(self.admin)

        response = self.client.post(
            reverse("admin-deactivate", kwargs={"user_id": target.id})
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        target.refresh_from_db()
        self.assertFalse(target.is_active)

    def test_merchant_cannot_deactivate_user(self):
        target = User.objects.create_user(
            email="target@example.com",
            username="target",
            password="StrongPass123!",
        )
        self.client.force_authenticate(self.merchant)

        response = self.client.post(
            reverse("admin-deactivate", kwargs={"user_id": target.id})
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        target.refresh_from_db()
        self.assertTrue(target.is_active)

    def test_admin_deactivate_returns_404_for_unknown_user(self):
        self.client.force_authenticate(self.admin)

        response = self.client.post(
            reverse("admin-deactivate", kwargs={"user_id": 999999})
        )

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
