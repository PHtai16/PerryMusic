"""Application entrypoint for Perry's Music Player."""

import sys
from app import app
from app.routes import background as background_route


class _MainModuleProxy:
    """Proxy module to keep main.background_service in sync with route handler."""

    def __init__(self, mod) -> None:
        self.__dict__ = mod.__dict__
        self.app = app
        self.background_route = background_route

    @property
    def background_service(self):
        return background_route.background_service

    @background_service.setter
    def background_service(self, value):
        background_route.background_service = value


sys.modules[__name__] = _MainModuleProxy(sys.modules[__name__])