# Security

## Secrets

Never commit a Telegram bot token to this repository, an alert payload, a shell
command, or a log. `telegram-alert configure` stores the token through Python's
`keyring` package, which uses the operating system credential store where one is
available.

If a token is exposed, revoke it immediately with Telegram's BotFather, create a
replacement, and run `telegram-alert configure` again on every device.

## Vulnerability reports

Please report security problems privately through GitHub's security advisory
feature instead of opening a public issue.

