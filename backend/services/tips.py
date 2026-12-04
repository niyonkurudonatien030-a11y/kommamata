"""Daily "Did you know?" tips (1.6): staying safe online, and what AmataShield can do for you.

Everyone gets the same tip on the same day (the tip of the day is also shown on the homepage and in the community
corner). A user gets at most one tip a day, inside the app only (never by email), and can switch tips off in
Me > Settings. The Kinyarwanda texts are drafts for the owner's review, like the rest of the translation workbook."""
from datetime import date

from ..common import iso

# id, kind ('safety' | 'app'), English, Kinyarwanda, link opened from the notification
TIPS = [
    ("pin", "safety", "Nobody from AmataShield, MTN, Airtel or the authorities will ever ask for your MoMo PIN, password or a code. Anyone who asks is a thief.",
     "Nta muntu wa AmataShield, MTN, Airtel cyangwa w'inzego za Leta uzigera agusaba PIN ya MoMo, ijambo ry'ibanga cyangwa kode. Ukubaza ibyo ni umujura.", "/legal.html#report"),
    ("analytics", "app", "My analytics shows what you sold or bought, the money you earned and the partners you deal with most.",
     "'My analytics' ikwereka ibyo wagurishije cyangwa waguze, amafaranga winjije n'abo mukorana kenshi.", "#/analytics"),
    ("fake_payment", "safety", "A payment SMS can be fake. Check your real MoMo balance (*182#) before you confirm a payment in AmataShield.",
     "Ubutumwa bw'iyishyurwa bushobora kuba ari impimbano. Banza urebe amafaranga ufite kuri MoMo (*182#) mbere yo kwemeza iyishyurwa muri AmataShield.", "#/deals"),
    ("chat", "app", "Each deal has its own chat for the seller, the buyer and the driver. Messages cannot be deleted, so they stay as proof.",
     "Buri sezerano rifite ikiganiro cyaryo cy'ugurisha, ugura n'umushoferi. Ubutumwa ntibusibwa, bityo bukaba ikimenyetso.", "#/deals"),
    ("links", "safety", "Do not open links from people you do not know. A fake link can steal your password. AmataShield's only address is the one you use now.",
     "Ntugafungure amahuza (links) uhawe n'abantu utazi. Ihuza ry'impimbano rishobora kwiba ijambo ry'ibanga ryawe.", None),
    ("lactometer", "app", "Photograph the lactometer at pickup and on arrival. The photo and the time are saved and cannot be changed, so nobody can argue later.",
     "Fotora lactometer igihe cyo gufata amata n'igihe agezeyo. Ifoto n'isaha birabikwa kandi ntibihindurwa, ntawe uzajya impaka nyuma.", "#/deals"),
    ("password", "safety", "Use a password nobody can guess and do not use the same one as your email or Facebook. Never share it, not even with family.",
     "Koresha ijambo ry'ibanga ritoroshye kumenya, ritandukanye n'irya email cyangwa Facebook. Ntuzarisangize n'umuryango.", "#/settings"),
    ("report", "app", "Something wrong in a deal? Press Report on the deal or profile. We look at scams and threats first and take crimes to the authorities ourselves.",
     "Hari ikitagenda neza mu isezerano? Kanda 'Report' ku isezerano cyangwa ku mwirondoro. Uburiganya n'iterabwoba tubyitaho mbere.", "/legal.html#report"),
    ("outside_pay", "safety", "Never pay or send milk outside the deal recorded in AmataShield. Without the record, nobody can prove what was agreed.",
     "Ntukishyure cyangwa ngo wohereze amata hanze y'isezerano ryanditswe muri AmataShield. Nta nyandiko, ntawabasha kwerekana ibyo mwumvikanyeho.", None),
    ("follow", "app", "Follow good farmers and buyers. You get a notification when they post milk or a buy request.",
     "Kurikira (follow) aborozi n'abaguzi beza. Uzajya umenyeshwa igihe bashyizeho amata cyangwa icyifuzo cyo kugura.", "#/following"),
    ("cooling", "app", "Milk should travel cold: at 4 °C or below, or no more than 2 hours without cooling. Write the agreed transit time in your listing.",
     "Amata agomba gutwarwa akonje: kuri 4 °C cyangwa munsi yaho, cyangwa ntarenze amasaha 2 adakonjeshejwe. Andika igihe cyemewe cy'urugendo mu itangazo ryawe.", "#/listing/new"),
    ("impersonation", "safety", "Someone using a friend's name can still be a thief. If a friend asks for money by message, call them on their usual number first.",
     "Ukwiyitirira inshuti yawe ashobora kuba umujura. Inshuti ikwatse amafaranga mu butumwa, banza uyihamagare ku nimero isanzwe.", None),
    ("verified", "app", "The Verified badge shows that staff checked a person's documents. Upload yours in Me > Get verified so people trust you.",
     "Ikirango 'Verified' cyerekana ko abakozi bagenzuye ibyangombwa by'umuntu. Ohereza ibyawe kugira ngo bakwizere.", "#/verify"),
    ("public_wifi", "safety", "On public Wi-Fi, do not log in to your bank or MoMo. Log out of AmataShield when you use someone else's phone.",
     "Kuri Wi-Fi rusange, ntukinjire muri banki cyangwa MoMo. Sohoka muri AmataShield niba wakoresheje telefoni y'undi.", None),
    ("drivers", "app", "Need transport? Post a delivery job in the deal. Riders and drivers apply with their wage and you choose one.",
     "Ukeneye uwutwara amata? Shyiraho akazi ko kuyatwara mu isezerano. Abamotari n'abashoferi basaba bavuga igihembo, ugahitamo umwe.", "#/deals"),
    ("updates", "safety", "Keep your phone updated and install apps only from the Play Store or from people you trust. Fake apps steal data.",
     "Vugurura telefoni yawe kandi ushyiremo porogaramu zo muri Play Store cyangwa izo wizeye gusa. Porogaramu z'impimbano ziba amakuru.", None),
    ("inka", "app", "The Inka corner is yours: share a photo of your cow, amazina y'inka, ibyivugo, sayings or milk words. Choose if it shows on the homepage.",
     "Inka corner ni iyanyu: sangiza ifoto y'inka yawe, amazina y'inka, ibyivugo, imigani cyangwa amagambo y'amata.", "#/community"),
    ("privacy_photo", "safety", "Before you post a photo, check that it shows no ID card, phone number or bank paper. AmataShield removes the hidden location from photos.",
     "Mbere yo gushyiraho ifoto, reba ko itagaragaza indangamuntu, nimero ya telefoni cyangwa impapuro za banki.", "#/community"),
    ("dispute", "app", "If milk or payment goes wrong, open a dispute in the deal. Staff read the records and the photos and help you agree.",
     "Iyo amata cyangwa iyishyurwa bitagenze neza, fungura impaka (dispute) mu isezerano. Abakozi basoma inyandiko n'amafoto bakabafasha kumvikana.", "#/disputes"),
    ("sim_swap", "safety", "If your phone suddenly has no network for a long time, call your network provider: someone may be trying to take your number (SIM swap).",
     "Telefoni yawe ibuze umurongo igihe kirekire, hamagara sosiyete y'itumanaho: hashobora kuba hari ushaka kwiba nimero yawe.", None),
    ("offline", "app", "No internet? Your deals are safe on the server. Open AmataShield again when you have network: nothing is lost.",
     "Nta murandasi? Amasezerano yawe abitswe neza kuri seriveri. Ongera ufungure AmataShield ubonye umurongo: nta kizimira.", None),
    ("too_good", "safety", "A price that is far too good is a warning sign. Check the person's ratings and Verified badge before you book.",
     "Igiciro kiri hasi cyane ni ikimenyetso cyo kwitonda. Reba amanota y'umuntu n'ikirango 'Verified' mbere yo kubika.", "#/market"),
    ("booking_time", "app", "When someone books your milk, you have 3 minutes to confirm. Turn on alerts so you hear it in time.",
     "Iyo umuntu abitse amata yawe, ufite iminota 3 yo kwemeza. Fungura 'alerts' kugira ngo ubimenye ku gihe.", "#/settings"),
    ("screen_lock", "safety", "Lock your phone with a PIN or pattern. If it is lost, nobody can open your MoMo, WhatsApp or AmataShield.",
     "Funga telefoni yawe ukoresheje PIN cyangwa igishushanyo. Nibura, ntawe uzafungura MoMo, WhatsApp cyangwa AmataShield yawe.", None),
    ("install", "app", "Add AmataShield to your home screen: in Chrome, tap the menu and 'Install app'. It opens like a normal app.",
     "Shyira AmataShield ku rupapuro rw'ibanze rwa telefoni: muri Chrome, kanda menu hanyuma 'Install app'.", None),
    ("rumours", "safety", "Sharing false news or insults online can be a crime in Rwanda (Law 60/2018). Keep chats and posts respectful.",
     "Gukwirakwiza amakuru y'ibinyoma cyangwa ibitutsi kuri murandasi bishobora kuba icyaha mu Rwanda. Ganira kandi wandike mu kinyabupfura.", "/legal.html#conduct"),
]
TIPS_BY_ID = {t[0]: t for t in TIPS}


def tip_of_day(day=None):
    """Everyone sees the same tip on the same day."""
    d = day or date.today()
    return TIPS[d.toordinal() % len(TIPS)]


def tip_json(t, lang="en"):
    return {"id": t[0], "kind": t[1], "text": t[3] if lang == "rw" else t[2], "en": t[2], "rw": t[3], "link": t[4]}


def maybe_send(db, user):
    """Give this user today's tip once, in the app only. Called when the app opens. Returns the tip or None."""
    if not user or user["role"] == "admin" or not user["daily_tips"] or user["account_status"] != "active":
        return None
    day = date.today().isoformat()
    t = tip_of_day()
    cur = db.execute("INSERT OR IGNORE INTO daily_tips_sent (user_id, day, tip_id) VALUES (?,?,?)", (user["id"], day, t[0]))
    if cur.rowcount == 0:
        return None
    text = t[3] if user["language"] == "rw" else t[2]
    prefix = "Wari uzi ko? " if user["language"] == "rw" else "Did you know? "
    db.execute("INSERT INTO notifications (user_id, message, link, created_at) VALUES (?,?,?,?)",
               (user["id"], prefix + text, t[4], iso()))
    return t
