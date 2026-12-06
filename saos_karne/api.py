"""Klient HTTP API SAOS i plikowa pamięć podręczna odpowiedzi."""

from __future__ import annotations

import hashlib
import json
import os
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import requests


API_URL = "https://www.saos.org.pl/api"
HEADERS = {"User-Agent": "Mozilla/5.0 (SAOS appellate judgment analysis)"}


@dataclass
class SaosClient:
    """Pobiera wyniki wyszukiwania i szczegóły orzeczeń, używając lokalnego cache JSON."""

    cache_dir: Path
    pause: float = 0.4
    retries: int = 5

    def __post_init__(self) -> None:
        """Sprawdza ustawienia, tworzy katalog cache i przygotowuje sesje dla wątków."""
        if self.pause < 0:
            raise ValueError("pause must not be negative")
        if self.retries < 1:
            raise ValueError("retries must be greater than zero")
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._thread_local = threading.local()

    def _session(self) -> requests.Session:
        """Zwraca sesję HTTP wielokrotnego użytku dla bieżącego wątku."""
        session = getattr(self._thread_local, "session", None)
        if session is None:
            session = requests.Session()
            session.headers.update(HEADERS)
            self._thread_local.session = session
        return session

    def _cache_file(self, url: str, params: dict[str, Any] | None) -> Path:
        cache_key = hashlib.md5(
            (url + json.dumps(params, sort_keys=True)).encode()
        ).hexdigest()
        return self.cache_dir / f"{cache_key}.json"

    def get_cached_json(self, url: str, params: dict[str, Any] | None = None) -> Any:
        """Odczytuje odpowiedź z cache i zgłasza błąd, jeśli jej tam nie ma."""
        cache_file = self._cache_file(url, params)
        if not cache_file.is_file():
            raise FileNotFoundError(f"Cached SAOS response does not exist: {cache_file}")
        return json.loads(cache_file.read_text(encoding="utf-8"))

    def get_json(self, url: str, params: dict[str, Any] | None = None) -> Any:
        """Odczytuje odpowiedź z cache albo pobiera ją, ponawia błędy i zapisuje wynik."""
        cache_file = self._cache_file(url, params)
        if cache_file.exists():
            return json.loads(cache_file.read_text(encoding="utf-8"))

        delay = 1
        last_error: Exception | None = None
        for attempt in range(self.retries):
            try:
                response = self._session().get(url, params=params, timeout=60)
                if response.status_code == 429 or response.status_code >= 500:
                    raise requests.HTTPError(f"status {response.status_code}")
                response.raise_for_status()
                data = response.json()
                temp_file = cache_file.with_name(
                    f"{cache_file.name}.{threading.get_ident()}.tmp"
                )
                temp_file.write_text(
                    json.dumps(data, ensure_ascii=False), encoding="utf-8"
                )
                os.replace(temp_file, cache_file)
                time.sleep(self.pause)
                return data
            except (requests.RequestException, ValueError) as error:
                last_error = error
                print(
                    f"  ! Request failed for {url} ({error}); "
                    f"retrying in {delay}s",
                    flush=True,
                )
                if attempt + 1 < self.retries:
                    time.sleep(delay)
                    delay *= 2

        raise RuntimeError(f"Failed to fetch {url} with parameters {params}") from last_error

    def search(self, **params: Any) -> dict[str, Any]:
        """Wyszukuje orzeczenia przez endpoint wyszukiwania SAOS."""
        return self.get_json(f"{API_URL}/search/judgments", params)

    def judgment(self, judgment_id: int | str) -> dict[str, Any]:
        """Pobiera pełne szczegóły orzeczenia o podanym identyfikatorze."""
        return self.get_json(f"{API_URL}/judgments/{judgment_id}")
