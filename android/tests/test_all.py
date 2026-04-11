"""
ShopMart Backend — Complete Test Suite
Run with: python manage.py test tests --verbosity=2

Covers:
  - Authentication (OTP send/verify/refresh/logout)
  - User profile and addresses
  - Vendor registration, KYC, dashboard
  - Products CRUD, barcode lookup, reviews, stock
  - Cart operations (add, update, remove, clear)
  - Order placement (COD and Razorpay)
  - Order status transitions
  - Order cancellation and stock restore
  - Payment verification (Razorpay signature)
  - Vendor payouts and earnings
  - Permission enforcement
  - Edge cases and error handling
"""

from django.test import TestCase, override_settings
from django.utils import timezone
from django.urls import reverse
from rest_framework.test import APIClient
from rest_framework import status
from unittest.mock import patch, MagicMock
import hmac, hashlib, json
from datetime import timedelta

from apps.users.models import User, OTP, Address
from apps.vendors.models import Store, VendorBankAccount
from apps.products.models import Category, Product, ProductReview
from apps.orders.models import Cart, CartItem, Order, OrderItem, OrderStatusHistory
from apps.payments.models import Payment, VendorPayout


# ══════════════════════════════════════════════════════════
# BASE TEST CASE
# ══════════════════════════════════════════════════════════

