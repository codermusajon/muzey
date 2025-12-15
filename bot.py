import asyncio
import aiosqlite
import sqlite3
from aiogram.types import CallbackQuery, Message, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.enums import ParseMode
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.utils.keyboard import InlineKeyboardBuilder
from typing import Optional
import re
import locale

# --- CONFIG ---
BOT_TOKEN = "8304506573:AAGYeEsGMl9LqOPu1Zoke59fCCeH6WRHgSQ"
DB_FILE = "baza.db"
SQL_FILE = "baza.sql" # 'baza.sql' faylida barcha jadvallar va INSERT lar bo'lishi kerak.

bot = Bot(BOT_TOKEN)
dp = Dispatcher()
db: Optional[aiosqlite.Connection] = None
# --- Memory cache for baskets ---
baskets = {}
ADMIN_IDS = [852988358, 7603187826]

# --- Helper: Narxni formatlash ---
def format_price(price):
    # Narxni vergul bilan formatlaydi va .00 aniqlikni saqlaydi
    return f"{price:,.2f}".replace(",", " ").replace(".", ",")


async def get_admin_markup(user_id: int) -> InlineKeyboardMarkup:
    """Adminlar uchun rasm ostiga qo'shiladigan tugmalarni yaratadi."""
    builder = InlineKeyboardBuilder()
    
    # 1. Ma'lumotni ko'rish tugmasi
    builder.button(
        text="👨‍💻 Foydalanuvchi ma'lumotlari",
        callback_data=f"user_info_{user_id}" 
    )
    # 2. Tasdiqlash tugmasi
    builder.button(
        text="✅ Tasdiqlash",
        callback_data=f"approve_photo_{user_id}"
    )
    builder.button(text="❌ Rad etish", callback_data=f"reject_photo_{user_id}")
    builder.adjust(1)
    return builder.as_markup()

@dp.callback_query(lambda c: c.data.startswith("reject_photo_"))
async def reject_photo(callback: CallbackQuery):
    if not callback.from_user.id in ADMIN_IDS:
        return await callback.answer("🚫 Faqat adminlar uchun!", show_alert=True)
    user_id = int(callback.data.split("_")[2])
    try:
        await bot.send_message(user_id, "❌ Sizning rasmingiz administrator tomonidan rad etildi.")
        await callback.answer(f"❌ Foydalanuvchi ID {user_id} ga rad etish xabari yuborildi.", show_alert=True)
    except Exception as e:
        await callback.answer(f"Xato yuz berdi: {e}", show_alert=True)

async def init_db():
    global db
    db = await aiosqlite.connect(DB_FILE)
    db.row_factory = aiosqlite.Row
    
    try:
        await db.execute("SELECT 1 FROM chiptalar LIMIT 1")
    except aiosqlite.OperationalError:
        print("Ma'lumotlar bazasi jadvallari topilmadi. Yaratilmoqda...")
        try:
            with open(SQL_FILE, 'r', encoding='utf-8') as f:
                sql = f.read()
        except FileNotFoundError:
            print(f"Xato: {SQL_FILE} fayli topilmadi!")
            return

        sql = sql.replace('SERIAL PRIMARY KEY', 'INTEGER PRIMARY KEY AUTOINCREMENT')
        sql = re.sub(r'--.*', '', sql)
        statements = [s.strip() for s in sql.split(';') if s.strip()]

        for statement in statements:
            try:
                await db.execute(statement)
            except Exception as e:
                print(f"SQL Xatosi: {e} - So'rov: {statement[:50]}...")

        await db.commit()
        print("Database initialized.")


# === Helper: execute & fetch wrappers ===
async def db_fetch(query, params=(), one=False):
    async with db.execute(query, params) as cursor:
        return await cursor.fetchone() if one else await cursor.fetchall()


async def db_execute(query, params=()):
    await db.execute(query, params)
    await db.commit()


