import pandas as pd
from moexalgo import Ticker
import matplotlib.pyplot as plt
import matplotlib
import sqlite3
from datetime import datetime
from datetime import timedelta
import telebot
import os
from dotenv import load_dotenv
import requests
import httpx

original_client = httpx.Client

class InsecureClient(original_client):
    def __init__(self, *args, **kwargs):
        kwargs['verify'] = False
        super().__init__(*args, **kwargs)

httpx.Client = InsecureClient

matplotlib.use('Agg')

load_dotenv()

class FinanceBot:
    def __init__(self, token):
        self.token = token
        self.bot = telebot.TeleBot(token)
        self.conn = sqlite3.connect('bot_database.db', check_same_thread=False)
        self.cursor = self.conn.cursor()
        self.user_states = {}
        self.cursor.execute('''
        CREATE TABLE IF NOT EXISTS requests (
            id INTEGER PRIMARY KEY,
            name TEXT,
            phone TEXT)
        ''')
        self.conn.commit()
        self.keyboard = telebot.types.InlineKeyboardMarkup()
        button_kyrs = telebot.types.InlineKeyboardButton(text='Курс Сбера', callback_data='stock_rate')
        button_currency = telebot.types.InlineKeyboardButton(text='Курс $ и €', callback_data='currency_rate')
        button_request = telebot.types.InlineKeyboardButton(text='Оставить заявку', callback_data='leave_request')
        self.keyboard.add(button_kyrs)
        self.keyboard.add(button_currency)
        self.keyboard.add(button_request)

    def start_message(self, message):
        self.bot.send_message(message.chat.id, f"Здравствуйте, {message.from_user.first_name}!", reply_markup=self.keyboard)

    def handle_buttons(self, call):
        if call.data == "stock_rate":
            sber = Ticker("SBER")

            now = datetime.now()
            start = now - timedelta(days=30)

            start_str = start.strftime("%Y-%m-%d")
            end_str = now.strftime("%Y-%m-%d")

            candles = pd.DataFrame(sber.candles(start=start_str, end=end_str, period='1D'))
            price = candles['close'].iloc[-1]
            candles = candles.set_index('begin')

            if candles.empty:
                self.bot.send_message(call.message.chat.id, "Не удалось загрузить данные.")
                return

            plt.figure(figsize = (10, 5))
            plt.plot(candles.index, candles['close'])
            plt.grid(True)
            plt.title("График Сбера за 30 дней")
            plt.xticks(rotation=45)
            plt.tight_layout()
            plt.savefig('sber.png')
            plt.close()
            self.bot.send_photo(call.message.chat.id, open('sber.png', 'rb'))
            self.bot.send_message(call.message.chat.id, f"Текущая цена Сбера: {price} руб.")

        elif call.data == "currency_rate":
            responce = requests.get("https://www.cbr-xml-daily.ru/daily_json.js", verify=False)
            data = responce.json()

            usd = data["Valute"]["USD"]["Value"]
            eur = data["Valute"]["EUR"]["Value"]

            self.bot.send_message(call.message.chat.id, f"Текущая цена USD: {usd:.2f}, EUR: {eur:.2f}")

        elif call.data == "leave_request":
            self.user_states[call.message.chat.id] = "waiting for name"
            self.bot.send_message(call.message.chat.id, "Как вас зовут?")

    def echo_message(self, message):
        state = self.user_states.get(message.chat.id)

        if state == "waiting for name":
            self.user_states[f"{message.chat.id}_name"] = message.text
            self.user_states[message.chat.id] = "waiting for phone"
            self.bot.send_message(message.chat.id, "Отлично! Теперь ваш номер телефона:")
            return

        elif state == "waiting for phone":
            name = self.user_states.pop(f"{message.chat.id}_name", "друг")
            phone = message.text
            self.user_states.pop(message.chat.id, None)

            self.cursor.execute('''INSERT INTO requests (name, phone) VALUES (?, ?)''', (name, phone))
            self.conn.commit()

            self.bot.send_message(message.chat.id, f"Спасибо за заявку {name}! Мы позвоним по номеру {phone}.")
            return

        self.bot.send_message(message.chat.id, f"Ты написал {message.text}")

    def admin_message(self, message):
        if message.from_user.id != 6034831171:
            self.bot.send_message(message.chat.id, "У вас нет доступа.")
            return

        self.cursor.execute("SELECT name, phone FROM requests")
        rows = self.cursor.fetchall()

        if not rows:
            self.bot.send_message(message.chat.id, "Заявок нет.")
            return

        df = pd.DataFrame(rows, columns=["Имя", "Телефон"])
        file_name = "requests.xlsx"
        df.to_excel(file_name, index=False)

        with open(file_name, "rb") as file:
            self.bot.send_document(message.chat.id, file)

    def register_handlers(self):
        self.bot.message_handler(commands=["start"])(self.start_message)
        self.bot.message_handler(commands=["admin"])(self.admin_message)
        self.bot.callback_query_handler(func = lambda call: True)(self.handle_buttons)
        self.bot.message_handler(content_types= ["text"])(self.echo_message)

    def run_bot(self):
        print("Бот запущен...")
        self.bot.infinity_polling()

TOKEN = os.getenv("BOT_TOKEN")
my_bot = FinanceBot(TOKEN)
my_bot.register_handlers()
my_bot.run_bot()