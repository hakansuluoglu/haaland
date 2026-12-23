"""Ses servisinin ortak hata siniflari."""


class AyarEksik(RuntimeError):
    """Ayar/anahtar/kurulum eksik: servis bu haliyle baslayamaz ve yeniden
    baslatmak duzeltmez (dinleyici CIKIS_AYAR_EKSIK ile cikar). Gecici
    arizalar (ag, kota) bu sinifla BILDIRILMEZ."""


class GecersizAyar(AyarEksik, ValueError):
    """Ayar var ama degeri taninmiyor (ornegin SES_STT=yanlis)."""
