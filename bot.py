import json
import re
from telegram import (
    Update, ReplyKeyboardMarkup,
    InlineKeyboardMarkup, InlineKeyboardButton,
    InputMediaPhoto
)
from telegram.ext import (
    ApplicationBuilder, MessageHandler,
    filters, ContextTypes, CommandHandler,
    CallbackQueryHandler
)

import os
TOKEN = os.getenv("TOKEN")
OWNER_ID = int(os.getenv("OWNER_ID"))

DATA_FILE = "apartments.json"
CLIENTS_FILE = "clients.json"

# --- загрузка ---
def load_json(file):
    try:
        with open(file, "r", encoding="utf-8") as f:
            return json.load(f)
    except:
        return [] if file == DATA_FILE else {}

def save_json(file, data):
    with open(file, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

apartments = load_json(DATA_FILE)
clients = load_json(CLIENTS_FILE)
user_state = {}

# --- меню ---
def menu():
    return ReplyKeyboardMarkup(
        [
            ["+ Добавить", "📋 Подборка"],
            ["⭐ Избранное", "❌ Удалить"],
            ["👥 Клиенты", "📋 Список клиентов"],
            ["🚫 Отмена"]
        ],
        resize_keyboard=True
    )

# --- текст квартиры ---
def build_caption(apt, user_id):
    msg = f"🏠 {apt.get('district')}\n"
    msg += f"💰 {apt.get('price')}฿ | 🛏 {apt.get('rooms')}\n"

    if apt.get("price_comment"):
        msg += f"💬 {apt.get('price_comment')}\n"

    msg += f"📍 {apt.get('district_info')}\n"
    msg += f"🔗 {apt.get('link')}\n"

    if user_id == OWNER_ID:
        msg += f"\n🔒 {apt.get('hidden_price')}฿"

    return msg

# --- кнопки квартиры ---
def apt_buttons(index):
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("⭐", callback_data=f"fav_{index}"),
            InlineKeyboardButton("❌", callback_data=f"del_{index}"),
            InlineKeyboardButton("📲", callback_data=f"send_{index}")
        ]
    ])

# --- кнопки клиентов ---
def client_buttons(name):
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("📲 Подбор", callback_data=f"pick_{name}"),
            InlineKeyboardButton("❌ Удалить", callback_data=f"delclient_{name}")
        ]
    ])

# --- отправка квартиры ---
async def send_apartment(update, apt, index, user_id):
    caption = build_caption(apt, user_id)
    photos = apt.get("photos", [])

    if photos and len(photos) > 1:
        media = []
        for i, p in enumerate(photos):
            if i == 0:
                media.append(InputMediaPhoto(p, caption=caption))
            else:
                media.append(InputMediaPhoto(p))
        await update.message.reply_media_group(media)
        await update.message.reply_text("⬇️ Действия:", reply_markup=apt_buttons(index))

    elif photos:
        await update.message.reply_photo(
            photo=photos[0],
            caption=caption,
            reply_markup=apt_buttons(index)
        )
    else:
        await update.message.reply_text(
            caption,
            reply_markup=apt_buttons(index)
        )

# --- старт ---
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("🔥 Бот готов", reply_markup=menu())

# --- кнопки ---
async def buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    data = query.data

    # --- квартира ---
    if "_" in data and data.split("_")[0] in ["fav", "del", "send"]:
        index = int(data.split("_")[1])
        if index >= len(apartments):
            return

        apt = apartments[index]

        if data.startswith("fav"):
            apt["is_favorite"] = not apt.get("is_favorite", False)
            save_json(DATA_FILE, apartments)
            await query.message.reply_text("⭐ Обновлено")

        if data.startswith("del"):
            apartments.pop(index)
            save_json(DATA_FILE, apartments)
            await query.message.reply_text("❌ Удалено")

        if data.startswith("send"):
            text = f"🏠 {apt.get('district')}\n"
            text += f"💰 {apt.get('price')}฿\n"

            if apt.get("price_comment"):
                text += f"💬 {apt.get('price_comment')}\n"

            text += f"🛏 {apt.get('rooms')}\n"
            text += f"📍 {apt.get('district_info')}\n"
            text += f"{apt.get('link')}"

            await query.message.reply_text(text)

    # --- клиент ---
    if data.startswith("pick_"):
        name = data.replace("pick_", "")
        if name not in clients:
            return

        c = clients[name]

        for i, apt in enumerate(apartments):
            if (
                str(apt.get("rooms")) == str(c["rooms"])
                and int(apt.get("price") or 0) <= int(c["budget"])
                and c["district"].lower() in apt.get("district", "").lower()
            ):
                await send_apartment(query.message, apt, i, OWNER_ID)

    if data.startswith("delclient_"):
        name = data.replace("delclient_", "")
        if name in clients:
            clients.pop(name)
            save_json(CLIENTS_FILE, clients)
            await query.message.reply_text(f"{name} удален")

