# PoE2Pawn — советник по билдам Path of Exile 2

Читает билд из Path of Building, считает цифры настоящим движком PoB и отвечает
на практические вопросы: «что не так с билдом», «что купить», «почему умираю»,
«что даст больше всего».

## Запуск

```
run-ui.cmd
```

Ярлык **PoE2Pawn** на рабочем столе делает то же самое: поднимает Python-ядро на
`127.0.0.1:8788` и открывает интерфейс в окне Edge в режиме приложения.

Из исходников напрямую `run-ui.cmd` запускает `python -m corepy.launcher` —
тонкую обёртку точки входа `corepy/desktop/launcher.py`. Только сервер без окна:
`uvicorn corepy.main:app`.

Требуется:
- для работы: Python 3.12, `fastapi`, `uvicorn[standard]`, `requests`;
- для тестов Python: `pytest`, `httpx`, `requirements-dev.txt` (`coverage`, `pytest-cov`, `ruff`);
- для JS-тестов: Node.js/npm (в рантайме UI и exe не нужны);
- установленный Path of Building (PoE 2) — ядро вызывает его Lua напрямую.
  Без PoB `/api/status` работает, а расчётные ручки сообщают об ошибке PoB.

После правок `ui-web`/Python в exe нужна пересборка; в dev-режиме UI виден
после перезагрузки страницы.

## Горячая клавиша

`run-ui.cmd` поднимает ещё и фоновый процесс с глобальными хоткеями
`corepy.hotkey_app`:

1. в игре навести на предмет и нажать **Ctrl+C**;
2. нажать **Ctrl+Shift+D** (предмет);
3. поверх игры появится бейдж с вердиктом и двумя причинами.

Если в буфере не предмет — оверлей так и скажет. Ещё хоткеи: **Ctrl+Shift+O** —
оверлей, **Ctrl+Shift+P** — закрепление. Своего хоткея через аргумент командной
строки нет: аргументы не разбираются.

## Настройки, `config.json` и курс Divine

`config.json` читается слоями: `defaults` → упакованный → пользовательский.
Оба ключа `pobPath`/`pobDir` понимает `corepy/store/config.py`: пользовательский
слой проверяется раньше упакованного; внутри слоя непустой `pobPath` важнее
`pobDir`; поэтому пользовательский `pobDir` важнее упакованного `pobPath`.
При любом сохранении пишется канонический `pobPath`, а `pobDir` переносится
и удаляется из пользовательского файла. Запись идёт только в пользовательскую
папку (`WRITABLE`, в exe — `userdata`), упакованный `config.json` не изменяется;
есть межпроцессная блокировка `config.lock`. Чужие и незнакомые ключи (например,
`triggerMin`/`triggerMax`) сохраняются: их читает Combat, но через API/UI они не
редактируются. Явный `pobPath: null` или `""` в `POST /api/settings` очищает
пользовательское значение.

Курс Divine для интерфейса отдаёт `GET /api/rates` с ответом
`{ok, rate, source, updatedAt}`; `source` — `manual`, `trade-exchange`,
`poe2scout` или `unavailable`. Сеть и конфиг ручка не трогает: ручной `divineRate`
важнее кэша. В диалоге настроек строка `#setRatesHint` показывает «Авто-курс: …»
при открытии и после сохранения; ручной курс важнее автоматического.

## Архитектура

```
Lua (PoB)  →  Python-ядро (corepy, FastAPI)  →  веб-UI (ui-web)  →  Edge --app
                        ↓
                  оверлей поверх игры (tk, click-through)
```

Всё в одном процессе Python: разбор предметов, билд, диагностика, план, разбор
урона, развитие, дерево, цены, импорт и история.

## Эндпоинты

