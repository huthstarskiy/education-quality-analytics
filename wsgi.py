"""Объект WSGI для сетевого размещения приложения."""

from eduquality import create_app

application = create_app()
