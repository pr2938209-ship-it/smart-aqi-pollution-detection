"""
WSGI config for smart_aqi project.
"""

import os
from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "smart_aqi.settings")

application = get_wsgi_application()