```
GET /api/status                  — живость ядра, {ok, engine, parser}
GET /api/debug-paths             — пути данных и проба записи
GET /api/debug-pob               — диагностика движка PoB
GET /api/settings                — текущие настройки
POST /api/settings                — сохранить настройки (pobPath, league, divineRate)
GET /api/log                     — хвост журнала
POST /api/rebuild                 — пересобрать базы и камни из PoB
POST /api/overlay                 — показать бейдж поверх игры
GET /api/overlay/settings        — настройки оверлея
POST /api/overlay/settings        — переключить оверлей и закрепление
GET /api/build                   — класс, статы, слоты, основной скилл
GET /api/advice                  — капы, пул, проблемы
GET /api/plan                    — план закупки
GET /api/analyze                 — «почему умираю / почему нет урона»
GET /api/moves                   — что конкретно сделать
POST /api/import                  — загрузить билд по коду или пути
GET /api/history                 — история билдов
POST /api/switch                  — переключить билд
POST /api/reload                  — перечитать билд и сбросить кэши
POST /api/item                    — предмет из текста + вердикт
POST /api/is-item                 — проверить, предмет ли это
POST /api/compare-items           — сравнить два предмета
GET /api/applied                 — виртуально надетые предметы
POST /api/apply                   — надеть предмет виртуально
POST /api/unapply                 — снять виртуальный предмет
GET /api/dev                     — что даст мод/гем/поддержка (через PoB)
GET /api/tree                    — узлы дерева (замер каждого)
GET /api/steps                   — пошаговый план
GET /api/economy                 — экономика апгрейдов
GET /api/rates                   — курс Divine {ok, rate, source, updatedAt}
GET /api/advisor                 — советник по бюджету
GET /api/doctor                  — Build Doctor
POST /api/prices                  — цены трейда (кэш на час)
POST /api/compare                 — сравнение с эталоном (XML)
POST /api/whatif                  — примерка изменений
POST /api/ref                     — сравнение с эталоном (код или путь)
GET /                            — index.html
GET /app.js                      — точка входа ES-модулей страницы
GET /js/{name}.js                — модули ui-web/js/
GET /styles.css                  — стили
GET /assets/currency/{name}      — иконки валют
```

Итого: 36 API + 5 статич. = 41 маршрут.

## Структура

Пакеты ядра: `corepy/web/`, `corepy/app/`, `corepy/calc/`, `corepy/engine/`,
`corepy/market/`, `corepy/store/`, `corepy/desktop/`; страница: `ui-web/js/`.

```
corepy/          Python-ядро (FastAPI + логика)
  main.py        точка сборки приложения: create_app, lifespan, обработчик ошибок
  web/           HTTP-слой: роутеры и схемы запросов (36 API + 5 статических маршрутов)
    schemas.py     Pydantic-модели входящих запросов
    routes_system.py  /api/status, /api/settings, /api/log, /api/rebuild, /api/debug-paths, /api/debug-pob
    routes_overlay.py /api/overlay и его настройки
    routes_build.py   /api/build, /api/advice, /api/plan, /api/import, ...
    routes_items.py   /api/item, /api/apply, /api/applied, ...
    routes_growth.py  /api/dev, /api/tree, /api/advisor, /api/doctor, /api/rates, ...
    routes_compare.py /api/compare, /api/whatif, /api/ref
    routes_static.py  /, /app.js, /js/{name}.js, /styles.css, /assets/currency/{name}
  desktop/       запуск, окна, оверлей и хоткей
    launcher.py    запуск ядра, окна и хоткея
    native_window.py нативное окно на WebView2
    overlay_app.py окно-оверлей
    overlay.py     команда запуска оверлея
    hotkey_app.py  глобальная горячая клавиша
  launcher.py    тонкая обёртка точки входа приложения
  overlay_app.py тонкая обёртка точки входа процесса оверлея
  hotkey_app.py  тонкая обёртка точки входа хоткея
  app/           сценарный слой: сервисы и общие зависимости
    context.py     AppContext и create_context()
    session.py     BuildSession: текущий и эффективный билд
    cache.py       HeavyCache: кэш тяжёлых расчётов
    rates.py       курс Divine и лига (RatesService)
    settings.py    настройки пользователя
    builds.py      билд: показ, импорт, история, переключение
    items.py       предметы: разбор, сравнение, виртуальная примерка
    overlay.py     настройки оверлея (config.json)
    diagnostics.py диагностика: советы, разбор, действия
    plans.py       план закупки и пошаговый план
    comparison.py  сравнение с эталоном и примерка изменений
    growth.py      замеры, дерево, экономика апгрейдов, Doctor
    system.py      состояние, диагностика путей, журнал, пересборка
  calc/          расчётный слой
    parser.py      разбор текста предмета
    build.py       билд из XML + вердикт по предмету
    advice.py      диагностика и план закупки
    combat.py      разбор урона и живучести
    itemcompare.py сравнение двух предметов
    psfmt.py       форматирование чисел (NBSP, запятая, banker's rounding)
    importcodes.py импорт билда по коду PoB
    dev.py         измерение модов, гемов, поддержек
    doctor.py      оценка билда 0–100 и топ-3 действия
    economy.py     экономика апгрейдов в Divine
    whatif.py      примерка изменений на копии XML
    compare.py     сравнение с эталоном
    baserebuild.py пересборка data/bases.json и gems.json
    applied.py     XML-часть виртуально надетых предметов
  store/         слой хранения
    paths.py     пути к данным (билды, кэши, логи)
    config.py    единственный владелец config.json: слои, pobPath/pobDir, миграция, config.lock
    applog.py    журнал приложения
    history.py   хранение истории билдов
    applied.py   хранение applied.json (виртуально надетые предметы)
    datasets.py  запись data/bases.json и gems.json
  engine/
    pob.py       мост к PoB (через tools/pob_calc.py)
  market/
    trade.py     трейд и цены
    rates.py     курс Divine (get_rate, status)
ui-web/          интерфейс: index.html, app.js (точка входа ES-модулей страницы),
                 js/ (16 модулей: api, ui, state, browser, tabs, build, analysis,
                 dev, plan, prices, ref, compare, item, dialogs, overlay, demo),
                 styles.css
tools/           pob_calc.py (Lua-мост), fetch_currency.py,
                 fetch_mods.py (dev-скрипт на corepy.calc.parser)
tests/           pytest для ядра и HTTP-слоя
tests-js/        JS-тесты Vitest/jsdom
package.json, package-lock.json, vitest.config.mjs — настройка JS-тестов
requirements-dev.txt — pytest, httpx, coverage, pytest-cov, ruff
docs/            документация, в т.ч. docs/КАК_ЧИТАТЬ_КОД.md и docs/diagrams/PoE2Pawn.drawio
assets/currency/ официальные иконки валют из CDN PoE
data/            базы предметов, камни, id статов трейда
```

