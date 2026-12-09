"""Helpers for temporary off-the-record browser sessions."""
from __future__ import annotations

from PySide6.QtWebEngineCore import QWebEngineProfile


def create_incognito_profile(parent) -> QWebEngineProfile:
    profile = QWebEngineProfile(parent)
    profile.setHttpCacheType(QWebEngineProfile.HttpCacheType.MemoryHttpCache)
    profile.setPersistentCookiesPolicy(
        QWebEngineProfile.PersistentCookiesPolicy.NoPersistentCookies
    )
    return profile