# --- основной ---
async def handle(update: Update, context: ContextTypes.DEFAULT_TYPE):

    if not update.message:
        return

    user_id = update.message.from_user.id
    text = update.message.text or ""

    # --- отмена ---
    if text == "🚫 Отмена":
        user_state.pop(user_id, None)
        await update.message.reply_text("Отменено", reply_markup=menu())
        return

    # --- список клиентов ---
    if text == "📋 Список клиентов":
        if not clients:
            await update.message.reply_text("Нет клиентов")
            return

        for name, c in clients.items():
            msg = f"{name} — {c['rooms']}к до {c['budget']}฿ {c['district']}"
            await update.message.reply_text(msg, reply_markup=client_buttons(name))
        return

    # --- удаление по ссылке ---
    if user_id in user_state and user_state[user_id].get("step") == "delete":
        apartments[:] = [a for a in apartments if a.get("link") != text]
        save_json(DATA_FILE, apartments)
        user_state.pop(user_id)
        await update.message.reply_text("Удалено")
        return

    # --- кнопки ---
    if text == "+ Добавить":
        user_state[user_id] = {"step": "link"}
        await update.message.reply_text("Ссылка:")
        return

    if text == "❌ Удалить":
        user_state[user_id] = {"step": "delete"}
        await update.message.reply_text("Ссылка:")
        return

    if text == "📋 Подборка":
        for i, apt in enumerate(apartments):
            await send_apartment(update, apt, i, user_id)
        return

    if text == "⭐ Избранное":
        for i, apt in enumerate(apartments):
            if apt.get("is_favorite"):
                await send_apartment(update, apt, i, user_id)
        return

    # --- клиенты ---
    if text == "👥 Клиенты":
        user_state[user_id] = {"step": "add_client"}
        await update.message.reply_text("Имя комнаты бюджет район")
        return

    if user_id in user_state and user_state[user_id].get("step") == "add_client":
        parts = text.split()
        if len(parts) >= 4:
            name = parts[0]
            clients[name] = {
                "rooms": parts[1],
                "budget": parts[2],
                "district": parts[3]
            }
            save_json(CLIENTS_FILE, clients)
            user_state.pop(user_id)
            await update.message.reply_text(f"{name} сохранен ✅")
        return

    # --- добавление квартиры ---
    if user_id in user_state:
        step = user_state[user_id]["step"]

        if step == "link":
            user_state[user_id]["link"] = text
            user_state[user_id]["step"] = "district"
            await update.message.reply_text("Район:")
            return

        if step == "district":
            user_state[user_id]["district"] = text
            user_state[user_id]["step"] = "district_info"
            await update.message.reply_text("Описание района:")
            return

        if step == "district_info":
            user_state[user_id]["district_info"] = text
            user_state[user_id]["step"] = "price"
            await update.message.reply_text("Цена:")
            return

        if step == "price":
            user_state[user_id]["price"] = text
            user_state[user_id]["step"] = "price_comment"
            await update.message.reply_text("Комментарий к цене:")
            return

        if step == "price_comment":
            user_state[user_id]["price_comment"] = text
            user_state[user_id]["step"] = "hidden_price"
            await update.message.reply_text("Твоя цена:")
            return

        if step == "hidden_price":
            user_state[user_id]["hidden_price"] = text
            user_state[user_id]["step"] = "rooms"
            await update.message.reply_text("Комнаты:")
            return

        if step == "rooms":
            user_state[user_id]["rooms"] = text
            user_state[user_id]["photos"] = []
            user_state[user_id]["is_favorite"] = False
            user_state[user_id]["step"] = "photos"
            await update.message.reply_text("Фото → СТОП")
            return

        if step == "photos":
            if update.message.photo:
                file_id = update.message.photo[-1].file_id
                user_state[user_id]["photos"].append(file_id)
                return

            if text.lower() == "стоп":
                new_apt = user_state[user_id]
                apartments.append(new_apt)
                save_json(DATA_FILE, apartments)

                matches = []
                for name, c in clients.items():
                    if (
                        str(new_apt.get("rooms")) == str(c["rooms"])
                        and int(new_apt.get("price") or 0) <= int(c["budget"])
                    ):
                        matches.append(name)

                user_state.pop(user_id)

                if matches:
                    await update.message.reply_text(
                        "Подходит для: " + ", ".join(matches),
                        reply_markup=menu()
                    )
                else:
                    await update.message.reply_text("Сохранено ✅", reply_markup=menu())
                return

    # --- поиск ---
    parts = text.lower().split()
    results = []

    for i, apt in enumerate(apartments):
        ok = True
        for p in parts:
            if p.isdigit():
                if int(p) > 10:
                    if int(apt.get("price") or 0) > int(p):
                        ok = False
                else:
                    if str(apt.get("rooms")) != p:
                        ok = False
            else:
                if p not in apt.get("district", "").lower():
                    ok = False

        if ok:
            results.append((i, apt))

    if results:
        for i, apt in results:
            await send_apartment(update, apt, i, user_id)
    else:
        await update.message.reply_text("Ничего не найдено")

# --- запуск ---
def main():
    app = ApplicationBuilder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(buttons))
    app.add_handler(MessageHandler(filters.ALL, handle))

    print("🚀 Бот запущен")
    app.run_polling()

if __name__ == "__main__":
    main()