## Тесты

Из корня проекта:

```
# Python-тесты ядра и HTTP-слоя (офлайн, без сети, PoB и данных оператора)
python -m pytest tests -q

# JS-тесты Vitest/jsdom (Node.js нужен только для них)
npm.cmd ci          # один раз, если нет node_modules
npm.cmd test
npm.cmd run coverage

# линтер Ruff: правила в pyproject.toml
python -m ruff check .
# только изменённые строки (скрипт лежит в репозитории скилов, не в проекте)
python "<путь к skills>\проекты\scripts\ruff_diff.py" --repo <репозиторий> --base <SHA>

# покрытие Python
python -m coverage run --branch -m pytest tests
python -m coverage report -m
```

На выпуске (15.12.2026, база `d7a9aed`): 1207 Python-тестов и 271 JS-тест; число
печатают команды. Python-тесты проверяют ядро и HTTP-слой, включая golden-снимки
и контракты всех 41 маршрута (36 API + 5 статики). JS-тесты — модули `ui-web/js/`;
покрытие JS — 100% по 17 файлам (`ui-web/app.js` и 16 модулей); общее покрытие
Python — 89% (4117 исполняемых строк / 1382 ветви), не ниже замера перед этапом 4;
`ruff check .` — 0, `ruff_diff` к `6600e4e` — 0. Node.js, Vitest и jsdom — только
для тестов, в runtime UI и exe они не входят.

## Выпуск

Примечания к выпуску — `docs/ВЫПУСК.md`. Выпуск от 15.12.2026 на базе `d7a9aed`
(после гейта 4, этап 5 «Выпуск»).

Что вошло:
- пакеты `corepy/web/`, `corepy/app/`, `corepy/calc/`, `corepy/engine/`,
  `corepy/market/`, `corepy/store/`, `corepy/desktop/`; `main.py` — только сборка
  приложения;
- Б2: `config.json` — слои `defaults` → упакованный → пользовательский,
  `pobPath`/`pobDir` по правилу В4, миграция в `pobPath`, запись только в
  пользовательский конфиг (`WRITABLE`, в exe — `userdata`);
- Б3: `GET /api/rates` и строка `#setRatesHint` в диалоге настроек;
- чистка Ruff до 0 замечаний; golden-снимки и контракты сохранены;
- 1207 Python-тестов, 271 JS-тест, покрытие JS 100% по 17 файлам, покрытие Python
  89% (4117 исполняемых строк / 1382 ветви), 41 маршрут (36 API + 5 статики).

Проверки выпуска: `pytest` — 1207 passed (три прогона, код 0); `npm.cmd test` —
271/271 (29 файлов); `npm.cmd run coverage` — 100% по 17 файлам; `ruff check .` — 0;
`ruff_diff` к `6600e4e` — 0; smoke `/api/status` — 200.
Exe собран в рабочей копии `tools\build-exe.cmd` (PyInstaller onedir, точка входа
`corepy\launcher.py`) и проверен HTTP-smoke без реального PoB/Lua: `/api/status` —
200, статика — 200, `POST /api/rebuild` без PoB → `{ok:false, error,
code:"pob_not_found"}`, упакованные `data/bases.json` и `gems.json` не изменены.
Релизный архив `release\PoE2Pawn-portable-<дата>.zip` (`tools\make-release.ps1 -NoBuild`,
без `userdata`) содержит `ЗАПУСТИТЬ.cmd` и `КАК ПОЛЬЗОВАТЬСЯ.txt`.

