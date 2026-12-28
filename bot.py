# Бот для игры «Майнинг-ферма». Нужен только Python 3, без установки библиотек.
import json, time, urllib.parse, urllib.request
from pathlib import Path

TOKEN = __import__('os').environ.get('TELEGRAM_BOT_TOKEN', '')
if not TOKEN:
    raise RuntimeError('Установите переменную окружения TELEGRAM_BOT_TOKEN перед запуском бота.')
GAME_URL = "https://semenkazakov999-art.github.io/mining-farm/"  # ссылка на игру из GitHub Pages

ADMIN_USERNAME = "kakapopa"  # ваш @username в Telegram, без @

# кто кого пригласил, хранится в users.json рядом со скриптом
DB = Path(__file__).with_name("users.json")
users = json.loads(DB.read_text()) if DB.exists() else {}

def register(uid, words):
    """Запоминает нового игрока. Возвращает id пригласившего или None."""
    if uid in users:
        return None
    ref = ""
    if len(words) > 1 and words[0] == "/start" and words[1].startswith("ref"):
        ref = words[1][3:]
    ref = ref if ref in users and ref != uid else None
    users[uid] = ref
    DB.write_text(json.dumps(users))
    return ref

# товары за звёзды: название, цена, монеты
ITEMS = {"c1": ("10 000 монет", 1, 10000), "c2": ("1 000 000 монет", 10, 1000000), "sol": ("Solana: клик x2", 150, 0)}
BUYS = Path(__file__).with_name("buys.json")
buys = json.loads(BUYS.read_text()) if BUYS.exists() else {}
invoices = {}

def paid(uid, payment):
    item = payment["invoice_payload"]
    data = buys.setdefault(uid, {"bought": 0, "has_sol": 0, "charges": []})
    charge = payment["telegram_payment_charge_id"]  # нужен для возврата звёзд
    if charge in data["charges"]:
        return
    data["charges"].append(charge)
    data.setdefault("amounts", {})[charge] = payment["total_amount"]
    data["stars"] = data.get("stars", 0) + payment["total_amount"]
    data["bought"] += ITEMS[item][2]
    if item == "sol":
        data["has_sol"] = 1
    BUYS.write_text(json.dumps(buys))

# юзернеймы игроков, чтобы выдавать монеты по @username
NAMES = Path(__file__).with_name("names.json")
names = json.loads(NAMES.read_text()) if NAMES.exists() else {}

def remember(uid, username):
    username = username.lower()
    if names.get(username or None) == uid:
        return
    for old in [n for n, i in names.items() if i == uid]:
        del names[old]
    if username:
        names[username] = uid
    NAMES.write_text(json.dumps(names))

# профили: имя, первый и последний визит в бота
INFO = Path(__file__).with_name("info.json")
info = json.loads(INFO.read_text()) if INFO.exists() else {}

def today():
    return time.strftime("%Y-%m-%d")

def touch(uid, sender):
    p = info.setdefault(uid, {"first": today(), "messages": 0})
    p["name"] = sender.get("first_name", "")
    p["last"] = today()
    p["messages"] += 1
    INFO.write_text(json.dumps(info))

def stats():
    b = buys.values()
    return ("Статистика\n\n"
            f"Всего игроков: {len(users)}\n"
            f"Новых сегодня: {sum(p['first'] == today() for p in info.values())}\n"
            f"Писали боту сегодня: {sum(p['last'] == today() for p in info.values())}\n"
            f"Пришли по приглашениям: {sum(1 for r in users.values() if r)}\n\n"
            f"Оплат звёздами: {sum(len(d['charges']) for d in b)}\n"
            f"Получено звёзд: {sum(d.get('stars', 0) for d in b)}\n"
            f"Куплено монет: {sum(d['bought'] for d in b)}\n"
            f"Куплено Solana: {sum(d['has_sol'] for d in b)}\n\n"
            f"Выдано вами монет: {sum(d.get('gift', 0) for d in b)}")

