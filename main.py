"""Точка входа локального запуска и развертывания на PythonAnywhere."""

import argparse

from eduquality import create_app


def main():
    parser = argparse.ArgumentParser(description="EduQuality Analytics")
    parser.add_argument("--host", default="127.0.0.1", help="Адрес сервера")
    parser.add_argument("--port", type=int, default=8000, help="Порт веб-приложения")
    parser.add_argument("--init-only", action="store_true", help="Создать и проверить базу данных без запуска сервера")
    args = parser.parse_args()
    app = create_app()
    if args.init_only:
        db = app.extensions["eduquality_db"]
        print("База данных готова" if db.integrity() else "Ошибка целостности базы")
        return
    from waitress import serve
    print(f"EduQuality Analytics: http://{args.host}:{args.port}")
    serve(app, host=args.host, port=args.port, threads=4)


if __name__ == "__main__":
    main()
