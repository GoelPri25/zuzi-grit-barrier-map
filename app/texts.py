"""The few fixed lines. Everything else is written live by the AI in the person's own language.
Non-English lines were drafted by AI: have a native speaker check them before real use.
"""

# First reply, before we know their language. No menu: they just answer in any language.
WELCOME = (
    "Hi, I'm Zuzi 🌻 I'm here to listen, no judging. This chat is private.\n"
    "First, are you safe to chat right now?\n"
    "Tap an answer, type, or send a voice note, in any language. Type 0 anytime to leave."
)

# The same welcome, pre-written per language so it is instant and always the same.
# AI-drafted: have native speakers check before real use.
WELCOME_T = {
    "en": WELCOME,
    "zu": ("Sawubona, ngingu-Zuzi 🌻 Ngilapha ukuze ngilalele, angahluleli. Le ngxoxo iyimfihlo.\n"
           "Okokuqala, ingabe uphephile ukuxoxa manje?\n"
           "Thinta impendulo, bhala, noma uthumele umyalezo wezwi. Bhala 0 noma nini ukuze uphume."),
    "xh": ("Molo, ndinguZuzi 🌻 Ndilapha ukuze ndimamele, andigwebi. Le ncoko iyimfihlo.\n"
           "Okokuqala, ingaba ukhuselekile ukuncokola ngoku?\n"
           "Cofa impendulo, bhala, okanye uthumele umyalezo wezwi. Bhala u-0 nanini na ukuze uphume."),
    "af": ("Hallo, ek is Zuzi 🌻 Ek is hier om te luister, sonder om te oordeel. Hierdie gesprek is privaat.\n"
           "Eerstens, is dit veilig vir jou om nou te gesels?\n"
           "Tik 'n antwoord, skryf, of stuur 'n stemboodskap. Tik 0 enige tyd om te verlaat."),
    "st": ("Dumela, ke nna Zuzi 🌻 Ke mona ho mamela, ntle le kahlolo. Moqoqo ona ke lekunutu.\n"
           "Pele, na o bolokehile ho qoqa hona joale?\n"
           "Tobetsa karabo, ngola, kapa o romele molaetsa wa lentswe. Ngola 0 neng kapa neng ho tswa."),
    "tn": ("Dumela, ke nna Zuzi 🌻 Ke fano go reetsa, kwa ntle ga go atlhola. Puisano e ke sephiri.\n"
           "Sa ntlha, a o babalesegile go tlotla jaanong?\n"
           "Tobetsa karabo, kwala, kgotsa o romele molaetsa wa lentswe. Kwala 0 nako nngwe le nngwe go tswa."),
    "nso": ("Thobela, ke nna Zuzi 🌻 Ke fa go theetša, ka ntle le go ahlola. Poledišano ye ke sephiri.\n"
            "Sa pele, na o bolokegile go boledišana bjale?\n"
            "Kgotla karabo, ngwala, goba o romele molaetša wa lentšu. Ngwala 0 nako efe goba efe go tšwa."),
    "ts": ("Avuxeni, hi mina Zuzi 🌻 Ndzi kona ku yingisela, handzi avanyisi. Mbulavurisano lowu i xihundla.\n"
           "Xo sungula, xana u hlayisekile ku vulavula sweswi?\n"
           "Khoma nhlamulo, tsala, kumbe u rhumela rungula ra rito. Tsala 0 nkarhi wun'wana ni wun'wana ku huma."),
    "nl": ("Hoi, ik ben Zuzi 🌻 Ik ben er om te luisteren, zonder oordeel. Dit gesprek is privé.\n"
           "Eerst: is het nu veilig voor je om te chatten?\n"
           "Tik een antwoord, typ, of stuur een spraakbericht, in elke taal. Typ 0 om op elk moment te stoppen."),
}
WELCOME_OPTIONS_T = {
    "en": ["Yes, I'm safe", "Not right now", "I'm in danger"],
    "zu": ["Yebo, ngiphephile", "Hhayi manje", "Ngisengozini"],
    "xh": ["Ewe, ndikhuselekile", "Hayi ngoku", "Ndisengozini"],
    "af": ["Ja, ek is veilig", "Nie nou nie", "Ek is in gevaar"],
    "st": ["E, ke bolokehile", "Eseng hona joale", "Ke kotsing"],
    "tn": ["Ee, ke babalesegile", "E seng jaanong", "Ke mo kotsing"],
    "nso": ["Ee, ke bolokegile", "Aowa bjale", "Ke kotsing"],
    "ts": ["Ina, ndzi hlayisekile", "Ku nga ri sweswi", "Ndzi le khombyeni"],
    "nl": ["Ja, ik ben veilig", "Nu even niet", "Ik ben in gevaar"],
}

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

