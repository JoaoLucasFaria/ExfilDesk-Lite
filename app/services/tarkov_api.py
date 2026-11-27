
"""HTTP client for Tarkov Wiki Lite."""

import json
from collections.abc import Callable

from PySide6.QtCore import QObject, QUrl
from PySide6.QtNetwork import (
    QNetworkAccessManager,
    QNetworkReply,
    QNetworkRequest,
)


from app.models.game_modes import SEASON_URL, is_seasonal, require_active_season


JsonCallback = Callable[
    [object | None, str | None],
    None
]


class TarkovApi(QObject):
    """Handle asynchronous HTTP requests."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)

        self.network = QNetworkAccessManager(self)

    def get_json(
        self,
        url: str,
        callback: JsonCallback
    ) -> None:
        """Fetch JSON without blocking the interface."""

        request = QNetworkRequest(QUrl(url))
        request.setRawHeader(b"Accept", b"application/json")
        request.setRawHeader(b"User-Agent", b"TarkovWikiLite/0.3")
        request.setTransferTimeout(20000)

        reply = self.network.get(request)

        def on_finished() -> None:
            try:
                if (
                    reply.error()
                    != QNetworkReply.NetworkError.NoError
                ):
                    callback(None, reply.errorString())
                    return

                data = json.loads(
                    bytes(reply.readAll()).decode("utf-8")
                )

                callback(data, None)

            except (ValueError, UnicodeError) as error:
                callback(None, str(error))

            finally:
                reply.deleteLater()

        reply.finished.connect(on_finished)

    def get_profile_json(self, mode, url, callback):
        if not is_seasonal(mode):
            self.get_json(url, callback)
            return

        def verify(continuation):
            def checked(metadata, error):
                if error:
                    callback(None, error)
                    return
                try:
                    require_active_season(metadata, mode)
                except ValueError as failure:
                    callback(None, str(failure))
                    return
                continuation()
            self.get_json(SEASON_URL, checked)

        def received(data, error):
            if error:
                callback(None, error)
            else:
                verify(lambda: callback(data, None))

        verify(lambda: self.get_json(url, received))