def profile(words):
    if len(words) != 2:
        return "Напишите так: /user @username или /user id"
    key = words[1].lstrip("@").lower()
    uid = names.get(key) or (key if key in users else None)
    if not uid:
        return "Игрок не найден."
    p, d = info.get(uid, {}), buys.get(uid, {})
    username = next((n for n, i in names.items() if i == uid), None)
    inviter = users.get(uid)
    return (f"Профиль: {p.get('name') or 'без имени'}\n"
            f"Юзернейм: {'@' + username if username else 'нет'}\nid: {uid}\n"
            f"Первый визит: {p.get('first', 'нет данных')}\nПоследний: {p.get('last', 'нет данных')}\n"
            f"Сообщений боту: {p.get('messages', 0)}\n"
            f"Пригласил друзей: {list(users.values()).count(uid)}\n"
            f"Кто пригласил: {inviter or 'никто'}\n"
            f"Оплат: {len(d.get('charges', []))}, звёзд: {d.get('stars', 0)}\n"
            f"Куплено монет: {d.get('bought', 0)}\n"
            f"Выдано монет: {d.get('gift', 0)}\n"
            f"Solana: {'есть покупка' if d.get('has_sol') else 'не покупал'}")

BANS = Path(__file__).with_name("bans.json")
banned = set(json.loads(BANS.read_text())) if BANS.exists() else set()
ADMIN_COMMANDS = {"/admin", "/stats", "/user", "/broadcast", "/msg", "/giveall", "/take", "/ban", "/unban", "/refund", "/backup"}
MENU = {"inline_keyboard": [
    [{"text": "📊 Статистика", "callback_data": "stats"}, {"text": "👥 Игроки", "callback_data": "players:0"}],
    [{"text": "🏆 Топ приглашений", "callback_data": "topref"}, {"text": "⭐ Топ по звёздам", "callback_data": "topstars"}],
    [{"text": "📖 Все команды", "callback_data": "help"}],
]}

def label(uid):
    return next(("@" + n for n, i in names.items() if i == uid), "id " + uid)

def find(word):
    key = word.lstrip("@").lower()
    return names.get(key) or (key if key in users else None)

def record(uid):
    return buys.setdefault(uid, {"bought": 0, "has_sol": 0, "charges": []})

def save_buys():
    BUYS.write_text(json.dumps(buys))

def send(chat, text, markup=None):
    """Отправляет сообщение. False, если доставить не удалось."""
    try:
        extra = {"reply_markup": markup} if markup else {}
        api("sendMessage", chat_id=chat, text=text[:4000], **extra)
        return True
    except Exception as e:
        print("Не отправлено:", chat, e)
        return False

def screen(name):
    """Текст и кнопки для экрана панели."""
    if name == "stats":
        return stats() + f"\nСписано: {sum(d.get('taken', 0) for d in buys.values())}\nЗабанено: {len(banned)}", MENU
    if name.startswith("players:"):
        page, ids = int(name.split(":")[1]), list(users)[::-1]
        rows = [[{"text": label(u), "callback_data": "user:" + u}] for u in ids[page * 8:page * 8 + 8]]
        nav = []
        if page > 0:
            nav.append({"text": "◀️", "callback_data": f"players:{page - 1}"})
        if (page + 1) * 8 < len(ids):
            nav.append({"text": "▶️", "callback_data": f"players:{page + 1}"})
        nav.append({"text": "Меню", "callback_data": "menu"})
        return f"Игроки: {len(ids)}, страница {page + 1}", {"inline_keyboard": rows + [nav]}
    if name.startswith("user:"):
        return profile(["/user", name[5:]]), MENU
    if name in ("topref", "topstars"):
        if name == "topref":
            score = {u: list(users.values()).count(u) for u in users}
        else:
            score = {u: d.get("stars", 0) for u, d in buys.items()}
        top = sorted((x for x in score.items() if x[1]), key=lambda x: -x[1])[:10]
        return "Топ-10\n\n" + ("\n".join(f"{n}. {label(u)}: {v}" for n, (u, v) in enumerate(top, 1)) or "Пока пусто"), MENU
    if name == "help":
        return ("/give 1000 или /give @username 1000\n/giveall 1000 (всем)\n/take @username 1000 (списать)\n"
                "/user @username\n/msg @username текст\n/broadcast текст (всем)\n"
                "/ban @username и /unban @username\n/refund @username (вернуть звёзды)\n/backup"), MENU
    return "👑 Админ-панель", MENU