Ограничения: реальный PoB/Lua, сеть, тяжёлые расчёты, ручной проход UI и окно в этой
среде не проверялись; ветка `POST /api/rebuild` с установленным PoB не проверялась;
exe и релиз собраны в копии, основной проект `E:\PoE2Pawn` не пересобирался.
Версия не вводится: `FastAPI(version="0.1")` в `corepy/main.py`, `package.json` 1.0.0 —
только dev-обвязка JS-тестов.

## Скорость

Числа в таблице — старый замер до переписывания, на выпуске не перепроверялся.
`/api/dev` считает варианты параллельно в пуле процессов — каждый процесс один раз
загружает PoB, дальше переиспользует его:

| | было | стало |
|---|---|---|
| первый вызов | ~15 с | 8,3 с |
| повторный | ~15 с | 2,1 с |

Покрытие: `pytest` (ядро, golden-снимки, контракты 41 маршрута), JS-тесты Vitest;
покрытие JS — 100% по 17 файлам (`ui-web/app.js` и 16 модулей); Python — 100% нового
и изменённого на этапах переписывания, на этапе Ruff порог не применялся (В3=B),
общее покрытие Python не снизилось — 89% (4117 исполняемых строк / 1382 ветви).

## Бэкап в GitHub

Репозиторий: `https://github.com/BANIK-cyber/PoE2Pawn` (приватный).

Две ветки с разными ролями:

- **`main`** — только проверенный код. Пушится **вручную**, когда этап закончен
  и тесты зелёные.
- **`auto-backup`** — техническая ветка для частых снимков. В неё каждые
  30 минут уходит состояние рабочей папки, даже недоделанное.

`tools\backup.ps1` делает снимок через `git write-tree` + `commit-tree` и пушит
его в `auto-backup`. **Текущая ветка и её история не меняются** — в `main`
ничего не просачивается, локальный HEAD остаётся на месте.

`tools\install-backup-task.ps1` ставит задачу Windows «PoE2Pawn backup»
(каждые 30 минут, с догоняющим запуском).

Посмотреть снимки:

```
git fetch origin auto-backup
git log --oneline origin/auto-backup
```

Восстановить состояние из снимка (не трогая main):

```
git checkout -b restore origin/auto-backup
```

Порядок работы: пишешь код → автобэкап раз в 30 минут страхует → когда этап
готов и `pytest` зелёный, коммитишь и пушишь в `main` вручную.

Восстановление на другой машине:

```
git clone https://github.com/BANIK-cyber/PoE2Pawn
cd PoE2Pawn
run-ui.cmd
```

## История проекта

Изначально это было окно на PowerShell + GDI+ с сервером на `HttpListener`.
Ядро перенесено на Python по модулям, каждый шаг сверялся дифференциальным тестом
(один и тот же вход → одинаковый JSON от старого и нового ядра). После 17 совпавших
проверок PowerShell-слой удалён; он остаётся в истории git (коммиты до `5147b18`),
включая `server/Api.ps1` и `tools/diff/diff_item.py` для повторной сверки.

## Один экземпляр и где лежат данные

Повторный запуск не открывает новое окно: приложение держит мьютекс и поднимает
уже открытое окно (`SetForegroundWindow`). Данные собранного exe живут рядом с
ним — `dist\PoE2Pawn\userdata`, чтобы всё было на одном диске.

## Нативное окно (экспериментально)

По умолчанию окно — это Chrome в режиме приложения: без вкладок и адресной
строки, со своим профилем (свой процесс, поэтому `--app` действительно работает).

Есть и второй путь — нативное окно на WebView2 (pywebview), без Chrome:

```
PoE2Pawn.exe --native
```

или переменная окружения `PAWN_NATIVE=1`. Если WebView2 не заведётся,
приложение само откатится на окно Chrome.

## Управление оверлеем

- `Ctrl+Shift+O` — включить/выключить оверлей;
- `Ctrl+Shift+P` — закрепить (клики проходят в игру) или отпустить (можно тащить мышью,
  позиция запоминается в `config.json`);
- в шапке интерфейса те же переключатели: «оверлей: вкл/выкл» и «закреплён/перетаскивается».
