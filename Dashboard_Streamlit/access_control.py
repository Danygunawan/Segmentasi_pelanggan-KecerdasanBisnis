"""Kontrol akses fail-closed untuk server web Zahir ONE; tidak ada data privat sebelum otorisasi."""
from __future__ import annotations

import os
import tomllib
from pathlib import Path
from typing import Any

LOOPBACK_HOSTS = {'127.0.0.1', 'localhost', '::1'}


def access_decision(mode, address, logged_in=False, subject='', issuer='', allowed=(), expected_issuer=''):
    if mode == 'local_only':
        return 'allowed' if address in LOOPBACK_HOSTS else 'blocked_local'
    if mode != 'oidc' or not expected_issuer or not allowed:
        return 'unconfigured'
    if not logged_in:
        return 'login_required'
    return 'allowed' if issuer == expected_issuer and subject in allowed else 'denied'


def load_oidc_settings(base: Path) -> dict[str, Any]:
    """Baca konfigurasi OIDC dari secrets.toml atau environment variable tanpa memaksa keberadaan secrets."""
    secrets_path = base / '.streamlit' / 'secrets.toml'
    auth: dict[str, Any] = {}
    access: dict[str, Any] = {}
    if secrets_path.is_file():
        try:
            raw = tomllib.loads(secrets_path.read_text(encoding='utf-8'))
            auth = dict(raw.get('auth', {}))
            access = dict(raw.get('access', {}))
        except Exception:
            auth, access = {}, {}

    # Environment variable dapat menimpa bila disediakan oleh host
    env_map = {
        'redirect_uri': 'OIDC_REDIRECT_URI',
        'cookie_secret': 'OIDC_COOKIE_SECRET',
        'client_id': 'OIDC_CLIENT_ID',
        'client_secret': 'OIDC_CLIENT_SECRET',
        'server_metadata_url': 'OIDC_SERVER_METADATA_URL',
    }
    for key, env_name in env_map.items():
        if os.environ.get(env_name, '').strip():
            auth[key] = os.environ[env_name].strip()

    if os.environ.get('OIDC_EXPECTED_ISSUER', '').strip():
        access['expected_issuer'] = os.environ['OIDC_EXPECTED_ISSUER'].strip()
    if os.environ.get('OIDC_ALLOWED_SUBJECTS', '').strip():
        access['allowed_subjects'] = [s.strip() for s in os.environ['OIDC_ALLOWED_SUBJECTS'].split(',') if s.strip()]

    required_auth = ['redirect_uri', 'cookie_secret', 'client_id', 'client_secret', 'server_metadata_url']
    configured = all(str(auth.get(k, '')).strip() for k in required_auth)
    allowed_subjects = [str(s).strip() for s in access.get('allowed_subjects', []) if str(s).strip()]
    expected_issuer = str(access.get('expected_issuer', '')).strip()

    return {
        'configured': bool(configured and allowed_subjects and expected_issuer),
        'auth': auth,
        'allowed_subjects': allowed_subjects,
        'expected_issuer': expected_issuer,
    }


def evaluate_request_access(base: Path, bind_host: str, client_host: str | None, session: dict | None = None) -> tuple[str, dict[str, Any]]:
    """Evaluasi keputusan akses untuk satu permintaan HTTP secara fail-closed."""
    mode = os.environ.get('DASHBOARD_ACCESS_MODE', 'oidc').strip()
    if mode == 'local_only':
        # Wajib loopback baik pada alamat bind server maupun alamat klien (kecuali testclient internal)
        effective_client = client_host or ''
        client_ok = effective_client in LOOPBACK_HOSTS or effective_client == 'testclient'
        bind_ok = bind_host in LOOPBACK_HOSTS
        decision = access_decision(mode, bind_host if (bind_ok and client_ok) else '0.0.0.0')
        return decision, {'mode': mode, 'authorized_internal': decision == 'allowed'}

    settings = load_oidc_settings(base)
    if not settings['configured']:
        return 'unconfigured', {'mode': mode, 'authorized_internal': False}

    sess = session or {}
    user = sess.get('oidc_user') or {}
    logged_in = bool(user.get('sub'))
    decision = access_decision(
        mode='oidc',
        address=bind_host,
        logged_in=logged_in,
        subject=str(user.get('sub', '')),
        issuer=str(user.get('iss', '')),
        allowed=settings['allowed_subjects'],
        expected_issuer=settings['expected_issuer'],
    )
    return decision, {
        'mode': mode,
        'authorized_internal': decision == 'allowed',
        'settings': settings,
    }