def admin_command(uid, command, words, raw):
    if command == "/admin":
        return send(uid, *screen("menu"))
    if command == "/stats":
        return send(uid, *screen("stats"))
    if command == "/user":
        return send(uid, profile(words), MENU)
    if command == "/backup":
        folder = Path(__file__).with_name("backup-" + time.strftime("%Y%m%d-%H%M%S"))
        folder.mkdir()
        for f in (DB, BUYS, NAMES, INFO, BANS):
            if f.exists():
                (folder / f.name).write_text(f.read_text())
        return send(uid, "Копия сохранена в папку " + folder.name)
    if command == "/broadcast":
        parts = raw.split(maxsplit=1)
        if len(parts) < 2:
            return send(uid, "Напишите так: /broadcast текст")
        count = 0
        for u in list(users):
            if u not in banned:
                count += send(u, parts[1])
                time.sleep(0.05)
        return send(uid, f"Рассылка доставлена: {count}")
    if command == "/giveall":
        if len(words) != 2 or not words[1].isdecimal() or len(words[1]) > 15:
            return send(uid, "Напишите так: /giveall 1000")
        for u in users:
            data = record(u)
            data["gift"] = data.get("gift", 0) + int(words[1])
        save_buys()
        return send(uid, "Начислено всем. Игроки получат монеты по новой кнопке «Играть», например после /play.")
    target = find(words[1]) if len(words) > 1 else None
    if not target:
        return send(uid, "Игрок не найден. Пример: /ban @username")
    if command == "/msg":
        parts = raw.split(maxsplit=2)
        if len(parts) < 3:
            return send(uid, "Напишите так: /msg @username текст")
        return send(uid, "Доставлено" if send(target, parts[2]) else "Не доставлено")
    if command == "/take":
        if len(words) != 3 or not words[2].isdecimal() or len(words[2]) > 15:
            return send(uid, "Напишите так: /take @username 1000")
        data = record(target)
        data["taken"] = data.get("taken", 0) + int(words[2])
        save_buys()
        send(target, "С вашего баланса списаны монеты.", play(target, bot_name))
        return send(uid, "Списание записано")
    if command == "/ban" and target == uid:
        return send(uid, "Себя забанить нельзя")
    if command in ("/ban", "/unban"):
        (banned.add if command == "/ban" else banned.discard)(target)
        BANS.write_text(json.dumps(list(banned)))
        return send(uid, ("Забанен: " if command == "/ban" else "Разбанен: ") + label(target))
    data = record(target)  # /refund
    left = [c for c in data["charges"] if c not in data.get("refunded", [])]
    if not left:
        return send(uid, "Возвращать нечего")
    amount = data.get("amounts", {}).get(left[-1], 0)
    if words[2:] != ["да"]:
        return send(uid, f"Вернуть последнюю оплату ({amount or '?'} ⭐)? Напишите: /refund {words[1]} да")
    try:
        api("refundStarPayment", user_id=int(target), telegram_payment_charge_id=left[-1])
    except Exception as e:
        return send(uid, f"Возврат не прошёл: {e}")
    data.setdefault("refunded", []).append(left[-1])
    data["stars"] = max(0, data.get("stars", 0) - amount)
    save_buys()
    return send(uid, "Звёзды возвращены. Товар из игры сам не убирается.")

def admin_give(uid, words):
    """Возвращает (ответ админу, id получателя или None)."""
    if len(words) == 2:
        target = uid
    elif len(words) == 3:
        target = names.get(words[1].lstrip("@").lower())
        if not target:
            return "Игрок не найден. Он должен сначала написать боту /start.", None
    else:
        return "Напишите так: /give @username 1000", None
    reply = give(target, ["/give", words[-1]])
    if not reply.startswith("Готово"):
        return "Напишите так: /give @username 1000", None
    return f"Готово! Выдано монет: {words[-1]}", target

def give(uid, words):
    """Начисляет монеты. Работает только для ADMIN_USERNAME."""
    if len(words) != 2 or not words[1].isdecimal() or len(words[1]) > 15:
        return "Напишите так: /give 1000000"
    data = buys.setdefault(uid, {"bought": 0, "has_sol": 0, "charges": []})
    data["gift"] = data.get("gift", 0) + int(words[1])
    BUYS.write_text(json.dumps(buys))
    return "Готово! Откройте игру кнопкой ниже."

ADMIN_KEY = "3e5b423ac6ea459650674c70530c76a64a45bfb3f850ea26"  # секрет админ-вкладки, никому не показывайте

