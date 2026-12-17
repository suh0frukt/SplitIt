import asyncio
from pathlib import Path
from aiogram import Bot, Dispatcher, F
from aiogram.types import Message, CallbackQuery
from aiogram.filters import CommandStart
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.utils.keyboard import InlineKeyboardBuilder


TOKEN = Path(__file__).with_name("token.txt").read_text(encoding="utf-8-sig").strip()


bot = Bot(token=TOKEN)
dp = Dispatcher(storage=MemoryStorage())

data = {}


def get_chat_data(chat_id):
    if chat_id not in data:
        data[chat_id] = {
            "people": [],
            "expenses": []
        }
    return data[chat_id]


def main_menu():
    kb = InlineKeyboardBuilder()
    kb.button(text="➕ Добавить участника", callback_data="menu_add_person")
    kb.button(text="💸 Добавить расход", callback_data="menu_add_expense")
    kb.button(text="📜 История", callback_data="menu_history")
    kb.button(text="🚀 Рассчитать", callback_data="menu_calculate")
    kb.button(text="ℹ️ О программе", callback_data="menu_about_program")
    kb.button(text="👨‍💻 Об авторах", callback_data="menu_authors")
    kb.button(text="🗑️ Сброс", callback_data="menu_reset")
    kb.adjust(1)
    return kb.as_markup()


class AddPerson(StatesGroup):
    name = State()


class AddExpense(StatesGroup):
    payer = State()
    desc = State()
    amount = State()
    for_whom = State()


@dp.message(CommandStart())
async def start(message: Message):
    await message.answer(
        "💰 <b>Split-It Bot</b>\n\n"
        "Умный Telegram-бот для расчёта совместных расходов.\n\n"
        "Возможности:\n"
        "• добавление участников;\n"
        "• запись расходов;\n"
        "• выбор плательщика;\n"
        "• выбор участников, на которых делится расход;\n"
        "• автоматический расчёт долгов;\n"
        "• просмотр истории расходов.\n\n"
        "Выберите действие:",
        reply_markup=main_menu(),
        parse_mode="HTML"
    )


