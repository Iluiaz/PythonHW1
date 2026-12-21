# === ВАРИАНТ ===
# ДЗ2 · вариант для: iliaz
# Журнал трат из общего чата — как есть. Каждая трата делится поровну
# между её участниками. Компания («все») — все люди из ALIASES.
LOG = """
ольга заплатила 9 240 р за билеты на поезд, на всех
Лена: продукты 1 469, на Александра, Михаила, Олю, Петю и Николая
Лена — 570 р, музей, все кроме Коли, Александра, Елены
Александр: шашлык 2 239 р, на Олю, Петра
Миша — 920р, квест, все кроме Елены, Михаила
михаил заплатил 4 210 за ужин, на всех
михаил — 3954.50, боулинг, все кроме Михаила
Миша — 886.50 ₽, лимонад, все кроме Николая
Саша: шашлык 2239, на Ольгу, петю
"""

ALIASES = {
    "александр": "Александр", "саша": "Александр", "александра": "Александр",
    "сашу": "Александр", "саши": "Александр", "sasha": "Александр",
    "елена": "Елена", "лена": "Елена", "елену": "Елена", "лену": "Елена",
    "елены": "Елена", "лены": "Елена", "lena": "Елена",
    "михаил": "Михаил", "миша": "Михаил", "михаила": "Михаил",
    "мишу": "Михаил", "миши": "Михаил", "misha": "Михаил",
    "николай": "Николай", "коля": "Николай", "николая": "Николай",
    "колю": "Николай", "коли": "Николай", "kolya": "Николай",
    "ольга": "Ольга", "оля": "Ольга", "ольгу": "Ольга", "олю": "Ольга",
    "ольги": "Ольга", "оли": "Ольга", "olya": "Ольга",
    "пётр": "Пётр", "петр": "Пётр", "петя": "Пётр", "петра": "Пётр",
    "петю": "Пётр", "пети": "Пётр", "petya": "Пётр",
}
# === КОНЕЦ ВАРИАНТА ===

import re
from collections import defaultdict
from decimal import Decimal, InvalidOperation


def _normalise(text):
    """Нормализация для поиска имён: нижний регистр и ё -> е."""
    return text.casefold().replace("ё", "е")


# Нормализованные псевдонимы, отсортированные по длине:
# длинные варианты проверяются раньше коротких.
_NORMALISED_ALIASES = {
    _normalise(alias): person for alias, person in ALIASES.items()
}
_ALIAS_PATTERN = re.compile(
    r"(?<![а-яa-z])(" +
    "|".join(
        re.escape(alias)
        for alias in sorted(_NORMALISED_ALIASES, key=len, reverse=True)
    ) +
    r")(?![а-яa-z])",
    re.IGNORECASE,
)

_AMOUNT_PATTERN = re.compile(
    r"(?<!\w)(\d[\d\s]*(?:[.,]\d{1,2})?)(?=\s*(?:₽|р\b|руб\w*|$|[,]))",
    re.IGNORECASE,
)


def _find_people(text):
    """Найти уникальных людей в тексте в порядке первого появления."""
    found = []
    seen = set()
    normalized = _normalise(text)
    for match in _ALIAS_PATTERN.finditer(normalized):
        person = _NORMALISED_ALIASES[match.group(1)]
        if person not in seen:
            found.append(person)
            seen.add(person)
    return found


def _parse_amount(line):
    """Извлечь сумму из строки и вернуть Decimal."""
    match = _AMOUNT_PATTERN.search(line)
    if not match:
        # Запасной вариант: сумма может быть указана без обозначения валюты
        # (например, «михаил заплатил 4 210 за ужин»).
        candidates = re.findall(r"(?<!\w)\d[\d ]*(?:[.,]\d{1,2})?", line)
        candidates = [c.strip() for c in candidates if c.strip()]
        if not candidates:
            raise ValueError(f"Не удалось найти сумму: {line}")
        raw = candidates[0]
    else:
        raw = match.group(1)

    raw = raw.replace(" ", "").replace(",", ".")
    try:
        amount = Decimal(raw)
    except InvalidOperation as error:
        raise ValueError(f"Некорректная сумма в строке: {line}") from error

    if amount < 0:
        raise ValueError("Сумма траты не может быть отрицательной.")
    return amount


def _parse_payer(line):
    """Определить плательщика по началу строки."""
    start = re.split(r"\s*(?::|—|–)\s*|\s+заплатил[аи]?\b", line, maxsplit=1,
                     flags=re.IGNORECASE)[0]
    people = _find_people(start)
    if not people:
        raise ValueError(f"Не удалось определить плательщика: {line}")
    return people[0]


def _parse_participants(line):
    """Определить участников траты по фрагменту после описания суммы."""
    lower = _normalise(line)

    # Вариант «все кроме ...».
    except_match = re.search(r"все\s+кроме\s+(.+)$", lower, re.IGNORECASE)
    if except_match:
        excluded = set(_find_people(except_match.group(1)))
        return [person for person in dict.fromkeys(ALIASES.values())
                if person not in excluded]

    # Вариант «на всех».
    if re.search(r"на\s+всех\b", lower):
        return list(dict.fromkeys(ALIASES.values()))

    # Вариант «на Олю, Петра ...».
    on_match = re.search(r"\bна\s+(.+)$", lower, re.IGNORECASE)
    if on_match:
        people = _find_people(on_match.group(1))
        if people:
            return people

    raise ValueError(f"Не удалось определить участников траты: {line}")


def parse_log(log_text=LOG):
    """Разобрать журнал и вернуть список трат."""
    expenses = []
    for line_number, raw_line in enumerate(log_text.splitlines(), start=1):
        line = raw_line.strip()
        if not line:
            continue

        payer = _parse_payer(line)
        amount = _parse_amount(line)
        participants = _parse_participants(line)

        if not participants:
            raise ValueError(f"В строке {line_number} не указаны участники.")
        expenses.append({
            "line": line_number,
            "payer": payer,
            "amount": amount,
            "participants": participants,
        })
    return expenses


def calculate_balances(expenses):
    """
    Рассчитать баланс каждого человека.
    Положительный баланс означает, что человеку должны вернуть деньги;
    отрицательный — что он должен заплатить.
    """
    balances = defaultdict(Decimal)

    for expense in expenses:
        payer = expense["payer"]
        amount = expense["amount"]
        participants = expense["participants"]

        balances[payer] += amount
        share = amount / Decimal(len(participants))
        for person in participants:
            balances[person] -= share

    # Возвращаем всех людей, даже если итоговый баланс равен нулю.
    return {
        person: balances[person]
        for person in dict.fromkeys(ALIASES.values())
    }


def main():
    try:
        expenses = parse_log()
        balances = calculate_balances(expenses)

        print("Разобранные траты:")
        for expense in expenses:
            share = expense["amount"] / Decimal(len(expense["participants"]))
            participants = ", ".join(expense["participants"])
            print(
                f"- {expense['payer']}: {expense['amount']:.2f} ₽; "
                f"участники: {participants}; доля: {share:.2f} ₽"
            )

        print("\nИтоговый баланс:")
        for person, balance in sorted(balances.items()):
            if balance > 0:
                status = "получит"
            elif balance < 0:
                status = "должен"
            else:
                status = "всё в ноль"
            print(f"{person}: {balance:+.2f} ₽ ({status})")
    except ValueError as error:
        print(f"Ошибка при разборе журнала: {error}")


if __name__ == "__main__":
    main()