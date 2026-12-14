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
- Python с `fastapi`, `uvicorn[standard]`, `requests`, `pytest`;
- для тестов HTTP-слоя ещё `httpx`;
- установленный Path of Building (PoE 2) — ядро вызывает его Lua напрямую.

## Горячая клавиша

`run-ui.cmd` поднимает ещё и фоновый процесс с глобальным хоткеем
**Ctrl+Shift+D**:

1. в игре навести на предмет и нажать **Ctrl+C**;
2. нажать **Ctrl+Shift+D**;
3. поверх игры появится бейдж с вердиктом и двумя причинами.

Если в буфере не предмет — оверлей так и скажет. Свой хоткей:

```
python -m corepy.hotkey_app alt+d
```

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
GET  /api/status                  — живость и путь к билду
GET  /api/build                   — класс, статы, слоты, основной скилл
GET  /api/advice                  — капы, пул, проблемы
GET  /api/plan                    — план закупки
GET  /api/analyze                 — «почему умираю / почему нет урона»
GET  /api/dev                     — что даст мод/гем/поддержка (через PoB)
GET  /api/tree                    — узлы дерева (замер каждого)
POST /api/item                    — предмет из текста + вердикт
POST /api/ref                     — сравнение с эталоном (код или путь)
POST /api/prices                  — цены трейда (кэш на час)
POST /api/import                  — загрузить билд по коду или пути
GET  /api/history, POST /api/switch
POST /api/rebuild                 — пересобрать базы и камни из PoB
POST /api/overlay                 — показать бейдж поверх игры
/  /app.js  /js/*.js  /styles.css  /assets/currency/*.png
```

## Структура

```
corepy/          Python-ядро (FastAPI + логика)
  main.py        точка сборки приложения: create_app, lifespan, обработчик ошибок
  web/           HTTP-слой: роутеры и схемы запросов (35 API + 5 статических маршрутов)
    schemas.py     Pydantic-модели входящих запросов
    routes_system.py  /api/status, /api/settings, /api/log, /api/rebuild
    routes_overlay.py /api/overlay и его настройки
    routes_build.py   /api/build, /api/advice, /api/plan, /api/import, ...
    routes_items.py   /api/item, /api/apply, /api/applied, ...
    routes_growth.py  /api/dev, /api/tree, /api/advisor, /api/doctor, ...
    routes_compare.py /api/compare, /api/whatif, /api/ref
    routes_static.py  /, /app.js, /js/*.js, /styles.css, /assets/currency/*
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
    rates.py       курс Divine и лига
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
    config.py    чтение и запись config.json
    applog.py    журнал приложения
    history.py   хранение истории билдов
    applied.py   хранение applied.json (виртуально надетые предметы)
    datasets.py  запись data/bases.json и gems.json
  engine/
    pob.py       мост к PoB (через tools/pob_calc.py)
  market/
    trade.py     трейд и цены
    rates.py     курс Divine
ui-web/          интерфейс: index.html, app.js (точка входа ES-модулей страницы),
                 js/ (16 модулей: api, ui, state, browser, tabs, build, analysis,
                 dev, plan, prices, ref, compare, item, dialogs, overlay, demo),
                 styles.css
tools/           pob_calc.py (Lua-мост), fetch_currency.py,
                 fetch_mods.py (dev-скрипт на corepy.calc.parser)
tests/           pytest для ядра
assets/currency/ официальные иконки валют из CDN PoE
data/            базы предметов, камни, id статов трейда
```

## Тесты

```
python -m pytest tests -q
```

18 проверок: ядро (разбор предметов, билд, диагностика, вердикт, форматирование)
и HTTP-слой (все основные эндпоинты, статика, иконки).

## Скорость

`/api/dev` считает варианты параллельно в пуле процессов — каждый процесс один раз
загружает PoB, дальше переиспользует его:

| | было | стало |
|---|---|---|
| первый вызов | ~15 с | 8,3 с |
| повторный | ~15 с | 2,1 с |

Покрыто: разбор предметов (включая нормальные и не-предметы), русский клиент,
плохие строки, округление как в PowerShell, загрузка билда, диагностика, вердикт.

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