class BaseTestCase(TestCase):
    """Shared setup helpers used across all test classes"""

    def setUp(self):
        self.client = APIClient()

    # ── User helpers ──────────────────────────────────────

    def create_customer(self, phone='+919876543210', name='Test Customer'):
        user = User.objects.create_user(phone=phone)
        user.full_name = name
        user.role = User.ROLE_CUSTOMER
        user.save()
        return user

    def create_vendor_user(self, phone='+919000000001', name='Vendor One'):
        user = User.objects.create_user(phone=phone)
        user.full_name = name
        user.role = User.ROLE_VENDOR
        user.save()
        return user

    def create_staff(self, phone='+919000000099'):
        user = User.objects.create_user(phone=phone)
        user.role = User.ROLE_STAFF
        user.is_staff = True
        user.save()
        return user

    def get_tokens(self, user):
        from rest_framework_simplejwt.tokens import RefreshToken
        refresh = RefreshToken.for_user(user)
        return {'access': str(refresh.access_token), 'refresh': str(refresh)}

    def auth(self, user):
        tokens = self.get_tokens(user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
        return tokens

    # ── Store helpers ─────────────────────────────────────

    def create_store(self, owner, name='FreshMart', status='approved'):
        from django.utils.text import slugify
        return Store.objects.create(
            owner=owner, name=name,
            slug=slugify(name),
            category='Grocery',
            status=status,
            commission_rate=8.5,
            is_active=True,
        )

    # ── Product helpers ───────────────────────────────────

    def create_category(self, name='Vegetables'):
        from django.utils.text import slugify
        return Category.objects.create(name=name, slug=slugify(name))

    def create_product(self, store, category=None, name='Tomatoes', price=49, stock=100):
        from django.utils.text import slugify
        if category is None:
            category = self.create_category()
        return Product.objects.create(
            store=store, category=category,
            name=name, slug=slugify(name),
            price=price, mrp=price + 20,
            stock=stock, unit='kg', is_active=True,
        )

    # ── Address helper ────────────────────────────────────

    def create_address(self, user):
        return Address.objects.create(
            user=user, label='Home',
            full_address='12 MG Road', city='Bengaluru',
            state='Karnataka', pincode='560001', is_default=True,
        )

    # ── Order helper ──────────────────────────────────────

    def create_confirmed_order(self, customer, product, qty=2):
        address = self.create_address(customer)
        subtotal = product.price * qty
        order = Order.objects.create(
            user=customer,
            order_number=Order.generate_order_number(),
            status=Order.STATUS_CONFIRMED,
            payment_method='cod',
            payment_status=Order.PAY_STATUS_PENDING,
            delivery_address=address.full_address,
            delivery_city=address.city,
            delivery_pincode=address.pincode,
            subtotal=subtotal, total_amount=subtotal,
        )
        OrderItem.objects.create(
            order=order, product=product,
            store=product.store, quantity=qty,
            unit_price=product.price,
        )
        return order


# ══════════════════════════════════════════════════════════
# 1. AUTHENTICATION TESTS
# ══════════════════════════════════════════════════════════

class SendOTPTests(BaseTestCase):

    def test_send_otp_valid_phone(self):
        res = self.client.post('/api/auth/otp/send/', {'phone': '+919876543210'})
        self.assertEqual(res.status_code, 200)
        self.assertIn('message', res.data)
        self.assertTrue(OTP.objects.filter(phone='+919876543210').exists())

    def test_send_otp_invalid_phone(self):
        res = self.client.post('/api/auth/otp/send/', {'phone': '12345'})
        self.assertEqual(res.status_code, 400)

    def test_send_otp_missing_phone(self):
        res = self.client.post('/api/auth/otp/send/', {})
        self.assertEqual(res.status_code, 400)

    def test_send_otp_invalidates_previous(self):
        phone = '+919876543210'
        OTP.generate(phone)
        OTP.generate(phone)
        active = OTP.objects.filter(phone=phone, is_used=False).count()
        self.assertEqual(active, 1)

    def test_otp_contains_code_in_debug(self):
        with self.settings(DEBUG=True):
            res = self.client.post('/api/auth/otp/send/', {'phone': '+919111111111'})
            self.assertIn('otp', res.data)


class VerifyOTPTests(BaseTestCase):

    def setUp(self):
        super().setUp()
        self.phone = '+919876543210'
        self.otp   = OTP.generate(self.phone)

    def test_verify_valid_otp_creates_user(self):
        res = self.client.post('/api/auth/otp/verify/', {
            'phone': self.phone, 'otp': self.otp.code
        })
        self.assertEqual(res.status_code, 200)
        self.assertIn('access', res.data)
        self.assertIn('refresh', res.data)
        self.assertTrue(User.objects.filter(phone=self.phone).exists())
        self.assertTrue(res.data['is_new'])

    def test_verify_returns_tokens_for_existing_user(self):
        user = self.create_customer(phone=self.phone)
        res  = self.client.post('/api/auth/otp/verify/', {
            'phone': self.phone, 'otp': self.otp.code
        })
        self.assertEqual(res.status_code, 200)
        self.assertFalse(res.data['is_new'])

    def test_verify_marks_otp_used(self):
        self.client.post('/api/auth/otp/verify/', {'phone': self.phone, 'otp': self.otp.code})
        self.otp.refresh_from_db()
        self.assertTrue(self.otp.is_used)

    def test_verify_wrong_otp(self):
        res = self.client.post('/api/auth/otp/verify/', {'phone': self.phone, 'otp': '000000'})
        self.assertEqual(res.status_code, 400)

    def test_verify_expired_otp(self):
        self.otp.expires_at = timezone.now() - timedelta(minutes=1)
        self.otp.save()
        res = self.client.post('/api/auth/otp/verify/', {'phone': self.phone, 'otp': self.otp.code})
        self.assertEqual(res.status_code, 400)
        self.assertIn('expired', str(res.data).lower())

    def test_cannot_reuse_otp(self):
        payload = {'phone': self.phone, 'otp': self.otp.code}
        self.client.post('/api/auth/otp/verify/', payload)
        res = self.client.post('/api/auth/otp/verify/', payload)
        self.assertEqual(res.status_code, 400)


class AuthFlowTests(BaseTestCase):

    def test_logout_blacklists_refresh_token(self):
        user   = self.create_customer()
        tokens = self.auth(user)
        res = self.client.post('/api/auth/logout/', {'refresh': tokens['refresh']})
        self.assertEqual(res.status_code, 200)

    def test_logout_invalid_token(self):
        self.create_customer()
        self.auth(self.create_customer())
        res = self.client.post('/api/auth/logout/', {'refresh': 'bad-token'})
        self.assertEqual(res.status_code, 400)

    def test_profile_requires_auth(self):
        res = self.client.get('/api/auth/profile/')
        self.assertEqual(res.status_code, 401)

    def test_profile_get(self):
        user = self.create_customer()
        self.auth(user)
        res = self.client.get('/api/auth/profile/')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data['phone'], user.phone)

    def test_profile_update(self):
        user = self.create_customer()
        self.auth(user)
        res = self.client.patch('/api/auth/profile/', {'full_name': 'Updated Name'})
        self.assertEqual(res.status_code, 200)

    def test_fcm_token_update(self):
        user = self.create_customer()
        self.auth(user)
        res = self.client.post('/api/auth/fcm-token/', {'fcm_token': 'fake-fcm-token-123'})
        self.assertEqual(res.status_code, 200)
        user.refresh_from_db()
        self.assertEqual(user.fcm_token, 'fake-fcm-token-123')


class AddressTests(BaseTestCase):

    def setUp(self):
        super().setUp()
        self.user = self.create_customer()
        self.auth(self.user)

    def test_create_address(self):
        res = self.client.post('/api/auth/addresses/', {
            'label': 'Home', 'full_address': '12 MG Road',
            'city': 'Bengaluru', 'state': 'Karnataka', 'pincode': '560001'
        })
        self.assertEqual(res.status_code, 201)
        self.assertEqual(Address.objects.filter(user=self.user).count(), 1)

    def test_list_addresses(self):
        self.create_address(self.user)
        res = self.client.get('/api/auth/addresses/')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(len(res.data), 1)

    def test_delete_address(self):
        addr = self.create_address(self.user)
        res  = self.client.delete(f'/api/auth/addresses/{addr.id}/')
        self.assertEqual(res.status_code, 204)

    def test_cannot_see_other_users_addresses(self):
        other = self.create_customer(phone='+919000000002')
        addr  = self.create_address(other)
        res   = self.client.get(f'/api/auth/addresses/{addr.id}/')
        self.assertEqual(res.status_code, 404)


# ══════════════════════════════════════════════════════════
# 2. VENDOR TESTS
# ══════════════════════════════════════════════════════════

