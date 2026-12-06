# Размещение на PythonAnywhere

Для сетевого размещения используется Flask и WSGI. Никаких внешних серверов базы данных, платных ключей или сетевых API для работы моделей не требуется. На бесплатном тарифе размещается одно веб-приложение. Бесплатное приложение периодически продлевается в панели Web.

## 1. Загрузка проекта

В консоли Bash PythonAnywhere:

```bash
git clone https://github.com/huthstarskiy/education-quality-analytics.git
cd education-quality-analytics
```

Если используется полученный архив, распакуйте его через Files или Bash вместо клонирования. Проверьте наличие `experiment/models/model1.joblib`, `experiment/data/model_data.csv.gz` и `experiment/experiment_settings.json`. Большие необработанные файлы Parquet нужны для воспроизведения исследования, но не для работы веб-приложения. На бесплатном тарифе их переносить необязательно.

## 2. Окружение

Выберите актуальный системный образ с Python 3.13 (Account → System image). Далее:

```bash
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install --no-cache-dir -r requirements.txt
python main.py --init-only
```

Версии scikit-learn, NumPy, pandas, SciPy и joblib закреплены для совместимости с сохраненными моделями. Не устанавливайте весь набор библиотек Google Colab в серверное окружение; оно не требуется для приложения. При наличии лимита диска проверяйте `du -sh .venv .git experiment instance`; удалять можно только собственный кэш установки, не рабочие файлы моделей.

## 3. Создание приложения

На вкладке Web выберите Add a new web app → Manual configuration → Python 3.13. В полях Source code и Working directory укажите каталог проекта. В поле Virtualenv укажите путь к `.venv` в каталоге проекта.

Откройте WSGI configuration file и настройте его (замените `USERNAME` на имя учетной записи PythonAnywhere):

```python
import os
import sys

path = '/home/USERNAME/education-quality-analytics'
if path not in sys.path:
    sys.path.insert(0, path)

os.environ['EDUQUALITY_INSTANCE'] = '/home/USERNAME/eduquality-instance'
os.environ['EDUQUALITY_DEMO'] = '0'
os.environ['EDUQUALITY_HTTPS'] = '1'
os.environ['EDUQUALITY_ADMIN_PASSWORD'] = 'REPLACE_WITH_STRONG_PASSWORD'

from eduquality import create_app
application = create_app()
```

Задайте собственный пароль до первого запуска. Не сохраняйте этот файл и пароль в GitHub. Базу рабочего размещения создавайте отдельно от локальной демонстрационной базы. Ключ сессий создается автоматически в каталоге экземпляра и сохраняется между перезапусками. При желании задайте `EDUQUALITY_SECRET_KEY` из защищенного окружения.

На вкладке Web нажмите Reload. Откройте выданный HTTPS-адрес. Войдите под `admin` с заданным паролем, создайте учетные записи аналитика и наблюдателя в разделе администрирования.

## 4. Контроль

- `/health` возвращает `status: ok`.
- Обзор: 55,92 балла и 15 716 студентов за 2025 год для головной организации.
- Прогноз основной модели на 2026 год: 75,84% для Москвы, пять вычисленных прогнозов из шести организаций.
- Для загрузки данных по ссылке требуется доступ бесплатного тарифа к `raw.githubusercontent.com`; при ограничении сети используйте загрузку локального файла.
- Сохраненные расчеты и новые модели располагаются в каталоге `EDUQUALITY_INSTANCE`, вне Git-репозитория.

Документация: [Flask deployment](https://help.pythonanywhere.com/pages/Flask/), [версии Python](https://help.pythonanywhere.com/pages/PythonVersions/), [бесплатный тариф](https://help.pythonanywhere.com/pages/FreeAccountsFeatures/), [SQLite](https://help.pythonanywhere.com/pages/KindsOfDatabases/).