# SMS welcome per language: plain text, no emoji (keeps it to one cheap SMS). AI-drafted: have native speakers check.
WELCOME_SMS_T = {
    "en": WELCOME_SMS,
    "nl": "Hoi, dit is Zuzi van GRIT. Privégesprek. Is het nu veilig om te sms'en? Schrijf in elke taal. Stuur STOP om te stoppen.",
    "zu": "Sawubona, ngingu-Zuzi we-GRIT. Le ngxoxo iyimfihlo. Ingabe uphephile ukuxoxa manje? Bhala STOP noma nini ukuze uphume.",
    "xh": "Molo, ndinguZuzi weGRIT. Le ncoko iyimfihlo. Ingaba ukhuselekile ukuncokola ngoku? Bhala STOP nanini na ukuze uphume.",
    "af": "Hallo, dis Zuzi van GRIT. Privaat gesprek. Is dit veilig vir jou om nou te gesels? Stuur STOP enige tyd om te verlaat.",
    "st": "Dumela, ke Zuzi wa GRIT. Moqoqo ona ke lekunutu. Na o bolokehile ho qoqa hona joale? Ngola STOP neng kapa neng ho tswa.",
    "tn": "Dumela, ke Zuzi wa GRIT. Puisano e ke sephiri. A o babalesegile go tlotla jaanong? Kwala STOP nako nngwe le nngwe go tswa.",
    "nso": "Thobela, ke Zuzi wa GRIT. Polediano ye ke sephiri. Na o bolokegile go boledisana bjale? Ngwala STOP nako efe goba efe go tswa.",
    "ts": "Avuxeni, hi Zuzi wa GRIT. Mbulavurisano lowu i xihundla. Xana u hlayisekile ku vulavula sweswi? Tsala STOP ku huma.",
}

# Language names in their own language, for the SMS menu.
LANG_NAMES = {"en": "English", "nl": "Nederlands", "zu": "isiZulu", "xh": "isiXhosa", "af": "Afrikaans",
              "st": "Sesotho", "tn": "Setswana", "nso": "Sepedi", "ts": "Xitsonga", "ar": "Arabic",
              "tr": "Türkçe", "pl": "Polski", "fr": "Français", "pt": "Português"}

# A text that is only one of these switches the language (any channel). Codes and names, lower case.
LANG_WORDS = {w: code for code, words in {
    "en": ["en", "eng", "english", "engels"],
    "nl": ["nl", "nederlands", "dutch", "ned", "hollands"],
    "zu": ["zu", "zulu", "isizulu"], "xh": ["xh", "xhosa", "isixhosa"], "af": ["af", "afrikaans"],
    "st": ["st", "sesotho", "sotho"], "tn": ["tn", "setswana", "tswana"], "nso": ["nso", "sepedi", "pedi"],
    "ts": ["ts", "xitsonga", "tsonga"],
    "ar": ["ar", "arabic", "arabisch", "عربي", "العربية"], "tr": ["tr", "turkish", "turks", "türkçe", "turkce"],
    "pl": ["pl", "polish", "pools", "polski"], "fr": ["fr", "french", "frans", "français", "francais"],
    "pt": ["pt", "portuguese", "portugees", "português", "portugues"],
}.items() for w in words}


def lang_menu(codes: list) -> str:
    """'Language: reply NL Nederlands, EN English, …' — one line under the SMS welcome."""
    return "Language? Reply " + ", ".join(f"{c.upper()} {LANG_NAMES.get(c, c)}" for c in codes) + "."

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