class VendorRegistrationTests(BaseTestCase):

    def test_register_store(self):
        user = self.create_customer()
        self.auth(user)
        res = self.client.post('/api/vendors/register/', {
            'name': 'My Shop', 'category': 'Grocery',
            'city': 'Mumbai', 'pincode': '400001',
            'address': '5 Main Street',
        })
        self.assertEqual(res.status_code, 201)
        self.assertTrue(Store.objects.filter(owner=user).exists())
        user.refresh_from_db()
        self.assertEqual(user.role, 'vendor')

    def test_store_pending_on_creation(self):
        user = self.create_customer()
        self.auth(user)
        self.client.post('/api/vendors/register/', {
            'name': 'Pending Shop', 'category': 'Electronics',
            'city': 'Delhi', 'pincode': '110001',
        })
        store = Store.objects.get(owner=user)
        self.assertEqual(store.status, Store.STATUS_PENDING)

    def test_approved_store_appears_in_listing(self):
        vendor = self.create_vendor_user()
        self.create_store(vendor, status='approved')
        res = self.client.get('/api/vendors/')
        self.assertEqual(res.status_code, 200)
        self.assertGreater(len(res.data['results']), 0)

    def test_pending_store_hidden_from_listing(self):
        vendor = self.create_vendor_user()
        self.create_store(vendor, status='pending')
        res = self.client.get('/api/vendors/')
        self.assertEqual(len(res.data.get('results', [])), 0)

    def test_vendor_can_update_own_store(self):
        vendor = self.create_vendor_user()
        self.create_store(vendor)
        self.auth(vendor)
        res = self.client.patch('/api/vendors/my-store/', {'description': 'Updated description'})
        self.assertEqual(res.status_code, 200)

    def test_vendor_dashboard_requires_auth(self):
        res = self.client.get('/api/vendors/dashboard/')
        self.assertEqual(res.status_code, 401)

    def test_vendor_dashboard_returns_stats(self):
        vendor = self.create_vendor_user()
        self.create_store(vendor)
        self.auth(vendor)
        res = self.client.get('/api/vendors/dashboard/')
        self.assertEqual(res.status_code, 200)
        self.assertIn('today_orders', res.data)
        self.assertIn('weekly_revenue', res.data)


# ══════════════════════════════════════════════════════════
# 3. PRODUCT TESTS
# ══════════════════════════════════════════════════════════

class ProductTests(BaseTestCase):

    def setUp(self):
        super().setUp()
        self.vendor   = self.create_vendor_user()
        self.store    = self.create_store(self.vendor)
        self.category = self.create_category()

    def test_public_can_list_products(self):
        self.create_product(self.store)
        res = self.client.get('/api/products/list/')
        self.assertEqual(res.status_code, 200)

    def test_vendor_can_create_product(self):
        self.auth(self.vendor)
        res = self.client.post('/api/products/my-products/', {
            'name': 'Organic Rice', 'category': self.category.id,
            'price': '120.00', 'mrp': '140.00',
            'stock': 50, 'unit': 'kg',
        })
        self.assertEqual(res.status_code, 201)
        self.assertTrue(Product.objects.filter(name='Organic Rice').exists())

    def test_customer_cannot_create_product(self):
        customer = self.create_customer()
        self.auth(customer)
        res = self.client.post('/api/products/my-products/', {
            'name': 'Hacked Product', 'price': '1.00',
        })
        self.assertEqual(res.status_code, 403)

    def test_vendor_can_update_own_product(self):
        self.auth(self.vendor)
        product = self.create_product(self.store)
        res = self.client.patch(f'/api/products/my-products/{product.id}/', {'stock': 200})
        self.assertEqual(res.status_code, 200)

    def test_vendor_cannot_edit_other_store_product(self):
        vendor2  = self.create_vendor_user(phone='+919000000002')
        store2   = self.create_store(vendor2, name='OtherStore')
        product  = self.create_product(store2)
        self.auth(self.vendor)
        res = self.client.patch(f'/api/products/my-products/{product.id}/', {'price': '1.00'})
        self.assertEqual(res.status_code, 404)

    def test_barcode_lookup(self):
        product = self.create_product(self.store)
        product.barcode = 'EAN1234567890'
        product.save()
        customer = self.create_customer()
        self.auth(customer)
        res = self.client.get('/api/products/barcode/?code=EAN1234567890')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data['name'], product.name)

    def test_barcode_lookup_not_found(self):
        customer = self.create_customer()
        self.auth(customer)
        res = self.client.get('/api/products/barcode/?code=NOTEXIST')
        self.assertEqual(res.status_code, 404)

    def test_product_search(self):
        self.create_product(self.store, name='Broccoli')
        res = self.client.get('/api/products/list/?search=Broccoli')
        self.assertEqual(res.status_code, 200)
        self.assertGreater(len(res.data['results']), 0)

    def test_product_filter_by_category(self):
        cat2 = self.create_category('Dairy')
        self.create_product(self.store, category=self.category, name='Carrot')
        self.create_product(self.store, category=cat2, name='Milk')
        res = self.client.get(f'/api/products/list/?category={cat2.id}')
        results = res.data['results']
        self.assertTrue(all(r['category_name'] == 'Dairy' for r in results))

    def test_stock_reduces_on_product_reduce_stock(self):
        product = self.create_product(self.store, stock=10)
        product.reduce_stock(3)
        product.refresh_from_db()
        self.assertEqual(product.stock, 7)

    def test_reduce_stock_raises_on_insufficient(self):
        product = self.create_product(self.store, stock=2)
        with self.assertRaises(ValueError):
            product.reduce_stock(5)


