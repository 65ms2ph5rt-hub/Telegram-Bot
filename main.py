from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ApplicationBuilder, CommandHandler, CallbackQueryHandler, MessageHandler, filters, CallbackContext
import smtplib
from email.message import EmailMessage

# ---------------- Adattárolás ----------------
cars = {}  # autó adatai: kép, név, ár, leírás, státusz
user_data = {}  # foglaló/vásárló céges adatai
admin_chat_id = YOUR_TELEGRAM_ID  # ide a te Telegram ID-d

# PayPal link (saját céges link)
PAYPAL_LINK = "https://www.paypal.me/TeCeged/"

# ---------------- Funkciók ----------------
def send_order_email(car_name, price, company_name, eu_vat):
    """Rendelés továbbítása a beszállítónak e-mailben"""
    msg = EmailMessage()
    msg['Subject'] = f'Új Autó Rendelés: {car_name}'
    msg['From'] = 'te@email.com'
    msg['To'] = 'beszallito@email.com'
    msg.set_content(f"""
Autó: {car_name}
Ár: {price} Ft
Cégnév: {company_name}
EU adószám: {eu_vat}
""")
    with smtplib.SMTP_SSL('smtp.gmail.com', 465) as smtp:
        smtp.login('te@email.com', 'app_password')  # Gmail app password
        smtp.send_message(msg)

# /post parancs: autó hirdetés létrehozása
def post_car(update: Update, context: CallbackContext):
    chat_id = update.effective_chat.id
    if chat_id not in cars or 'photo' not in cars[chat_id]:
        update.message.reply_text("Először küldd el a képét az autónak.")
        return
    try:
        args = context.args
        car_name = args[0]
        price = args[1]
        description = " ".join(args[2:])
    except IndexError:
        update.message.reply_text('Helyes formátum: /post "Autó neve" Ár "Leírás"')
        return

    cars[chat_id].update({
        'name': car_name,
        'price': price,
        'description': description,
        'status': 'available'
    })

    keyboard = [
        [InlineKeyboardButton("Foglaló (10%)", callback_data=f'deposit:{chat_id}')],
        [InlineKeyboardButton("Vásárlás (teljes ár)", callback_data=f'buy:{chat_id}')]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)

    update.message.reply_photo(
        photo=cars[chat_id]['photo'],
        caption=f"🚗 {car_name}\n💰 Ár: {price} Ft\nℹ️ {description}",
        reply_markup=reply_markup
    )

# Fotó fogadása
def photo_handler(update: Update, context: CallbackContext):
    chat_id = update.effective_chat.id
    photo_file = update.message.photo[-1].file_id
    cars[chat_id] = {'photo': photo_file}
    update.message.reply_text("Kép fogadva! Most írd be a /post parancsot a részletekkel.")

# Inline gombok kezelése
def button_handler(update: Update, context: CallbackContext):
    query = update.callback_query
    query.answer()
    data = query.data
    action, chat_id_str = data.split(":")
    chat_id = int(chat_id_str)

    if cars[chat_id]['status'] != 'available':
        query.edit_message_text(text="Sajnálom, ezt az autót már lefoglalták vagy eladták.")
        return

    query.message.reply_text("Kérlek add meg a céged nevét és EU adószámát, formátum: Cégnév, EU123456789")
    user_data[query.from_user.id] = {'action': action, 'chat_id': chat_id}

# Céges adat fogadása
def company_data_handler(update: Update, context: CallbackContext):
    user_id = update.effective_user.id
    if user_id not in user_data:
        update.message.reply_text("Először kattints a Foglaló vagy Vásárlás gombra.")
        return

    data_text = update.message.text
    action = user_data[user_id]['action']
    chat_id = user_data[user_id]['chat_id']
    car = cars[chat_id]

    if ',' not in data_text:
        update.message.reply_text("Helytelen formátum. Add meg: Cégnév, EU adószám")
        return

    company_name, eu_vat = [x.strip() for x in data_text.split(",",1)]
    price = float(car['price'])

    if action == "deposit":
        amount = round(price * 0.1)
        text = f"Foglaló link: {PAYPAL_LINK}{amount} (10%)"
        car['status'] = 'reserved'
    else:
        text = f"Vásárlás link: {PAYPAL_LINK}{price}"
        car['status'] = 'sold'

    update.message.reply_text(f"{text}\nCégnév: {company_name}\nEU adószám: {eu_vat}")

    # Mentés a későbbi admin leadásra
    car['buyer_company'] = company_name
    car['buyer_euvat'] = eu_vat

    del user_data[user_id]

    # Admin gomb létrehozása rendelés leadásához
    if update.effective_chat.id == admin_chat_id:
        keyboard = [[InlineKeyboardButton("Lead Rendelés", callback_data=f"send_order:{chat_id}")]]
        reply_markup = InlineKeyboardMarkup(keyboard)
        update.message.reply_text("Admin: Kattints a rendelés leadásához:", reply_markup=reply_markup)

# Admin gomb: rendelés leadása
def admin_button_handler(update: Update, context: CallbackContext):
    query = update.callback_query
    query.answer()
    data = query.data
    if data.startswith("send_order"):
        _, chat_id_str = data.split(":")
        chat_id = int(chat_id_str)
        car = cars.get(chat_id)
        if not car:
            query.edit_message_text("Hiba: nem található az autó.")
            return
        # Küldés a beszállítónak
        send_order_email(car['name'], car['price'], car['buyer_company'], car['buyer_euvat'])
        query.edit_message_text("Rendelés leadva a beszállítónak ✅")

# ---------------- Bot indítása ----------------
app = ApplicationBuilder().token("TELEGRAM_BOT_TOKEN").build()
app.add_handler(MessageHandler(filters.PHOTO, photo_handler))
app.add_handler(CommandHandler("post", post_car))
app.add_handler(CallbackQueryHandler(admin_button_handler, pattern="send_order"))
app.add_handler(CallbackQueryHandler(button_handler, pattern="deposit|buy"))
app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, company_data_handler))
app.run_polling()
