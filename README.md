# Telegram Alert Bus

Небольшой одноразовый sender для доставки результатов локальных мониторингов в
Telegram. Он запускается только при появлении алёрта, отправляет сообщение и
завершается — фонового процесса и постоянного потребления памяти нет.

## Возможности

- принимает один строго валидируемый JSON-алёрт;
- добавляет имя текущего устройства из локальной конфигурации;
- хранит bot token через системное хранилище секретов (`keyring`);
- повторяет временно неудавшуюся отправку два раза;
- разделяет длинные алёрты на несколько Telegram-сообщений;
- использует только plain text, поэтому текст мониторинга не требует экранирования;
- возвращает разные exit codes для ошибок входа, конфигурации и Telegram.

Это MVP без очереди, архива и дедупликации. Если Telegram остаётся недоступен
после повторов, алёрт теряется, а sender завершает работу с ненулевым exit code.

## Установка на Windows

После клонирования репозитория откройте PowerShell в его каталоге и выполните
одну команду:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\install.ps1
```

Bootstrap-скрипт:

1. найдёт Python 3.11 или новее;
2. если Python отсутствует, установит Python 3.13 для текущего пользователя через
   `winget`;
3. создаст изолированное окружение `.venv`;
4. установит sender и все его зависимости из `pyproject.toml`.

`package.json` этому проекту не нужен: он используется в Node.js-проектах. Для
Python ту же роль выполняет `pyproject.toml`, а зависимости устанавливает `pip`.

Если автоматическая установка Python невозможна, скрипт сообщит об этом и даст
ссылку на официальный установщик.

Установщик явно использует основной источник `winget` и не обращается к
Microsoft Store. Это позволяет устанавливать Python на машинах, где источник
`msstore` недоступен или заблокирован политиками сети.

## Ручная установка

Требуется Python 3.11 или новее.

```powershell
git clone https://github.com/theEvgene/telegram-alert-bus.git
cd telegram-alert-bus
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install .
```

На Linux/macOS:

```bash
source .venv/bin/activate
python -m pip install .
```

## Настройка устройства

```powershell
telegram-alert configure --device "home-pc" --chat-id "123456789"
```

Команда запросит Telegram bot token без отображения введённых символов. Имя
устройства и `chat_id` попадут в локальный `config.json`, а token будет передан
системному хранилищу секретов. В Windows `keyring` использует Windows Credential
Manager.

В некоторых консолях Windows `Ctrl+V` передаётся скрытому prompt как управляющий
символ, а не как команда вставки. Вставляйте token правой кнопкой мыши или через
`Shift+Insert`. Sender проверяет формат token до сохранения и отклоняет ошибочный
ввод, не изменяя существующую конфигурацию.

Проверить несекретную часть конфигурации:

```powershell
telegram-alert show-config
```

## Формат алёрта

Мониторинг передаёт ровно четыре поля:

```json
{
  "monitor_id": "web-updates",
  "status": "warning",
  "observed_at": "2026-07-02T18:30:00+03:00",
  "message": "Three monitored pages have changed."
}
```

Допустимые статусы: `info`, `success`, `warning`, `error`. `observed_at` должен
содержать часовой пояс. Поле `device` передавать нельзя: sender добавляет его из
конфигурации текущей машины. Перед выводом sender переводит время в московский
часовой пояс (UTC+3) и форматирует его как `HH:mm dd.MM.yyyy`.

## Отправка

Из файла:

```powershell
telegram-alert send --file .\examples\alert.json
```

С явным bot token, не обращаясь к системному хранилищу секретов:

```powershell
telegram-alert send --file .\examples\alert.json --bot-token "123456789:AA..."
```

Если `--bot-token` передан, он имеет приоритет над token из Windows Credential
Manager. Без параметра sender работает как раньше и загружает token из системного
хранилища.

Непосредственно из другого процесса через стандартный ввод:

```powershell
python .\my-monitor.py | telegram-alert send
```

Мониторинг должен напечатать в стандартный вывод только JSON. Служебные логи
следует печатать в стандартный поток ошибок (`stderr`).

## Exit codes

| Код | Значение |
| ---: | --- |
| `0` | Алёрт отправлен |
| `2` | Некорректный JSON или поля алёрта |
| `3` | Отсутствует или повреждена конфигурация/секрет |
| `4` | Telegram окончательно отклонил запрос |
| `5` | Сеть или Telegram недоступны после повторов |
| `10` | Неожиданная внутренняя ошибка |

## Архитектура

```text
cli.py          ввод JSON и команды configure/send
models.py       контракт и валидация данных
config.py       несекретная конфигурация машины
secrets.py      системное хранилище bot token
formatter.py    представление и разбиение сообщений
telegram.py     Telegram Bot API и retry
service.py      координация независимых компонентов
```

Компоненты связываются через небольшие интерфейсы, поэтому secret store,
форматирование или Telegram transport можно вынести в отдельную программу без
переписывания контракта алёрта.

## Разработка

```powershell
python -m pip install -e ".[dev]"
python -m ruff check .
python -m pytest
```

Тесты не обращаются к Telegram и не требуют настоящего bot token.

## Лицензия

MIT


## Agent-First Workflows (`feat/6`)

- **Machine-readable help**: `telegram-alert --help-json` or `telegram-alert send --help-json`
- **Compact headerless delivery with safe links**: `telegram-alert send --compact --json`
- **Dry-run validation**: `telegram-alert send --compact --dry-run --json`
- **Verified config state**: `telegram-alert show-config --json`
- **Minimal affected tests**: `python scripts/select_affected_tests.py --base main`
