"""Map field labels to verified answers without browser or storage access."""
import re


def normal(text):
    return (
        re.sub(r"\s+", " ", str(text).lower().replace("*", "").replace("_", " "))
        .strip()
        .rstrip(":")
    )


def confirmed_answers(person):
    return {normal(k): v for k, v in person.get("answers", {}).items()}


def answer_for(field, person, draft, *, confirmed=None):
    label = normal(field["label"])
    if field.get("type") in ("checkbox", "radio"):
        # A saved label, even an exact match, never authorizes a choice.
        return None
    custom = confirmed if confirmed is not None else confirmed_answers(person)
    if label in custom:
        return custom[label]
    mapping = {
        "first_name": ("first name", "firstname", "given name", "imię", "name"),
        "last_name": ("last name", "lastname", "surname", "family name", "nazwisko"),
        "email": ("email", "e-mail", "email address", "adres e-mail"),
        "phone": (
            "phone",
            "phone number",
            "phone numbers",
            "telephone",
            "telefon",
            "numer telefonu",
            "telefon kontaktowy",
            "contact phone",
        ),
        "city": ("city", "location", "miasto", "miejsce zamieszkania"),
        "country": ("country", "country of residence", "kraj"),
        "github": ("github", "github url", "github profile"),
        "linkedin": (
            "linkedin",
            "linkedin url",
            "linkedin profile",
            "link to linkedin account",
        ),
        "notice": (
            "notice period",
            "okres wypowiedzenia",
            "availability",
            "dostępność",
        ),
    }
    if label in (
        "full name",
        "first and last name",
        "enter your first and last name",
        "name and surname",
        "imię i nazwisko",
        "your name",
    ):
        return (person["first_name"] + " " + person["last_name"]).strip()
    if label == "introduce yourself (linkedin/github links)":
        links = [person[key] for key in ("github", "linkedin") if person.get(key) and person[key] not in draft]
        return "\n".join([draft, *links]).strip()
    if label in ("i want to attach my cv", "attach my cv"):
        return True
    if label in (
        "cover letter",
        "message",
        "yourmessage",
        "your message",
        "enter your message",
        "your message to the employer",
        "message to the employer",
        "list motywacyjny",
        "wiadomość",
    ):
        return draft
    if "okres wypowiedzenia" in label or "notice period" in label:
        if person.get("notice") in (
            "1 month",
            "1 miesiąc",
            "1 miesiac",
        ) and "Month" in field.get("options", []):
            return "Month"
        return person.get("notice")
    if "oczekiwania finansowe" in label or "salary expectation" in label:
        return (
            re.search(r"\d+", person.get("salary_expectation", "")).group()
            if field.get("type") == "number"
            and re.search(r"\d+", person.get("salary_expectation", ""))
            else person.get("salary_expectation")
        )
    if "modelu hybrydowym" in label or "hybrid work" in label:
        return person.get("hybrid_availability")
    for key, labels in mapping.items():
        if label in labels:
            return person.get(key)
    return None
