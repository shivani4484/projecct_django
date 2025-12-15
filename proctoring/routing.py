"""
WebSocket routing for proctoring app.
"""

from django.urls import re_path
from . import consumers

websocket_urlpatterns = [
    re_path(r'ws/proctoring/(?P<session_id>\w+)/$', consumers.ProctoringConsumer.as_asgi()),
    re_path(r'ws/admin/proctoring/$', consumers.AdminProctoringConsumer.as_asgi()),$', consumers.ProctoringConsumer.as_asgi()),
]