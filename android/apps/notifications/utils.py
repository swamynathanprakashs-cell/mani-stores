import logging
from django.conf import settings

logger = logging.getLogger(__name__)
_firebase_initialized = False


def _init_firebase():
    global _firebase_initialized
    if _firebase_initialized:
        return True
    try:
        import firebase_admin
        from firebase_admin import credentials
        if not firebase_admin._apps:
            cred = credentials.Certificate(settings.FIREBASE_CREDENTIALS_PATH)
            firebase_admin.initialize_app(cred)
        _firebase_initialized = True
        return True
    except Exception as e:
        logger.error(f"Firebase init failed: {e}")
        return False


def send_push_notification(user, title: str, body: str, data: dict = None):
    """
    Send FCM push notification to a single user.
    Silently fails if FCM token missing or Firebase not configured.
    """
    if not user.fcm_token:
        logger.debug(f"No FCM token for user {user.phone} — skipping push.")
        return False

    if not _init_firebase():
        return False

    try:
        from firebase_admin import messaging
        message = messaging.Message(
            notification=messaging.Notification(title=title, body=body),
            data={str(k): str(v) for k, v in (data or {}).items()},
            token=user.fcm_token,
            android=messaging.AndroidConfig(
                priority='high',
                notification=messaging.AndroidNotification(
                    sound='default',
                    click_action='FLUTTER_NOTIFICATION_CLICK',
                )
            ),
        )
        response = messaging.send(message)
        logger.info(f"FCM sent to {user.phone}: {response}")
        return True
    except Exception as e:
        logger.error(f"FCM send failed for {user.phone}: {e}")
        return False


def send_push_to_multiple(users, title: str, body: str, data: dict = None):
    """Send push to a list of users (e.g. all vendors)"""
    tokens = [u.fcm_token for u in users if u.fcm_token]
    if not tokens or not _init_firebase():
        return

    try:
        from firebase_admin import messaging
        messages = [
            messaging.Message(
                notification=messaging.Notification(title=title, body=body),
                data={str(k): str(v) for k, v in (data or {}).items()},
                token=token,
            )
            for token in tokens
        ]
        messaging.send_all(messages)
    except Exception as e:
        logger.error(f"Bulk FCM send failed: {e}")