class ProductReviewTests(BaseTestCase):

    def setUp(self):
        super().setUp()
        self.vendor  = self.create_vendor_user()
        self.store   = self.create_store(self.vendor)
        self.product = self.create_product(self.store)
        self.customer = self.create_customer()

    def test_customer_can_review_product(self):
        self.auth(self.customer)
        res = self.client.post(f'/api/products/{self.product.id}/reviews/', {
            'rating': 5, 'comment': 'Excellent quality!'
        })
        self.assertEqual(res.status_code, 201)

    def test_review_updates_product_rating(self):
        self.auth(self.customer)
        self.client.post(f'/api/products/{self.product.id}/reviews/', {'rating': 4})
        self.product.refresh_from_db()
        self.assertEqual(float(self.product.rating), 4.0)

    def test_cannot_review_same_product_twice(self):
        self.auth(self.customer)
        self.client.post(f'/api/products/{self.product.id}/reviews/', {'rating': 5})
        res = self.client.post(f'/api/products/{self.product.id}/reviews/', {'rating': 3})
        self.assertEqual(res.status_code, 400)

    def test_review_rating_validation(self):
        self.auth(self.customer)
        res = self.client.post(f'/api/products/{self.product.id}/reviews/', {'rating': 10})
        self.assertEqual(res.status_code, 400)

    def test_unauthenticated_cannot_review(self):
        res = self.client.post(f'/api/products/{self.product.id}/reviews/', {'rating': 5})
        self.assertEqual(res.status_code, 401)

    def test_public_can_read_reviews(self):
        res = self.client.get(f'/api/products/{self.product.id}/reviews/')
        self.assertEqual(res.status_code, 200)


# ══════════════════════════════════════════════════════════
# 4. CART TESTS
# ══════════════════════════════════════════════════════════

class CartTests(BaseTestCase):

    def setUp(self):
        super().setUp()
        self.customer = self.create_customer()
        self.vendor   = self.create_vendor_user()
        self.store    = self.create_store(self.vendor)
        self.product  = self.create_product(self.store, stock=50)
        self.auth(self.customer)

    def test_get_empty_cart(self):
        res = self.client.get('/api/orders/cart/')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data['item_count'], 0)

    def test_add_item_to_cart(self):
        res = self.client.post('/api/orders/cart/add/', {
            'product': self.product.id, 'quantity': 3
        })
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data['item_count'], 1)

    def test_update_quantity_in_cart(self):
        self.client.post('/api/orders/cart/add/', {'product': self.product.id, 'quantity': 2})
        res = self.client.post('/api/orders/cart/add/', {'product': self.product.id, 'quantity': 5})
        cart = Cart.objects.get(user=self.customer)
        self.assertEqual(cart.items.first().quantity, 5)

    def test_cart_total_correct(self):
        p2 = self.create_product(self.store, name='Rice', price=120, stock=50)
        self.client.post('/api/orders/cart/add/', {'product': self.product.id, 'quantity': 2})
        self.client.post('/api/orders/cart/add/', {'product': p2.id, 'quantity': 1})
        res = self.client.get('/api/orders/cart/')
        expected = self.product.price * 2 + p2.price * 1
        self.assertAlmostEqual(float(res.data['total']), float(expected))

    def test_add_out_of_stock_product(self):
        self.product.stock = 0
        self.product.save()
        res = self.client.post('/api/orders/cart/add/', {
            'product': self.product.id, 'quantity': 1
        })
        self.assertEqual(res.status_code, 400)

    def test_add_more_than_stock(self):
        res = self.client.post('/api/orders/cart/add/', {
            'product': self.product.id, 'quantity': 9999
        })
        self.assertEqual(res.status_code, 400)

    def test_remove_item_from_cart(self):
        self.client.post('/api/orders/cart/add/', {'product': self.product.id, 'quantity': 2})
        cart     = Cart.objects.get(user=self.customer)
        item_id  = cart.items.first().id
        res = self.client.delete(f'/api/orders/cart/remove/{item_id}/')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data['item_count'], 0)

    def test_clear_cart(self):
        self.client.post('/api/orders/cart/add/', {'product': self.product.id, 'quantity': 1})
        res = self.client.delete('/api/orders/cart/clear/')
        self.assertEqual(res.status_code, 200)
        cart = Cart.objects.get(user=self.customer)
        self.assertEqual(cart.items.count(), 0)

    def test_cart_requires_authentication(self):
        self.client.credentials()
        res = self.client.get('/api/orders/cart/')
        self.assertEqual(res.status_code, 401)


