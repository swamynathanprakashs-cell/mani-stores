# ShopMart Backend

Multi-vendor supermarket platform — Django REST API

## Tech Stack
- Django 4.2 + Django REST Framework
- MySQL 8.0 (primary database)
- Redis (caching + sessions + Celery broker)
- Razorpay (payments)
- Firebase Cloud Messaging (push notifications)
- AWS S3 (media storage in production)
- Celery (async tasks)

---

## Project Structure

```
shopmart/
├── config/
│   ├── settings.py         # All settings
│   └── urls.py             # Root URL config
├── apps/
│   ├── users/              # Auth, OTP, profiles, addresses
│   ├── vendors/            # Store registration, KYC, dashboard
│   ├── products/           # Products, categories, reviews, barcode
│   ├── orders/             # Cart, order placement, status management
│   ├── payments/           # Razorpay, COD, vendor payouts
│   └── notifications/      # FCM push notifications
├── tests/
│   └── test_all.py         # 60+ test scenarios
├── requirements.txt
├── Dockerfile
└── docker-compose.yml
```

---

## Quick Start (Docker)

```bash
# 1. Clone and set up environment
cp .env.example .env
# Edit .env with your actual keys

# 2. Start all services
docker-compose up -d

# 3. Create superuser
docker-compose exec web python manage.py createsuperuser

# 4. Open API docs
# http://localhost:8000/docs/
```

---

## Quick Start (Local)

```bash
# 1. Create virtual environment
python -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Set environment variables
cp .env.example .env
# Edit .env — at minimum set DB_* and SECRET_KEY

# 4. Create MySQL database
mysql -u root -p -e "
  CREATE DATABASE shopmart_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
  CREATE USER 'shopmart_user'@'localhost' IDENTIFIED BY 'shopmart_pass';
  GRANT ALL PRIVILEGES ON shopmart_db.* TO 'shopmart_user'@'localhost';
  FLUSH PRIVILEGES;
"

# 5. Run migrations
python manage.py migrate

# 6. Create admin user
python manage.py createsuperuser

# 7. Start development server
python manage.py runserver
```

---

## Run Tests

```bash
# All tests (60+ scenarios)
python manage.py test tests --verbosity=2

# Single test class
python manage.py test tests.test_all.PlaceOrderTests --verbosity=2

# With coverage report
pip install coverage
coverage run manage.py test tests
coverage report -m
```

---

## API Endpoints Reference

### Authentication
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | /api/auth/otp/send/ | Send OTP to phone |
| POST | /api/auth/otp/verify/ | Verify OTP → get JWT |
| POST | /api/auth/token/refresh/ | Refresh access token |
| POST | /api/auth/logout/ | Blacklist refresh token |
| GET/PATCH | /api/auth/profile/ | Get or update profile |
| POST | /api/auth/fcm-token/ | Register FCM device token |
| GET/POST | /api/auth/addresses/ | List or add addresses |
| GET/PATCH/DELETE | /api/auth/addresses/<id>/ | Manage single address |

### Vendors
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | /api/vendors/ | List all approved stores |
| POST | /api/vendors/register/ | Register a new store |
| GET/PATCH | /api/vendors/my-store/ | Vendor manages own store |
| GET/POST | /api/vendors/documents/ | Upload KYC documents |
| GET/PUT | /api/vendors/bank-account/ | Bank account for payouts |
| GET | /api/vendors/dashboard/ | Vendor sales dashboard |
| GET | /api/vendors/<slug>/ | Public store detail |

### Products
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | /api/products/ | Category list |
| GET | /api/products/list/ | Product listing (filterable) |
| GET | /api/products/featured/ | Featured products (cached) |
| GET | /api/products/barcode/?code=X | Scan-and-go barcode lookup |
| GET/POST | /api/products/my-products/ | Vendor: manage own products |
| GET/PATCH/DELETE | /api/products/my-products/<id>/ | Vendor: single product |
| GET | /api/products/<id>/ | Public product detail |
| POST | /api/products/<id>/images/ | Upload product image |
| GET/POST | /api/products/<id>/reviews/ | Product reviews |

### Orders
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | /api/orders/cart/ | View cart |
| POST | /api/orders/cart/add/ | Add item to cart |
| DELETE | /api/orders/cart/remove/<id>/ | Remove item from cart |
| DELETE | /api/orders/cart/clear/ | Clear cart |
| POST | /api/orders/place/ | Place order from cart |
| GET | /api/orders/ | Customer order history |
| GET | /api/orders/<order_number>/ | Order detail |
| POST | /api/orders/<order_number>/cancel/ | Cancel order |
| GET | /api/orders/vendor/ | Vendor: incoming orders |
| POST | /api/orders/vendor/<order_number>/status/ | Vendor: update status |

### Payments
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | /api/payments/razorpay/create/ | Create Razorpay order |
| POST | /api/payments/razorpay/verify/ | Verify payment signature |
| POST | /api/payments/razorpay/webhook/ | Razorpay server webhook |
| GET | /api/payments/payouts/ | Vendor payout history |
| GET | /api/payments/earnings/ | Vendor earnings summary |

### Notifications
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | /api/notifications/ | User notification inbox |
| POST | /api/notifications/mark-read/ | Mark all as read |
| GET | /api/notifications/unread-count/ | Get unread count |

---

## Order Status Flow

```
PENDING → CONFIRMED → PACKED → DISPATCHED → DELIVERED
           ↑ (COD auto)                        ↓
           ↑ (Razorpay verify)          VendorPayout created

Any of PENDING/CONFIRMED → CANCELLED (by customer, stock restored)
```

## Payment Flow

### Razorpay
1. Customer places order → status: PENDING
2. App calls POST /payments/razorpay/create/ → get Razorpay order ID
3. Razorpay payment sheet opens on Android
4. On success → POST /payments/razorpay/verify/ with signature
5. Django verifies HMAC → order status → CONFIRMED

### Cash on Delivery
1. Customer places order → auto-confirmed immediately
2. Vendor dispatches → marks DELIVERED
3. VendorPayout created with net amount after commission

---

## Test Coverage Summary

| Module | Tests |
|--------|-------|
| OTP send/verify | 8 scenarios |
| Auth flow (logout, profile, FCM) | 7 scenarios |
| Addresses | 4 scenarios |
| Vendor registration & dashboard | 7 scenarios |
| Products (CRUD, search, barcode) | 9 scenarios |
| Product reviews | 6 scenarios |
| Cart operations | 9 scenarios |
| Order placement | 8 scenarios |
| Order status transitions | 8 scenarios |
| Razorpay payment verification | 3 scenarios |
| Vendor payouts | 4 scenarios |
| Permission enforcement | 4 scenarios |
| Notifications | 3 scenarios |
| Edge cases + integration | 9 scenarios |
| **Total** | **89 scenarios** |