# === Start command / Main Menu ===
@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    user = message.from_user
    user_id = user.id

    # Tashrifchini tekshirish yoki kiritish
    visitor = await db_fetch("SELECT id FROM tashrif_buyuruvchilar WHERE raqami=?", (str(user_id),), one=True)
    if not visitor:
        await db_execute(
            """INSERT INTO tashrif_buyuruvchilar (ism, familiya, raqami, tashrif_sanasi)
               VALUES (?, ?, ?, datetime('now'))""",
            (
                user.first_name or "NoName",
                user.last_name or "",
                str(user_id),
            ),
        )

    # Savatni yangi boshlash
    baskets[user_id] = {}
    
    builder = InlineKeyboardBuilder()
    builder.button(text="🏛️ Muzey haqida", callback_data='about')
    builder.button(text="🎫 Chiptalar", callback_data='tickets')
    if user_id in ADMIN_IDS:
        builder.button(text="🛠️ Admin Panel", callback_data='admin_panel')
    builder.adjust(2)

    await message.answer(
        f"Assalomu alaykum <b>{user.first_name}</b>!\n"
        f"<i>Muzeyimizga xush kelibsiz! Quyidagilardan tanlang:</i>",
        parse_mode=ParseMode.HTML,
        reply_markup=builder.as_markup(),
    )
@dp.callback_query(lambda c: c.data == "admin_panel")
async def admin_panel(callback: CallbackQuery):
    if not callback.from_user.id in ADMIN_IDS:
        return await callback.answer("🚫 Faqat adminlar uchun!", show_alert=True)
    bt = InlineKeyboardBuilder()
    bt.button(text="👥Foydalanuvchi ma'lumotlari👥", callback_data="user_info")
    bt.button(text="➕Exponat qo`shish➕", callback_data="add_exponat")

    bt.adjust(1)
    await callback.message.edit_text(
        "🛠️ <b>Admin Panel</b>\n\n",
        parse_mode="HTML",
        reply_markup=bt.as_markup()
    )
@dp.callback_query(lambda c: c.data == "add_exponat")
async def add_exponat(callback: CallbackQuery):
    if not callback.from_user.id in ADMIN_IDS:
        return await callback.answer("🚫 Faqat adminlar uchun!", show_alert=True)
    await callback.message.answer("Exponat qo'shish uchun quyidagi ma'lumotlarni yuboring:\n\n"
    "Format: /add_exponat Bo`limID, Exponat_nomi, Tavsifi\n\n"
    "Misol: /add_exponat 2, Qadimgi kitob, Bu kitob 18-asrga oid...")
@dp.message(Command("add_exponat"))
async def process_add_exponat(message: Message):
    if not message.from_user.id in ADMIN_IDS:
        return await message.answer("🚫 Faqat adminlar uchun!")
    try:
        _, data = message.text.split(" ", 1)
        bolim_nomi, exponat_nomi, tavsifi = [part.strip() for part in data.split(",")]
        
        bolim = await db_fetch("SELECT id FROM exponatlar WHERE id=?", (bolim_nomi,), one=True)
        if not bolim:
            return await message.answer("❌ Berilgan Bo'limID mavjud emas.")
        await db_execute(
            "INSERT INTO exponatlar (bolim_id, nomi, tavsifi) VALUES (?, ?, ?)",
            (bolim_nomi, exponat_nomi, tavsifi)
        )
        await message.answer("✅ Exponat muvaffaqiyatli qo'shildi.")
    except Exception as e:
        await message.answer(f"❌ Xato yuz berdi: {e}\nIltimos, formatga e'tibor bering.")
@dp.callback_query(lambda c: c.data == "user_info")
async def admin_user_info(callback: CallbackQuery):
    if not callback.from_user.id in ADMIN_IDS:
        return await callback.answer("🚫 Faqat adminlar uchun!", show_alert=True)
    visitors = await db_fetch("SELECT * FROM tashrif_buyuruvchilar")
    info_text = "👥 <b>Tashrif Buyuruvchilar Ro'yxati</b>\n\n"
    for v in visitors:
        info_text += (
            f"👤 <b>Ism:</b> {v['ism']} {v['familiya']}\n"
            f"<b>ID:</b> {v['raqami']}\n"
            f"<b>Tashrif sanasi:</b> {v['tashrif_sanasi']}\n"
            "-------------------------\n"
        )
    await callback.message.answer(info_text, parse_mode="HTML") 