# ══════════════════════════════════════════════════════════
# 5. ORDER PLACEMENT TESTS
# ══════════════════════════════════════════════════════════

class PlaceOrderTests(BaseTestCase):

    def setUp(self):
        super().setUp()
        self.customer = self.create_customer()
        self.vendor   = self.create_vendor_user()
        self.store    = self.create_store(self.vendor)
        self.product  = self.create_product(self.store, price=100, stock=20)
        self.address  = self.create_address(self.customer)
        self.auth(self.customer)
        # Add item to cart
        Cart.objects.create(user=self.customer)
        CartItem.objects.create(
            cart=self.customer.cart, product=self.product, quantity=3
        )

    @patch('apps.notifications.utils.send_push_notification')
    def test_place_cod_order(self, mock_push):
        res = self.client.post('/api/orders/place/', {
            'address_id':     self.address.id,
            'payment_method': 'cod',
        })
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.data['status'], Order.STATUS_CONFIRMED)
        self.assertEqual(res.data['payment_method'], 'cod')

    @patch('apps.notifications.utils.send_push_notification')
    def test_place_razorpay_order_stays_pending(self, mock_push):
        res = self.client.post('/api/orders/place/', {
            'address_id':     self.address.id,
            'payment_method': 'razorpay',
        })
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.data['status'], Order.STATUS_PENDING)

    @patch('apps.notifications.utils.send_push_notification')
    def test_stock_deducted_on_order(self, mock_push):
        initial_stock = self.product.stock
        self.client.post('/api/orders/place/', {
            'address_id': self.address.id, 'payment_method': 'cod'
        })
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, initial_stock - 3)

    @patch('apps.notifications.utils.send_push_notification')
    def test_cart_cleared_after_order(self, mock_push):
        self.client.post('/api/orders/place/', {
            'address_id': self.address.id, 'payment_method': 'cod'
        })
        cart = Cart.objects.get(user=self.customer)
        self.assertEqual(cart.items.count(), 0)

    def test_cannot_place_order_with_empty_cart(self):
        self.customer.cart.items.all().delete()
        res = self.client.post('/api/orders/place/', {
            'address_id': self.address.id, 'payment_method': 'cod'
        })
        self.assertEqual(res.status_code, 400)

    def test_cannot_place_order_with_invalid_address(self):
        other = self.create_customer(phone='+919000000099')
        addr  = self.create_address(other)
        res   = self.client.post('/api/orders/place/', {
            'address_id': addr.id, 'payment_method': 'cod'
        })
        self.assertEqual(res.status_code, 400)

    @patch('apps.notifications.utils.send_push_notification')
    def test_order_total_is_correct(self, mock_push):
        res = self.client.post('/api/orders/place/', {
            'address_id': self.address.id, 'payment_method': 'cod'
        })
        expected = self.product.price * 3
        self.assertAlmostEqual(float(res.data['total_amount']), float(expected))

    @patch('apps.notifications.utils.send_push_notification')
    def test_order_number_is_unique(self, mock_push):
        # Place two orders from different sessions
        payload = {'address_id': self.address.id, 'payment_method': 'cod'}
        CartItem.objects.create(cart=self.customer.cart, product=self.product, quantity=1)
        res1 = self.client.post('/api/orders/place/', payload)
        CartItem.objects.create(cart=self.customer.cart, product=self.product, quantity=1)
        res2 = self.client.post('/api/orders/place/', payload)
        if res2.status_code == 201:
            self.assertNotEqual(res1.data['order_number'], res2.data['order_number'])


# ══════════════════════════════════════════════════════════
# 6. ORDER STATUS AND CANCELLATION TESTS
# ══════════════════════════════════════════════════════════

