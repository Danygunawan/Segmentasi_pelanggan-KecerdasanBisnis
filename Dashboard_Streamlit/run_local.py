"""Launcher lokal tunggal untuk Dashboard Zahir ONE Surabaya (Starlette + Uvicorn, loopback 127.0.0.1)."""
from pathlib import Path
import argparse
import os
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser(description='Jalankan Dashboard Zahir ONE Surabaya secara lokal (127.0.0.1).')
    parser.add_argument('--port', type=int, default=int(os.environ.get('DASHBOARD_PORT', '8501')), help='Port lokal (default: 8501)')
    args = parser.parse_args()

    base = Path(__file__).resolve().parent
    env = os.environ.copy()
    env['DASHBOARD_ACCESS_MODE'] = 'local_only'
    env['DASHBOARD_BIND_HOST'] = '127.0.0.1'

    print(f'Dashboard Zahir ONE Surabaya berjalan di http://127.0.0.1:{args.port} (mode lokal loopback)')
    raise SystemExit(
        subprocess.call(
            [sys.executable, '-m', 'uvicorn', 'server:app', '--host', '127.0.0.1', '--port', str(args.port)],
            cwd=base,
            env=env,
        )
    )


if __name__ == '__main__':
    main()