def play(uid, bot_name):
    refs = list(users.values()).count(uid)
    link = f"https://t.me/{bot_name}?start=ref{uid}"
    data = buys.get(uid, {})
    params = {"refs": refs, "link": link, "bought": data.get("bought", 0), "has_sol": data.get("has_sol", 0), "gift": data.get("gift", 0), "taken": data.get("taken", 0), **invoices}
    if ADMIN_USERNAME and names.get(ADMIN_USERNAME.lower()) == uid:
        params["k"] = ADMIN_KEY
    url = GAME_URL + "?" + urllib.parse.urlencode(params)
    return {"inline_keyboard": [[{"text": "Играть", "web_app": {"url": url}}]]}
ANSWERS = {
    "/start": "Привет! Нажмите «Играть», чтобы открыть ферму.",
    "/play": "Ваша ферма ждёт:",
    "/help": "Кликайте по монете, покупайте оборудование и новые криптовалюты.",
    "/paysupport": "Проблема с оплатой? Напишите: ВАШ_КОНТАКТ",
    "/rules": "Автокликер запрещён: накликанные им монеты списываются.",
}

def api(method, **data):
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{TOKEN}/{method}",
        data=json.dumps(data).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=40) as r:
        return json.load(r)["result"]

bot_name = api("getMe")["username"]
for key, (title, price, _) in ITEMS.items():
    invoices[key] = api("createInvoiceLink", title=title, description=title, payload=key,
                        currency="XTR", prices=[{"label": title, "amount": price}])
print("Бот запущен. Остановить: Ctrl+C")
offset = 0
while True:
    try:
        for u in api("getUpdates", offset=offset, timeout=30):
            offset = u["update_id"] + 1
            query = u.get("pre_checkout_query")
            if query:  # ответить надо за 10 секунд
                ok = query["invoice_payload"] in ITEMS and str(query["from"]["id"]) not in banned
                extra = {} if ok else {"error_message": "Товар недоступен"}
                api("answerPreCheckoutQuery", pre_checkout_query_id=query["id"], ok=ok, **extra)
                continue
            click = u.get("callback_query")
            if click:  # кнопки админ-панели
                api("answerCallbackQuery", callback_query_id=click["id"])
                if ADMIN_USERNAME and click["from"].get("username", "").lower() == ADMIN_USERNAME.lower():
                    send(str(click["from"]["id"]), *screen(click["data"]))
                continue
            msg = u.get("message", {})
            if "successful_payment" in msg:
                uid = str(msg["from"]["id"])
                paid(uid, msg["successful_payment"])
                api("sendMessage", chat_id=uid, text="Оплата получена! Если покупки нет в игре, откройте её этой кнопкой.", reply_markup=play(uid, bot_name))
                continue
            if msg.get("chat", {}).get("type") != "private":
                continue
            words = msg.get("text", "").split()
            command = words[0] if words else ""
            text = ANSWERS.get(command, "Напишите /play, чтобы играть.")
            uid = str(msg["chat"]["id"])
            inviter = register(uid, words)
            username = msg["from"].get("username", "")
            remember(uid, username)
            touch(uid, msg["from"])
            admin = bool(ADMIN_USERNAME) and username.lower() == ADMIN_USERNAME.lower()
            target = None
            if uid in banned and not admin:
                continue
            if admin and command in ADMIN_COMMANDS:
                admin_command(uid, command, words, msg.get("text", ""))
                continue
            if command == "/ref":
                text = f"Ваша ссылка для друзей: https://t.me/{bot_name}?start=ref{uid}"
            if command == "/id":
                text = f"Ваш id: {uid}"
            if command == "/give" and admin:
                text, target = admin_give(uid, words)
            api("sendMessage", chat_id=uid, text=text, reply_markup=play(uid, bot_name))
            if target and target != uid:
                try:
                    api("sendMessage", chat_id=target, text="Вам начислены монеты! Откройте игру, чтобы получить их.", reply_markup=play(target, bot_name))
                except Exception:
                    api("sendMessage", chat_id=uid, text="Монеты записаны, но сообщение игроку не доставлено.")
            if inviter:
                api("sendMessage", chat_id=inviter, text="По вашей ссылке пришёл друг! Откройте игру и заберите награду.", reply_markup=play(inviter, bot_name))
    except Exception as e:
        print("Ошибка:", e)
        time.sleep(5)