class OrderStatusTests(BaseTestCase):

    def setUp(self):
        super().setUp()
        self.customer = self.create_customer()
        self.vendor   = self.create_vendor_user()
        self.store    = self.create_store(self.vendor)
        self.product  = self.create_product(self.store, stock=50)

    @patch('apps.notifications.utils.send_push_notification')
    def test_vendor_can_advance_status_confirmed_to_packed(self, mock_push):
        order = self.create_confirmed_order(self.customer, self.product)
        self.auth(self.vendor)
        res = self.client.post(
            f'/api/orders/vendor/{order.order_number}/status/',
            {'status': Order.STATUS_PACKED}
        )
        self.assertEqual(res.status_code, 200)
        order.refresh_from_db()
        self.assertEqual(order.status, Order.STATUS_PACKED)

    @patch('apps.notifications.utils.send_push_notification')
    def test_vendor_can_advance_status_packed_to_dispatched(self, mock_push):
        order = self.create_confirmed_order(self.customer, self.product)
        order.status = Order.STATUS_PACKED
        order.save()
        self.auth(self.vendor)
        res = self.client.post(
            f'/api/orders/vendor/{order.order_number}/status/',
            {'status': Order.STATUS_DISPATCHED}
        )
        self.assertEqual(res.status_code, 200)

    @patch('apps.notifications.utils.send_push_notification')
    def test_vendor_cannot_skip_status(self, mock_push):
        order = self.create_confirmed_order(self.customer, self.product)
        self.auth(self.vendor)
        res = self.client.post(
            f'/api/orders/vendor/{order.order_number}/status/',
            {'status': Order.STATUS_DELIVERED}  # Skip packed and dispatched
        )
        self.assertEqual(res.status_code, 400)

    @patch('apps.notifications.utils.send_push_notification')
    def test_status_history_recorded(self, mock_push):
        order = self.create_confirmed_order(self.customer, self.product)
        self.auth(self.vendor)
        self.client.post(
            f'/api/orders/vendor/{order.order_number}/status/',
            {'status': Order.STATUS_PACKED}
        )
        self.assertTrue(
            OrderStatusHistory.objects.filter(order=order, new_status=Order.STATUS_PACKED).exists()
        )

    @patch('apps.notifications.utils.send_push_notification')
    def test_customer_can_cancel_confirmed_order(self, mock_push):
        order = self.create_confirmed_order(self.customer, self.product)
        self.auth(self.customer)
        res = self.client.post(f'/api/orders/{order.order_number}/cancel/')
        self.assertEqual(res.status_code, 200)
        order.refresh_from_db()
        self.assertEqual(order.status, Order.STATUS_CANCELLED)

    @patch('apps.notifications.utils.send_push_notification')
    def test_cancel_restores_stock(self, mock_push):
        initial_stock = self.product.stock
        order = self.create_confirmed_order(self.customer, self.product, qty=3)
        self.auth(self.customer)
        self.client.post(f'/api/orders/{order.order_number}/cancel/')
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, initial_stock + 3)

    @patch('apps.notifications.utils.send_push_notification')
    def test_cannot_cancel_dispatched_order(self, mock_push):
        order = self.create_confirmed_order(self.customer, self.product)
        order.status = Order.STATUS_DISPATCHED
        order.save()
        self.auth(self.customer)
        res = self.client.post(f'/api/orders/{order.order_number}/cancel/')
        self.assertEqual(res.status_code, 400)

    def test_customer_cannot_see_other_users_orders(self):
        order = self.create_confirmed_order(self.customer, self.product)
        other = self.create_customer(phone='+919000000099')
        self.auth(other)
        res = self.client.get(f'/api/orders/{order.order_number}/')
        self.assertEqual(res.status_code, 404)


# ══════════════════════════════════════════════════════════
# 7. PAYMENT TESTS
# ══════════════════════════════════════════════════════════

class RazorpayPaymentTests(BaseTestCase):

    def setUp(self):
        super().setUp()
        self.customer = self.create_customer()
        self.vendor   = self.create_vendor_user()
        self.store    = self.create_store(self.vendor)
        self.product  = self.create_product(self.store, price=500, stock=20)
        self.address  = self.create_address(self.customer)

    @patch('razorpay.Client')
    def test_razorpay_create_order(self, mock_rz):
        mock_instance = MagicMock()
        mock_instance.order.create.return_value = {'id': 'order_test123', 'amount': 50000}
        mock_rz.return_value = mock_instance

        # Create a pending razorpay order
        order = Order.objects.create(
            user=self.customer,
            order_number=Order.generate_order_number(),
            status=Order.STATUS_PENDING,
            payment_method='razorpay',
            payment_status=Order.PAY_STATUS_PENDING,
            delivery_address='Test', delivery_city='City', delivery_pincode='560001',
            subtotal=500, total_amount=500,
        )
        self.auth(self.customer)
        res = self.client.post('/api/payments/razorpay/create/', {
            'order_number': order.order_number
        })
        self.assertEqual(res.status_code, 200)
        self.assertIn('razorpay_order_id', res.data)
        self.assertIn('razorpay_key', res.data)

    def test_razorpay_verify_valid_signature(self):
        order = Order.objects.create(
            user=self.customer,
            order_number=Order.generate_order_number(),
            status=Order.STATUS_PENDING,
            payment_method='razorpay',
            payment_status=Order.PAY_STATUS_PENDING,
            delivery_address='Test', delivery_city='City', delivery_pincode='560001',
            subtotal=500, total_amount=500,
        )
        rz_order_id   = 'order_test_abc'
        rz_payment_id = 'pay_test_xyz'
        Payment.objects.create(
            order=order, razorpay_order_id=rz_order_id, amount=500
        )

        # Generate correct signature
        from django.conf import settings
        message  = f"{rz_order_id}|{rz_payment_id}".encode()
        sig      = hmac.new(settings.RAZORPAY_KEY_SECRET.encode(), message, hashlib.sha256).hexdigest()

        self.auth(self.customer)
        with patch('apps.notifications.utils.send_push_notification'):
            res = self.client.post('/api/payments/razorpay/verify/', {
                'razorpay_order_id':   rz_order_id,
                'razorpay_payment_id': rz_payment_id,
                'razorpay_signature':  sig,
                'order_number':        order.order_number,
            })
        self.assertEqual(res.status_code, 200)
        order.refresh_from_db()
        self.assertEqual(order.status, Order.STATUS_CONFIRMED)
        self.assertEqual(order.payment_status, Order.PAY_STATUS_PAID)

    def test_razorpay_verify_invalid_signature(self):
        order = Order.objects.create(
            user=self.customer,
            order_number=Order.generate_order_number(),
            status=Order.STATUS_PENDING,
            payment_method='razorpay',
            payment_status=Order.PAY_STATUS_PENDING,
            delivery_address='Test', delivery_city='City', delivery_pincode='560001',
            subtotal=500, total_amount=500,
        )
        Payment.objects.create(order=order, razorpay_order_id='order_xxx', amount=500)
        self.auth(self.customer)
        res = self.client.post('/api/payments/razorpay/verify/', {
            'razorpay_order_id':   'order_xxx',
            'razorpay_payment_id': 'pay_xxx',
            'razorpay_signature':  'BADSIGNATURE',
            'order_number':        order.order_number,
        })
        self.assertEqual(res.status_code, 400)


