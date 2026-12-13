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

Требуется:
- Python с `fastapi`, `uvicorn[standard]`, `requests`, `pytest`;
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
/  /app.js  /styles.css  /assets/currency/*.png
```

## Структура

```
corepy/          Python-ядро (FastAPI + логика)
  main.py        эндпоинты и статика
  parser.py      разбор текста предмета
  build.py       билд из XML + вердикт по предмету
  advice.py      диагностика и план закупки
  combat.py      разбор урона и живучести
  dev.py         измерение модов, гемов, поддержек
  compare.py     сравнение с эталоном
  trade.py       трейд и цены
  history.py     импорт и история билдов
  baserebuild.py пересборка data/bases.json и gems.json
  pob.py         мост к PoB (через tools/pob_calc.py)
  overlay_app.py окно-оверлей
  psfmt.py       форматирование чисел (NBSP, запятая, banker's rounding)
ui-web/          интерфейс: index.html, app.js, styles.css
tools/           pob_calc.py (Lua-мост), gen-gems.py, fetch_currency.py
tests/           pytest для ядра
assets/currency/ официальные иконки валют из CDN PoE
data/            базы предметов, камни, id статов трейда
```

## Тесты

```
python -m pytest tests -q
```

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
