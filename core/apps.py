from django.apps import AppConfig

class CoreConfig(AppConfig):
    name = "core"

    def ready(self):
        # Configure Pillow once at application startup.
        # Individual decoders enforce their own limits.
        from django.conf import settings
        from PIL import Image
        Image.MAX_IMAGE_PIXELS = settings.BM_MAX_PIXELS