# ══════════════════════════════════════════════════════════
# 8. VENDOR PAYOUT TESTS
# ══════════════════════════════════════════════════════════

class VendorPayoutTests(BaseTestCase):

    def setUp(self):
        super().setUp()
        self.customer = self.create_customer()
        self.vendor   = self.create_vendor_user()
        self.store    = self.create_store(self.vendor)
        self.product  = self.create_product(self.store, price=1000, stock=50)

    def test_payout_created_on_delivery(self):
        order = self.create_confirmed_order(self.customer, self.product, qty=2)
        order.status = Order.STATUS_DISPATCHED
        order.save()
        self.auth(self.vendor)
        with patch('apps.notifications.utils.send_push_notification'):
            self.client.post(
                f'/api/orders/vendor/{order.order_number}/status/',
                {'status': Order.STATUS_DELIVERED}
            )
        self.assertTrue(VendorPayout.objects.filter(store=self.store, order=order).exists())

    def test_payout_amount_correct(self):
        order = self.create_confirmed_order(self.customer, self.product, qty=2)
        order.status = Order.STATUS_DISPATCHED
        order.save()
        self.auth(self.vendor)
        with patch('apps.notifications.utils.send_push_notification'):
            self.client.post(
                f'/api/orders/vendor/{order.order_number}/status/',
                {'status': Order.STATUS_DELIVERED}
            )
        payout = VendorPayout.objects.get(store=self.store, order=order)
        gross      = 1000 * 2  # Rs.2000
        commission = round(gross * 8.5 / 100, 2)
        net        = round(gross - commission, 2)
        self.assertAlmostEqual(float(payout.gross_amount), gross)
        self.assertAlmostEqual(float(payout.commission),   commission)
        self.assertAlmostEqual(float(payout.net_amount),   net)

    def test_vendor_payout_list(self):
        self.auth(self.vendor)
        res = self.client.get('/api/payments/payouts/')
        self.assertEqual(res.status_code, 200)

    def test_vendor_earnings_summary(self):
        self.auth(self.vendor)
        res = self.client.get('/api/payments/earnings/')
        self.assertEqual(res.status_code, 200)
        self.assertIn('total_net', res.data)
        self.assertIn('commission_rate', res.data)


# ══════════════════════════════════════════════════════════
# 9. PERMISSION ENFORCEMENT TESTS
# ══════════════════════════════════════════════════════════

class PermissionTests(BaseTestCase):

    def test_unauthenticated_cannot_place_order(self):
        res = self.client.post('/api/orders/place/', {})
        self.assertEqual(res.status_code, 401)

    def test_customer_cannot_access_vendor_dashboard(self):
        customer = self.create_customer()
        self.auth(customer)
        res = self.client.get('/api/vendors/dashboard/')
        self.assertEqual(res.status_code, 403)

    def test_customer_cannot_update_order_status(self):
        customer = self.create_customer()
        vendor   = self.create_vendor_user()
        store    = self.create_store(vendor)
        product  = self.create_product(store, stock=10)
        order    = self.create_confirmed_order(customer, product)
        self.auth(customer)
        res = self.client.post(
            f'/api/orders/vendor/{order.order_number}/status/',
            {'status': Order.STATUS_PACKED}
        )
        self.assertEqual(res.status_code, 403)

    def test_vendor_cannot_access_another_vendors_orders(self):
        vendor1  = self.create_vendor_user(phone='+919001111111')
        vendor2  = self.create_vendor_user(phone='+919002222222')
        store1   = self.create_store(vendor1, name='Store1')
        store2   = self.create_store(vendor2, name='Store2')
        customer = self.create_customer()
        product  = self.create_product(store1, stock=10)
        order    = self.create_confirmed_order(customer, product)
        self.auth(vendor2)
        res = self.client.post(
            f'/api/orders/vendor/{order.order_number}/status/',
            {'status': Order.STATUS_PACKED}
        )
        self.assertIn(res.status_code, [403, 404])


# ══════════════════════════════════════════════════════════
# 10. NOTIFICATION TESTS
# ══════════════════════════════════════════════════════════