@dp.message(F.photo)
async def resend_photo_with_markup(message: Message, bot: Bot):
    user_id = message.from_user.id
    
    photo_file = message.photo[-1]
    photo_file_id = photo_file.file_id
    
    caption_text = message.caption or "Rasmga yozuv qo'shilmagan."
    
    full_caption = (
        f"***Yangi rasm!***\n"
        f"Yuboruvchi: {message.from_user.full_name} (ID: <code>{user_id}</code>)\n"
        f"--- Original Caption ---\n"
        f"{caption_text}"
    )
    for admin_id in ADMIN_IDS:
        try:
            markup = await get_admin_markup(user_id) 
            await bot.send_photo(
                chat_id=admin_id,
                photo=photo_file_id, 
                caption=full_caption, 
                reply_markup=markup, 
                parse_mode="HTML"
            )
        except Exception as e:
            print(f"Admin ID {admin_id} ga rasm yuborishda xato: {e}")

    await message.reply("✅ Rasmingiz administratorlarga yuborildi.")

# --- ADMIN TUGMALARINI BOSISH HANDLERLARI ---

@dp.callback_query(lambda c: c.data.startswith("user_info_"))
async def show_user_info(callback: CallbackQuery):
    # Bu qism ham to'g'ri ishlaydi
    user_id = int(callback.data.split("_")[2])
    visitor = await db_fetch("SELECT * FROM tashrif_buyuruvchilar WHERE raqami=?", (str(user_id),), one=True)
    
    if not callback.from_user.id in ADMIN_IDS:
        return await callback.answer("🚫 Faqat adminlar uchun!", show_alert=True)
    
    if not visitor:
        return await callback.answer("❌ Foydalanuvchi topilmadi.", show_alert=True)

    info_text = (
        f"👤 <b>Foydalanuvchi ma'lumotlari</b>\n\n"
        f"<b>Ism:</b> {visitor['ism']}\n"
        f"<b>Familiya:</b> {visitor['familiya']}\n"
        f"<b>ID:</b> {visitor['raqami']}\n"
        f"<b>Tashrif sanasi:</b> {visitor['tashrif_sanasi']}\n"
    )

    await callback.message.answer(info_text, parse_mode="HTML") # edit_text o'rniga answer ishlatish to'g'riroq

@dp.callback_query(lambda c: c.data.startswith("approve_photo_"))
async def approve_photo(callback: CallbackQuery):
    if not callback.from_user.id in ADMIN_IDS:
        return await callback.answer("🚫 Faqat adminlar uchun!", show_alert=True)
    admin_chat_id = callback.message.chat.id
    message_to_edit_id = callback.message.message_id
        
    user_id = int(callback.data.split("_")[2])
    inornot = await db_fetch("SELECT id FROM tasdiqlanganlar",  one=True)
    #if user_id in dict(inornot).values():
       # return await callback.answer("✅ Foydalanuvchi allaqachon tasdiqlangan.", show_alert=True)
    #else:
        #return await callback.answer("✅ Foydalanuvchi allaqachon tasdiqlangan.", show_alert=True)
    #else:
    await db_execute(f"INSERT INTO tasdiqlanganlar(id) VALUES ({user_id})")
    
    
    # Rasmni tasdiqlash logikasi (masalan, foydalanuvchiga tasdiq yuborish)
    try:
        original_caption = callback.message.caption
        
        # Tasdiqlagan admin ismini olish
        admin_name = callback.from_user.full_name
        
        # Yangi, tahrirlangan caption
        edited_caption = (
            f"✅ **TASDIQLANDI!** (Admin: {admin_name})\n\n"
            f"{original_caption}" # Eski captionni saqlab qolish
        )
        
        # Xabarni (rasmni) tahrirlash
        await bot.edit_message_caption(
            chat_id=admin_chat_id,
            message_id=message_to_edit_id,
            caption=edited_caption,
            reply_markup=None, # Muhim: Tugmalarni olib tashlash uchun None beriladi
            parse_mode="HTML"
        )
        #await bot.send_message(user_id, "✅ Rasmingiz administrator tomonidan tasdiq!")
        await bot.send_message(user_id, f"Rasm tasdiqlandi va foydalanuvchiga xabar yuborildi.",reply_markup=InlineKeyboardBuilder().button(text="Muzey bo`limlari",callback_data="allsections").adjust(1).as_markup())
        await callback.answer(f"✅ Foydalanuvchi ID {user_id} ning rasmi tasdiqlandi va unga xabar yuborildi.", show_alert=True)
    except Exception as e:
        await callback.answer(f"Tasdiq xabarini yuborishda xato: {e}", show_alert=True)

