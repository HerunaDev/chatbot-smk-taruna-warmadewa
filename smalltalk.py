"""Penanganan sapaan/basa-basi tanpa memanggil embedding atau LLM."""

import re

WELCOME = (
    "Halo! 👋 Saya asisten virtual SMK Taruna Warmadewa.\n\n"
    "Kamu bisa tanya seputar:\n"
    "• Pendaftaran (SPMB)\n"
    "• Jurusan (DKV & Perhotelan)\n"
    "• Biaya\n"
    "• Fasilitas\n"
    "• Mata pelajaran\n"
    "• Kontak & alamat sekolah\n\n"
    "Silakan ketik pertanyaanmu."
)
THANKS_REPLY = "Sama-sama! 😊 Kalau ada pertanyaan lain tentang SMK Taruna Warmadewa, silakan tanya ya."
ACK_REPLY = "Siap! Kalau ada pertanyaan lain, silakan tanya ya 😊"
BYE_REPLY = "Terima kasih sudah menghubungi SMK Taruna Warmadewa. Sampai jumpa! 👋"

_FILLER = {"kak", "kakak", "kk", "min", "admin", "bu", "ibu", "pak", "bapak", "ya", "yaa",
           "dong", "nih", "sekolah", "smk", "taruna", "warmadewa", "bot"}
_GREET = {"halo", "hallo", "hai", "hi", "hello", "hey", "p", "permisi", "pagi", "siang", "sore",
          "malam", "selamat", "assalamualaikum", "assalamu", "alaikum", "wr", "wb", "salam",
          "om", "swastyastu", "tes", "test", "tess", "testing", "ping"}
_THANKS = {"makasih", "terima", "kasih", "terimakasih", "trimakasih", "thanks", "thank", "you",
           "thx", "trims", "tks", "mksh"}
_ACK = {"ok", "oke", "okay", "okey", "oks", "siap", "baik", "sip", "sipp", "noted", "mantap"}
_BYE = {"dadah", "bye", "sampai", "jumpa", "dah"}
_IDENTITY = {"siapa ini", "ini siapa", "kamu siapa", "siapa kamu", "anda siapa", "ini bot",
             "kamu bot", "ini bot ya", "kamu bot ya"}


def _normalize(text: str) -> str:
    text = re.sub(r"(.)\1{2,}", r"\1", text.lower())  # "haloooo" -> "halo"
    return " ".join(re.findall(r"[a-z0-9]+", text))


def match_smalltalk(text: str):
    """Return teks balasan jika `text` murni basa-basi, selain itu None.

    Pesan hanya dianggap basa-basi bila SEMUA katanya termasuk kosakata sapaan,
    jadi "halo, cara daftar gimana?" tetap diproses sebagai pertanyaan.
    """
    norm = _normalize(text or "")
    if not norm:
        return None
    if norm in _IDENTITY:
        return WELCOME
    tokens = set(norm.split())
    for vocab, reply in ((_GREET, WELCOME), (_THANKS, THANKS_REPLY),
                         (_ACK, ACK_REPLY), (_BYE, BYE_REPLY)):
        if tokens & vocab and tokens <= (vocab | _FILLER):
            return reply
    return None
