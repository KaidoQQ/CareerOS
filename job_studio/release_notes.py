"""Plain text bundled with the matching build and covered by the manifest signature."""

HISTORY = {
    "0.1.0": {
        "ru": "Проверка обновлений, история версий и установка при выходе. Демо и обучение теперь в «Обзоре».",
        "en": "Update checks, release history and installation on exit. Find the demo and tour on Overview.",
    },
    "0.1.0-beta.1": {
        "ru": "Первый Windows-клиент с локальным хранилищем, переносом профиля и обратной связью.",
        "en": "First Windows client with a local workspace, profile migration and beta feedback.",
    },
}


def notes_for(number):
    return HISTORY.get(number, HISTORY.get(number.partition("-beta.")[0]))
