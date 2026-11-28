"""The few fixed lines. Everything else is written live by the AI in the person's own language.
Non-English lines were drafted by AI: have a native speaker check them before real use.
"""

# First reply, before we know their language. No menu: they just answer in any language.
WELCOME = (
    "Hi, I'm Zuzi 🌻 I'm here to listen, no judging. This chat is private.\n"
    "First, are you safe to chat right now?\n"
    "Tap an answer, type, or send a voice note, in any language. Type 0 anytime to leave."
)

EMERGENCY = (
    "I'm worried about you. Please get help now 💛\n"
    "Police: 10111 (from a cell phone: 112)\n"
    "GBV Command Centre (free, 24/7): 0800 428 428\n"
    "No airtime? Please-call-me: *120*7867#\n"
    "Can't talk? SMS help to 31531"
)

# Neutral on purpose: if someone checks the phone, it looks like nothing.
EXIT = "Thanks, your airtime query is closed."

WELCOME_SMS = ("Hi, this is Zuzi from GRIT. Private chat. Is it safe for you to text right now? "
               "Write in any language. Send STOP any time.")

# Deliberately neutral: a shared phone may be read by someone else. Non-English lines: have a native speaker check.
ACK = {
    "en": "Thank you. Ref {ref}. Tip: you can delete this chat now.",
    "zu": "Ngiyabonga. Inombolo {ref}.",
    "xh": "Enkosi. Inombolo {ref}.",
    "af": "Dankie. Verw {ref}.",
    "st": "Kea leboha. Nomoro {ref}.",
    "pt": "Obrigada. Ref {ref}.",
    "fr": "Merci. Réf {ref}.",
    "sn": "Ndatenda. Ref {ref}.",
}
UNSAFE = {
    "en": "OK. Nothing was saved. Message us again any time.",
    "zu": "Kulungile. Akukho okugciniwe. Sibhalele noma nini.",
    "xh": "Kulungile. Akukho nto igciniweyo. Sibhalele nanini na.",
    "af": "Reg so. Niks is gestoor nie. Stuur weer enige tyd.",
    "pt": "Está bem. Nada foi guardado. Escreva quando quiser.",
    "fr": "D'accord. Rien n'a été enregistré. Écrivez quand vous voulez.",
}

STOP_WORDS = {"stop", "0", "exit", "quit", "end", "yima", "misa", "stopp"}


def pick(table: dict, lang: str, **kw) -> str:
    return table.get(lang, table["en"]).format(**kw)
