"""The few fixed lines. Everything else is written live by the AI in the person's own language.
Non-English lines were drafted by AI: have a native speaker check them before real use.
"""

# First reply, before we know their language. No menu: they just answer in any language.
WELCOME = (
    "Privé lijn / Private line. Is het nu veilig om te sms'en? Is it safe to text now? "
    "Schrijf in je eigen taal / Write in any language. STOP = einde/end"
)

# Deliberately neutral: a shared phone may be read by someone else.
ACK = {
    "nl": "Dank je. Ref {ref}",
    "en": "Thank you. Ref {ref}",
    "ar": "شكرًا. المرجع {ref}",
    "uk": "Дякуємо. Номер {ref}",
    "tr": "Teşekkürler. Ref {ref}",
    "fa": "سپاس. شماره {ref}",
}
EXIT = {
    "nl": "Gestopt. Er is niets opgeslagen.",
    "en": "Stopped. Nothing was saved.",
    "ar": "توقف. لم يتم حفظ أي شيء.",
    "uk": "Зупинено. Нічого не збережено.",
    "tr": "Durduruldu. Hiçbir şey kaydedilmedi.",
    "fa": "متوقف شد. چیزی ذخیره نشد.",
}
UNSAFE = {
    "nl": "Oké. Er is niets opgeslagen. Stuur later gerust een bericht.",
    "en": "OK. Nothing was saved. Message us again any time.",
    "ar": "حسنًا. لم يتم حفظ أي شيء. راسلنا في أي وقت.",
    "uk": "Добре. Нічого не збережено. Пишіть будь-коли.",
    "tr": "Tamam. Hiçbir şey kaydedilmedi. İstediğin zaman yaz.",
    "fa": "باشه. چیزی ذخیره نشد. هر وقت خواستی پیام بده.",
}

STOP_WORDS = {"stop", "stoppen", "0", "exit", "einde", "klaar", "quit"}


def pick(table: dict, lang: str, **kw) -> str:
    return table.get(lang, table["en"]).format(**kw)