@dp.callback_query(F.data == "back_to_menu")
async def back_to_menu(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.answer("Главное меню:", reply_markup=main_menu())
    await callback.answer()


@dp.callback_query(F.data == "menu_add_person")
async def add_person_start(callback: CallbackQuery, state: FSMContext):
    await state.set_state(AddPerson.name)
    await callback.message.answer("Введите имя участника:")
    await callback.answer()


@dp.message(AddPerson.name)
async def add_person_finish(message: Message, state: FSMContext):
    chat = get_chat_data(message.chat.id)
    name = message.text.strip()

    if not name:
        await message.answer("Имя не должно быть пустым.")
        return

    if name in chat["people"]:
        await message.answer("Такой участник уже есть.", reply_markup=main_menu())
        await state.clear()
        return

    chat["people"].append(name)
    await state.clear()

    await message.answer(
        f"✅ Участник добавлен: {name}",
        reply_markup=main_menu()
    )


@dp.callback_query(F.data == "menu_add_expense")
async def add_expense_start(callback: CallbackQuery, state: FSMContext):
    chat = get_chat_data(callback.message.chat.id)

    if not chat["people"]:
        await callback.message.answer(
            "Сначала добавьте участников.",
            reply_markup=main_menu()
        )
        await callback.answer()
        return

    kb = InlineKeyboardBuilder()

    for person in chat["people"]:
        kb.button(text=person, callback_data=f"payer:{person}")

    kb.button(text="⬅️ Назад", callback_data="back_to_menu")
    kb.adjust(1)

    await state.set_state(AddExpense.payer)
    await callback.message.answer("Кто платил?", reply_markup=kb.as_markup())
    await callback.answer()


@dp.callback_query(AddExpense.payer, F.data.startswith("payer:"))
async def select_payer(callback: CallbackQuery, state: FSMContext):
    payer = callback.data.split(":", 1)[1]

    await state.update_data(payer=payer)
    await state.set_state(AddExpense.desc)

    await callback.message.answer("На что потратили? Например: ресторан, такси, продукты")
    await callback.answer()


@dp.message(AddExpense.desc)
async def enter_desc(message: Message, state: FSMContext):
    desc = message.text.strip()

    if not desc:
        desc = "Без названия"

    await state.update_data(desc=desc)
    await state.set_state(AddExpense.amount)

    await message.answer("Введите сумму:")


@dp.message(AddExpense.amount)
async def enter_amount(message: Message, state: FSMContext):
    try:
        amount = float(message.text.replace(",", "."))
    except ValueError:
        await message.answer("Ошибка: введите сумму числом.")
        return

    if amount <= 0:
        await message.answer("Сумма должна быть больше нуля.")
        return

    await state.update_data(amount=amount, selected=[])

    chat = get_chat_data(message.chat.id)

    kb = InlineKeyboardBuilder()

    for person in chat["people"]:
        kb.button(text=f"⬜ {person}", callback_data=f"toggle:{person}")

    kb.button(text="✅ Готово", callback_data="done_for_whom")
    kb.button(text="⬅️ Назад", callback_data="back_to_menu")
    kb.adjust(1)

    await state.set_state(AddExpense.for_whom)

    await message.answer(
        "На кого делим расход?\n\n"
        "Нажмите на участников, затем «Готово».",
        reply_markup=kb.as_markup()
    )


@dp.callback_query(AddExpense.for_whom, F.data.startswith("toggle:"))
async def toggle_person(callback: CallbackQuery, state: FSMContext):
    person = callback.data.split(":", 1)[1]

    current = await state.get_data()
    selected = current.get("selected", [])

    if person in selected:
        selected.remove(person)
    else:
        selected.append(person)

    await state.update_data(selected=selected)

    chat = get_chat_data(callback.message.chat.id)

    kb = InlineKeyboardBuilder()

    for p in chat["people"]:
        mark = "✅" if p in selected else "⬜"
        kb.button(text=f"{mark} {p}", callback_data=f"toggle:{p}")

    kb.button(text="✅ Готово", callback_data="done_for_whom")
    kb.button(text="⬅️ Назад", callback_data="back_to_menu")
    kb.adjust(1)

    await callback.message.edit_reply_markup(reply_markup=kb.as_markup())
    await callback.answer()


@dp.callback_query(AddExpense.for_whom, F.data == "done_for_whom")
async def finish_expense(callback: CallbackQuery, state: FSMContext):
    state_data = await state.get_data()

    payer = state_data.get("payer")
    desc = state_data.get("desc")
    amount = state_data.get("amount")
    selected = state_data.get("selected", [])

    if not selected:
        await callback.answer(
            "Выберите хотя бы одного участника.",
            show_alert=True
        )
        return

    chat = get_chat_data(callback.message.chat.id)

    chat["expenses"].append({
        "payer": payer,
        "amount": amount,
        "for_whom": selected,
        "desc": desc
    })

    await state.clear()

    await callback.message.answer(
        "✅ Расход добавлен:\n\n"
        f"Описание: {desc}\n"
        f"Платил: {payer}\n"
        f"Сумма: {amount} руб.\n"
        f"Делим на: {', '.join(selected)}",
        reply_markup=main_menu()
    )

    await callback.answer()


@dp.callback_query(F.data == "menu_history")
async def history(callback: CallbackQuery):
    chat = get_chat_data(callback.message.chat.id)

    if not chat["expenses"]:
        await callback.message.answer(
            "История расходов пустая.",
            reply_markup=main_menu()
        )
        await callback.answer()
        return

    text = "📜 <b>История расходов:</b>\n\n"

    for e in chat["expenses"]:
        parts = ", ".join(e["for_whom"])
        text += (
            f"• <b>{e['desc']}</b>\n"
            f"  Сумма: {e['amount']} руб.\n"
            f"  Платил: {e['payer']}\n"
            f"  На кого: {parts}\n\n"
        )

    await callback.message.answer(
        text,
        reply_markup=main_menu(),
        parse_mode="HTML"
    )
    await callback.answer()


@dp.callback_query(F.data == "menu_calculate")
async def calculate(callback: CallbackQuery):
    chat = get_chat_data(callback.message.chat.id)

    people = chat["people"]
    expenses = chat["expenses"]

    if not people:
        await callback.message.answer(
            "Сначала добавьте участников.",
            reply_markup=main_menu()
        )
        await callback.answer()
        return

    if not expenses:
        await callback.message.answer(
            "Сначала добавьте хотя бы один расход.",
            reply_markup=main_menu()
        )
        await callback.answer()
        return

    balances = {p: 0.0 for p in people}

    for exp in expenses:
        payer = exp["payer"]
        amount = exp["amount"]
        for_whom = exp["for_whom"]

        balances[payer] += amount
        share = amount / len(for_whom)

        for p in for_whom:
            balances[p] -= share

    text = "🚀 <b>Расчёт долгов</b>\n\n"

    text += "📊 <b>Балансы:</b>\n"

    for name, balance in balances.items():
        text += f"{name}: {round(balance, 2)} руб.\n"

    text += "\n💸 <b>Кто кому должен:</b>\n"

    debtors = sorted(
        [[name, balance] for name, balance in balances.items() if balance < -0.01],
        key=lambda x: x[1]
    )

    creditors = sorted(
        [[name, balance] for name, balance in balances.items() if balance > 0.01],
        key=lambda x: x[1],
        reverse=True
    )

    count = 0
    i, j = 0, 0

    while i < len(debtors) and j < len(creditors):
        debtor_name, debtor_amount = debtors[i]
        creditor_name, creditor_amount = creditors[j]

        payment = min(-debtor_amount, creditor_amount)

        text += f"💸 {debtor_name} → {creditor_name}: {round(payment, 2)} руб.\n"

        debtors[i][1] += payment
        creditors[j][1] -= payment

        if abs(debtors[i][1]) < 0.01:
            i += 1

        if abs(creditors[j][1]) < 0.01:
            j += 1

        count += 1

    if count == 0:
        text += "Все расчёты закрыты в ноль.\n"

    await callback.message.answer(
        text,
        reply_markup=main_menu(),
        parse_mode="HTML"
    )
    await callback.answer()


@dp.callback_query(F.data == "menu_about_program")
async def about_program(callback: CallbackQuery):
    await callback.message.answer(
        "ℹ️ <b>О программе</b>\n\n"
        "Split-It Bot — это Telegram-бот для удобного расчёта совместных расходов.\n\n"
        "<b>Инструкция:</b>\n"
        "1. Нажмите «Добавить участника».\n"
        "2. Введите имя участника.\n"
        "3. Добавьте всех участников.\n"
        "4. Нажмите «Добавить расход».\n"
        "5. Выберите, кто оплатил расход.\n"
        "6. Введите описание траты.\n"
        "7. Введите сумму.\n"
        "8. Выберите участников, на которых делится расход.\n"
        "9. Нажмите «Рассчитать».\n\n"
        "Кнопка «История» показывает все расходы.\n"
        "Кнопка «Сброс» удаляет всех участников и расходы.",
        reply_markup=main_menu(),
        parse_mode="HTML"
    )
    await callback.answer()


@dp.callback_query(F.data == "menu_authors")
async def authors(callback: CallbackQuery):
    await callback.message.answer(
        "👨‍💻 <b>Об авторах</b>\n\n"
        "Программа разработана студентами "
        "Оренбургского государственного университета имени Бондаренко, "
        "группы 23ПИНЖ(б)РПИС-1:\n\n"
        "• Давиденко Владислав Евгеньевич\n"
        "• Такмурзин Матвей Борисович",
        reply_markup=main_menu(),
        parse_mode="HTML"
    )
    await callback.answer()


@dp.callback_query(F.data == "menu_reset")
async def reset_confirm(callback: CallbackQuery):
    kb = InlineKeyboardBuilder()
    kb.button(text="✅ Да, сбросить", callback_data="reset_yes")
    kb.button(text="❌ Нет", callback_data="back_to_menu")
    kb.adjust(1)

    await callback.message.answer(
        "Вы точно хотите удалить всех участников и расходы?",
        reply_markup=kb.as_markup()
    )
    await callback.answer()


@dp.callback_query(F.data == "reset_yes")
async def reset_all(callback: CallbackQuery):
    data[callback.message.chat.id] = {
        "people": [],
        "expenses": []
    }

    await callback.message.answer(
        "🗑️ Все участники и расходы удалены.",
        reply_markup=main_menu()
    )
    await callback.answer()


async def main():
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())