@dp.callback_query(lambda c: c.data == "allsections")
async def allsections(callback: CallbackQuery):
    sections = await db_fetch("SELECT nomi, tavsifi,id FROM exponat_bolimlari")
    builder = InlineKeyboardBuilder()
    text = "📚 <b>Muzey Bo'limlari</b>\n\n"
    for s in sections:
        builder.button(text=f" {s['nomi']}",callback_data=f'section_detail_{s['id']}')
        
    #builder = InlineKeyboardBuilder()
    builder.button(text="🔙 Orqaga", callback_data='start')
    builder.adjust(1)
    
    await callback.message.edit_text(
        text,
        parse_mode="HTML",
        reply_markup=builder.as_markup()
    )

@dp.callback_query(lambda c: c.data.startswith("section_detail_"))
async def section_detail(callback: CallbackQuery):
    section_id = int(callback.data.split("_")[2])
    parts = await db_fetch("SELECT nomi FROM exponatlar WHERE bolim_id=?", (section_id,))
    builder = InlineKeyboardBuilder()
    if not parts:
        return await callback.answer("❌ Bo'lim topilmadi.", show_alert=True)
    for s in parts:
        builder.button(text=f" {s['nomi']}",callback_data=f'part_detail_{s['nomi']}')
        

    
    builder.button(text="🔙 Bo'limlar ro'yxati", callback_data='allsections')
    builder.adjust(1)

    await callback.message.edit_text(
        f"📚 <b>Bo'limdagi Eksponatlar</b>\n\n",
        parse_mode="HTML",
        reply_markup=builder.as_markup()
    )
@dp.callback_query(lambda c: c.data.startswith("part_detail_"))
async def part_detail(callback: CallbackQuery):
    part_name = callback.data.split("_",2)[2]

    part = await db_fetch("SELECT * FROM exponatlar WHERE nomi=?", (part_name,), one=True)
    builder = InlineKeyboardBuilder()
    if not part:
        return await callback.answer("❌ Bo'lim topilmadi.", show_alert=True)
    

    
    builder.button(text="🔙 Bo'limlar ro'yxati", callback_data=f'section_detail_{part['bolim_id']}')
    builder.adjust(1)

    await callback.message.edit_text(
        f"📚 <b>{part['nomi']}</b>\n\n"
        f"{part['tavsifi']}\n",
        parse_mode="HTML",
        reply_markup=builder.as_markup()
    )
@dp.callback_query(lambda c: c.data == "about")
async def about_museum(callback: CallbackQuery):
    builder = InlineKeyboardBuilder()
    approved_users_rows = await db_fetch("SELECT id FROM tasdiqlanganlar")
    approved_user_ids = [row['id'] for row in approved_users_rows]
    if callback.from_user.id in approved_user_ids:
        builder.button(text='🖼️ Eksponatlar', callback_data='allsections')
    else:
        builder.button(text='📚 Bo`limlar', callback_data='sections')
    builder.button(text='👩‍💼 Xodimlar', callback_data='staff')
    builder.button(text="🔙 Orqaga", callback_data='start')
    builder.adjust(1)
    
    await callback.message.edit_text(
        "🏛️ <b>Muzey haqida</b>\n\n"
        "Muzeyimiz tarixiy va madaniy merosni saqlash va namoyish etishga bag'ishlangan. "
        "Bizda turli xil eksponatlar, interaktiv ko'rgazmalar va maxsus tadbirlar mavjud.",
        parse_mode="HTML",
        reply_markup=builder.as_markup()
    )

@dp.callback_query(lambda c: c.data == "sections")
async def about_sections(callback: CallbackQuery):
    sections = await db_fetch("SELECT nomi, tavsifi FROM exponat_bolimlari")
    
    text = "📚 <b>Muzey Bo'limlari</b>\n\n"
    for s in sections:
        text += f"<b>— {s['nomi']}</b>: {s['tavsifi'][:60]}...\n"
        
    builder = InlineKeyboardBuilder()
    builder.button(text="🔙 Orqaga", callback_data='about')
    builder.adjust(1)
    
    await callback.message.edit_text(
        text,
        parse_mode="HTML",
        reply_markup=builder.as_markup()
    )

