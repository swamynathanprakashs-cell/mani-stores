from django.urls import path
from .views import NotificationListView, MarkAllReadView, UnreadCountView

urlpatterns = [
    path('',             NotificationListView.as_view(), name='notification-list'),
    path('mark-read/',   MarkAllReadView.as_view(),      name='mark-all-read'),
    path('unread-count/',UnreadCountView.as_view(),      name='unread-count'),
]
