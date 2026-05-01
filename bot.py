import os
import logging
import telebot
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
from dotenv import load_dotenv

from video_downloader import get_video_info, download_file

# Загрузка переменных окружения
load_dotenv()
BOT_TOKEN = os.getenv("BOT_TOKEN")

if not BOT_TOKEN:
    raise ValueError("Не найден BOT_TOKEN в файле .env")

# Настройка логирования
logging.basicConfig(level=logging.INFO)

# Инициализация бота
bot = telebot.TeleBot(BOT_TOKEN)

@bot.message_handler(commands=['start'])
def cmd_start(message):
    bot.reply_to(message, 
        "Привет! Я универсальный видео-бот. 🎥\n"
        "Отправь мне ссылку на видео (YouTube, TikTok, Instagram и др.), "
        "и я помогу тебе его скачать (размером до 50 МБ)."
    )

@bot.message_handler(regexp=r'https?://[^\s]+')
def handle_url(message):
    url = message.text.strip()
    
    # Отправляем сообщение об ожидании
    processing_msg = bot.reply_to(message, "⏳ Получаю информацию о видео...")
    
    info = get_video_info(url)
    
    if not info:
        bot.edit_message_text("❌ Не удалось получить информацию о видео. Возможно, ссылка не поддерживается или видео недоступно.", 
                              chat_id=message.chat.id, message_id=processing_msg.message_id)
        return
    
    formats = info.get('formats', [])
    if not formats:
        bot.edit_message_text("❌ Не найдено подходящих форматов для скачивания (возможно, видео слишком большое для Telegram - лимит 50 МБ).", 
                              chat_id=message.chat.id, message_id=processing_msg.message_id)
        return

    # Создаем клавиатуру с выбором качества
    markup = InlineKeyboardMarkup(row_width=1)
    for f in formats:
        cb_data = f"dl:{f['format_id']}"
        markup.add(InlineKeyboardButton(text=f['label'], callback_data=cb_data))
    
    title = info.get('title', 'Без названия')
    caption = f"🎬 *{title}*\n\nВыберите качество (лимит 50 МБ):"
    
    bot.delete_message(chat_id=message.chat.id, message_id=processing_msg.message_id)
    
    try:
        if info.get('thumbnail'):
            bot.send_photo(message.chat.id, photo=info['thumbnail'], caption=caption, 
                           reply_markup=markup, parse_mode="Markdown", reply_to_message_id=message.message_id)
        else:
            bot.reply_to(message, text=caption, reply_markup=markup, parse_mode="Markdown")
    except Exception as e:
        logging.error(f"Error sending photo message: {e}")
        bot.reply_to(message, text=caption, reply_markup=markup, parse_mode="Markdown")

@bot.callback_query_handler(func=lambda call: call.data.startswith('dl:'))
def process_download_callback(call):
    format_id = call.data.split(':', 1)[1]
    
    # Исходное сообщение пользователя, на которое бот ответил клавиатурой
    original_msg = call.message.reply_to_message
    if not original_msg or not original_msg.text:
        bot.answer_callback_query(call.id, "❌ Ошибка: не удалось найти исходную ссылку.", show_alert=True)
        return
        
    url = original_msg.text.strip()
    
    bot.answer_callback_query(call.id, "Запуск скачивания...")
    
    # Обновляем сообщение бота (убираем кнопки)
    bot.edit_message_reply_markup(call.message.chat.id, call.message.message_id, reply_markup=None)
    status_msg = bot.reply_to(original_msg, "⏳ Скачиваю файл. Пожалуйста, подождите...")

    # Скачиваем файл
    file_path = download_file(url, format_id)
    
    if not file_path:
        bot.edit_message_text("❌ Ошибка при скачивании или файл превысил лимит в 50 МБ.", 
                              chat_id=status_msg.chat.id, message_id=status_msg.message_id)
        return
        
    try:
        bot.edit_message_text("📤 Отправляю файл...", chat_id=status_msg.chat.id, message_id=status_msg.message_id)
        
        with open(file_path, 'rb') as f:
            if file_path.endswith(('.mp3', '.m4a', '.webm')):
                bot.send_audio(original_msg.chat.id, f, reply_to_message_id=original_msg.message_id)
            else:
                bot.send_video(original_msg.chat.id, f, reply_to_message_id=original_msg.message_id)
             
        bot.delete_message(chat_id=status_msg.chat.id, message_id=status_msg.message_id)
    except Exception as e:
        logging.error(f"Error sending file: {e}")
        bot.edit_message_text("❌ Ошибка при отправке файла в Telegram (возможно, размер превышает 50 МБ).", 
                              chat_id=status_msg.chat.id, message_id=status_msg.message_id)
    finally:
        # Удаляем временный файл
        if os.path.exists(file_path):
            try:
                os.remove(file_path)
            except Exception as e:
                logging.error(f"Error removing temp file: {e}")

if __name__ == "__main__":
    logging.info("Starting bot...")
    bot.infinity_polling()