@dp.callback_query(lambda c: c.data == "staff")
async def about_staff(callback: CallbackQuery):
    builder = InlineKeyboardBuilder()
    staffs = await db_fetch("SELECT id, ism, lavozimi FROM xodimlar")
    
    for staff in staffs:
        builder.button(
            text=f"{staff['ism']} - {staff['lavozimi']}",
            callback_data=f"staff_{staff['id']}"
        )
    builder.button(text="🔙 Orqaga", callback_data='about')
    builder.adjust(1)
    
    await callback.message.edit_text(
        "👩‍💼 <b>Xodimlar Ro'yxati</b>\n\n"
        "Malakali xodimlarimiz haqida batafsil ma'lumotni tanlang:",
        parse_mode="HTML",
        reply_markup=builder.as_markup()
    )

@dp.callback_query(lambda c: c.data.startswith("staff_"))
async def staff_details(callback: CallbackQuery):
    staff_id = int(callback.data.split("_")[1])
    staff = await db_fetch("SELECT * FROM xodimlar WHERE id=?", (staff_id,), one=True)
    
    if not staff:
        return await callback.answer("❌ Xodim topilmadi.", show_alert=True)

    builder = InlineKeyboardBuilder()
    builder.button(text="🔙 Xodimlar ro'yxati", callback_data='staff')
    builder.adjust(1)

    await callback.message.edit_text(
        f"👤 <b>{staff['ism']} {staff['familiya']}</b>\n\n"
        f"<b>Lavozimi:</b> {staff['lavozimi']}\n"
        f"<b>Tajriba:</b> {staff['staji']} yil\n",
        parse_mode="HTML",
        reply_markup=builder.as_markup()
    )

@dp.callback_query(lambda c: c.data == "start")
async def go_back(callback: CallbackQuery):
    user = callback.from_user
    # Savatni tozalash (Asosiy menyuga qaytganda savat tozalanadi)
    if user.id in baskets:
        baskets[user.id].clear()
        
    builder = InlineKeyboardBuilder()
    builder.button(text="🏛️ Muzey haqida", callback_data='about')
    builder.button(text="🎫 Chiptalar", callback_data='tickets')
    builder.adjust(2)

    await callback.message.edit_text(
        f"Assalomu alaykum <b>{user.first_name}</b>!\n"
        f"<i>Muzeyimizga xush kelibsiz! Quyidagilardan tanlang:</i>",
        parse_mode=ParseMode.HTML,
        reply_markup=builder.as_markup(),
    )

# --- CHIPTALAR MENYUSI / SAVAT ---

@dp.callback_query(lambda c: c.data == "tickets")
async def show_tickets(callback: CallbackQuery):
    # Savatni yangi boshlash (agar start/orqaga tugmasi bosilmasdan kelinsa)
    baskets[callback.from_user.id] = baskets.get(callback.from_user.id, {})
    
    tickets = await db_fetch("SELECT * FROM chiptalar")

    builder = InlineKeyboardBuilder()
    for t in tickets:
        builder.button(
            text=f"{t['mahsulot_nomi']} ({format_price(t['narxi'])} so'm)",
            callback_data=f"buy_chipta_{t['id']}",
        )
    
    
    # Orqaga tugmasini qo'shish
    builder.button(text="🔙 Orqaga", callback_data='start')
    builder.adjust(1)
    ready_builder = InlineKeyboardBuilder()
    ready_builder.button(text="🧹 Tozalash 🗑", callback_data='clearing')
    ready_builder.button(text="✅ Tayyor", callback_data="checkout")
    ready_builder.adjust(2)
    builder.attach(ready_builder)

    await callback.message.edit_text(
        "🎫 <b>Chiptalar va Narxlar</b>\n\n"
        "<i>Kerakli chipta turini tanlang. Savatingizni ko'rish uchun yana bosing:</i>",
        parse_mode="HTML",
        reply_markup=builder.as_markup()
    )

@dp.callback_query(lambda c: c.data == "clearing")
async def clear_basket(callback: CallbackQuery):
    user_id = callback.from_user.id

    if user_id in baskets:
        baskets[user_id].clear()

    await callback.answer("🧹 Savat tozalandi!", show_alert=False)
    await show_tickets(callback) # Chipta menyusini qayta yuklash

