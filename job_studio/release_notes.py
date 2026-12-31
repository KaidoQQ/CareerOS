"""Plain text bundled with the matching build and covered by the manifest signature."""

# Add changes to the exact target version. A pending build is not a published release.
NEXT_BETA = "0.1.0-beta.4"
HISTORY = {
    NEXT_BETA: {
        "ru": ("Новое: план практики по требованиям вакансий, зарплатные вилки и статистика работодателей, сравнение спроса по периодам и частые сочетания навыков, встроенные источники и обзор технологий по сохранённым вакансиям. Сравните навыки профиля с требованиями и откройте примеры вакансий. В разделе «Вакансии» появился персональный рейтинг. Можно включить обучение "
               "на своих оценках, менять его вес, откатывать и сбрасывать модель.\n"
               "Исправлено: обычные слова с заглавной буквы и названия стран больше не засчитываются "
               "как навыки только из-за написания. Это также уточняет базовую оценку Career-Ops. Из «О CareerOS» можно открыть страницу загрузки беты отдельно от исходного кода."),
        "en": ("New: a practice roadmap based on job requirements, salary ranges and employer statistics. Compare demand across periods and explore common skill pairs. Also included: built-in search sources and technology counts for saved matches. Compare your skills with requirements and open example listings. Enable personal ranking under Vacancies. Rate roles, adjust the influence of "
               "your preferences, roll back a model or reset learning.\n"
               "Fixed: capitalized words and country names no longer count as skills just because "
               "of their spelling. This also improves the Career-Ops requirements comparison. About now opens the beta download page separately from the source archive."),
    },
    "0.1.0-beta.3": {
        "ru": "Новое: проверка обновлений беты, проверка файла перед установкой и установка при выходе.",
        "en": "New: beta update checks, installer verification and installation on exit.",
    },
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