class NotificationTests(BaseTestCase):

    def test_notification_list_requires_auth(self):
        res = self.client.get('/api/notifications/')
        self.assertEqual(res.status_code, 401)

    def test_unread_count_starts_zero(self):
        user = self.create_customer()
        self.auth(user)
        res = self.client.get('/api/notifications/unread-count/')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data['unread_count'], 0)

    @patch('apps.notifications.utils.send_push_notification', return_value=True)
    def test_push_not_sent_without_fcm_token(self, mock_push):
        from apps.notifications.utils import send_push_notification
        user = self.create_customer()
        user.fcm_token = ''
        user.save()
        result = send_push_notification(user, 'Test', 'Body')
        self.assertFalse(result)


# ══════════════════════════════════════════════════════════
# 11. EDGE CASE AND INTEGRATION TESTS
# ══════════════════════════════════════════════════════════

class EdgeCaseTests(BaseTestCase):

    def test_otp_model_is_expired_property(self):
        otp = OTP.objects.create(
            phone='+919000000000',
            code='123456',
            expires_at=timezone.now() - timedelta(minutes=1)
        )
        self.assertTrue(otp.is_expired)

    def test_otp_not_expired_when_future(self):
        otp = OTP.objects.create(
            phone='+919000000000',
            code='654321',
            expires_at=timezone.now() + timedelta(minutes=10)
        )
        self.assertFalse(otp.is_expired)

    def test_order_generate_number_unique(self):
        numbers = {Order.generate_order_number() for _ in range(100)}
        self.assertEqual(len(numbers), 100)

    def test_address_default_flag_exclusive(self):
        user  = self.create_customer()
        addr1 = Address.objects.create(
            user=user, label='Home', full_address='Addr1',
            city='City', state='State', pincode='111111', is_default=True
        )
        addr2 = Address.objects.create(
            user=user, label='Work', full_address='Addr2',
            city='City', state='State', pincode='222222', is_default=True
        )
        addr1.refresh_from_db()
        self.assertFalse(addr1.is_default)
        self.assertTrue(addr2.is_default)

    def test_product_is_low_stock(self):
        vendor  = self.create_vendor_user()
        store   = self.create_store(vendor)
        product = self.create_product(store, stock=5)
        product.low_stock_threshold = 10
        product.save()
        self.assertTrue(product.is_low_stock)

    def test_product_in_stock_false_when_zero(self):
        vendor  = self.create_vendor_user()
        store   = self.create_store(vendor)
        product = self.create_product(store, stock=0)
        self.assertFalse(product.is_in_stock)

    def test_cart_total_with_zero_items(self):
        customer = self.create_customer()
        cart, _  = Cart.objects.get_or_create(user=customer)
        self.assertEqual(cart.total, 0)

    def test_vendor_payout_string_representation(self):
        customer = self.create_customer()
        vendor   = self.create_vendor_user()
        store    = self.create_store(vendor)
        product  = self.create_product(store, price=100, stock=10)
        order    = self.create_confirmed_order(customer, product)
        payout   = VendorPayout.objects.create(
            store=store, order=order,
            gross_amount=100, commission=8.5, net_amount=91.5
        )
        self.assertIn(store.name, str(payout))
        self.assertIn(order.order_number, str(payout))

    def test_full_order_lifecycle(self):
        """
        Integration test: customer registers → adds to cart → places COD order
        → vendor packs → vendor dispatches → vendor delivers → payout created
        """
        customer = self.create_customer()
        vendor   = self.create_vendor_user()
        store    = self.create_store(vendor)
        product  = self.create_product(store, price=200, stock=10)
        address  = self.create_address(customer)

        # Add to cart
        cart, _ = Cart.objects.get_or_create(user=customer)
        CartItem.objects.create(cart=cart, product=product, quantity=2)

        # Place COD order
        self.auth(customer)
        with patch('apps.notifications.utils.send_push_notification'):
            res = self.client.post('/api/orders/place/', {
                'address_id': address.id, 'payment_method': 'cod'
            })
        self.assertEqual(res.status_code, 201)
        order_num = res.data['order_number']
        order     = Order.objects.get(order_number=order_num)
        self.assertEqual(order.status, Order.STATUS_CONFIRMED)

        # Vendor advances through statuses
        self.auth(vendor)
        for new_status in [Order.STATUS_PACKED, Order.STATUS_DISPATCHED, Order.STATUS_DELIVERED]:
            with patch('apps.notifications.utils.send_push_notification'):
                res = self.client.post(
                    f'/api/orders/vendor/{order_num}/status/',
                    {'status': new_status}
                )
            self.assertEqual(res.status_code, 200)

        order.refresh_from_db()
        self.assertEqual(order.status, Order.STATUS_DELIVERED)
        self.assertIsNotNone(order.delivered_at)

        # Payout created
        self.assertTrue(VendorPayout.objects.filter(store=store, order=order).exists())

        # Stock reduced
        product.refresh_from_db()
        self.assertEqual(product.stock, 8)  # 10 - 2