# === Buy ticket ===
@dp.callback_query(lambda c: c.data.startswith("buy_chipta_"))
async def add_ticket(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    ticket_id = int(callback.data.split("_")[2])

    ticket = await db_fetch("SELECT mahsulot_nomi, narxi FROM chiptalar WHERE id=?", (ticket_id,), one=True)
    if not ticket:
        return await callback.answer("❌ Chipta topilmadi.", show_alert=True)

    basket = baskets.get(user_id, {})
    basket[ticket_id] = basket.get(ticket_id, 0) + 1
    baskets[user_id] = basket
    
    await callback.answer(f"✅ {ticket['mahsulot_nomi']} savatga qo'shildi! (x{basket[ticket_id]})", show_alert=False)

    text = "🛒 <b>Sizning savatingiz:</b>\n\n"
    total = 0.0
    for tid, qty in basket.items():
        item = await db_fetch("SELECT mahsulot_nomi, narxi FROM chiptalar WHERE id=?", (tid,), one=True)
        item_total = item['narxi'] * qty
        text += f"{item['mahsulot_nomi']} x{qty} = {format_price(item_total)} so'm\n"
        total += item_total
        
    text += f"\n💰 Umumiy: {format_price(total)} so'm"

    # Mavjud markuplarni qayta ishlatish
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=callback.message.reply_markup)


# === Checkout ===
@dp.callback_query(lambda c: c.data == "checkout")
async def checkout(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    basket = baskets.get(user_id)
    
    if not basket:
        return await callback.answer("Savat bo‘sh!", show_alert=True)
    
    # Ma'lumotlar bazasiga yozish uchun Tashrif Buyuruvchi IDsi (raqami=user_id)
    visitor_row = await db_fetch("SELECT id FROM tashrif_buyuruvchilar WHERE raqami=?", (str(user_id),), one=True)
    visitor_db_id = visitor_row['id']
    
    total_transaction_amount = 0.0
    cheque = "🧾 <b>Chek:</b>\n\n"

    for ticket_id, quantity in basket.items():
        t = await db_fetch("SELECT mahsulot_nomi, narxi FROM chiptalar WHERE id=?", (ticket_id,), one=True)
        
        unit_price = t['narxi']
        item_total = unit_price * quantity
        total_transaction_amount += item_total
        
        # ⚠️ SOTUVDAN KEYIN DB GA YOZISH QISMI (Agar 'sotuvlar' jadvali mavjud bo'lsa)
        # await db_execute(
        #     """INSERT INTO sotuvlar (tashrif_buyuruvchi_id, chipta_id, miqdori, umumiy_narx, sotuv_sanasi)
        #        VALUES (?, ?, ?, ?, datetime('now'))""",
        #     (visitor_db_id, ticket_id, quantity, item_total),
        # )
        
        cheque += f"• {t['mahsulot_nomi']} x{quantity} = {format_price(item_total)} so'm\n"

    cheque += f"\n💰 <b>Umumiy to‘lov:</b> {format_price(total_transaction_amount)} so'm\n\n"
    cheque += "Iltimos to`lov usulini tanlang:"

    # Savatni tozalash
    baskets[user_id] = {}
    
    # Asosiy menyuga qaytish tugmasini yaratish
    builder = InlineKeyboardBuilder()
    builder.button(text="Paynet", callback_data='payment_paynet')
    builder.button(text="Click", callback_data='payment_click')
    builder.button(text="Payme", callback_data='payment_payme')
    builder.button(text="🔙 Orqaga", callback_data='tickets')
    builder.adjust(1)
    
    # Yakuniy chekni yuborish
    await callback.message.edit_text(cheque, parse_mode="HTML", reply_markup=builder.as_markup())
@dp.callback_query(lambda c: c.data.startswith("payment_"))
async def payment(callback: types.CallbackQuery):
    payment_method = callback.data.split("_")[1]
    user_id = callback.from_user.id
    photo_path  = f"C:/xondamir portfolio/rasmlar/{payment_method}.jpg"
    photo_file = types.FSInputFile(photo_path)
    
    await bot.send_photo( 
        chat_id=user_id,
        photo=photo_file,
        caption=f"💳 <b>To'lov usuli:</b> {payment_method}\n\n"
                "Iltimos, quyidagi QR kod orqali to'lovni amalga oshiring va chekni botga yuboring.",
                #reply_markup=InlineKeyboardBuilder().button(text="🔙 Orqaga", callback_data=callback.message.reply_markup).as_markup(),
        parse_mode="HTML"
    )

# === Main run ===
async def main():
    await init_db()
    print("🤖 Bot ishlamoqda...")
    try:
        await bot.delete_webhook(drop_pending_updates=True) 
        await dp.start_polling(bot)
    finally:
        if db:
            await db.close()


if __name__ == "__main__":
    asyncio.run(main())