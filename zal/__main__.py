"""Запуск локального сервиса через Waitress."""
import argparse
from waitress import serve

from . import create_app


def main():
    parser = argparse.ArgumentParser(description="Сервис подбора площадки «Простор»")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--database", help="Отдельный путь к базе SQLite")
    args = parser.parse_args()
    app = create_app({"DATABASE": args.database} if args.database else None)
    print(f"Простор   http://127.0.0.1:{args.port}   Для остановки нажмите Ctrl+C", flush=True)
    serve(app, host="127.0.0.1", port=args.port, threads=8, max_request_body_size=262144)


if __name__ == "__main__":
    main()
