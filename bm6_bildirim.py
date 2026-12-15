"""
BM6 otobüsü Burgaz Sokak durağına (Haramidere -> Beylikdüzü yönü) yaklaşınca
Telegram bildirimi gönderir.

Nasıl çalışır:
    İETT her otobüs için yönünü ve "en yakın durak kodunu" veriyor. Hattın durak
    sırası da İETT'den çekiliyor. Böylece "Burgaz Sokak'a kaç durak kaldı" doğrudan
    hesaplanır; kuş uçuşu mesafe ya da yön tahmini gerekmez.

Kurulum:
    pip install requests
Çalıştırma:
    python bm6_bildirim.py              -> takip başlar
    python bm6_bildirim.py --konumlar   -> hattaki otobüsleri ve kalan durak sayısını listeler
    python bm6_bildirim.py --kuru       -> Telegram'a göndermeden, mesajları ekrana yazarak takip eder
    python bm6_bildirim.py --abone-ekle -> bota "Başlat" diyen aile üyelerini alıcılara ekler
"""
import json, math, os, re, sys, time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import requests

KLASOR = os.path.dirname(os.path.abspath(__file__))

# pythonw ile (pencere açmadan) çalışınca çıktıyı günlük dosyasına yaz
if sys.stdout is None:
    sys.stdout = sys.stderr = open(os.path.join(KLASOR, "bm6_gunluk.txt"), "a", encoding="utf-8")
else:
    # Konsol/yönlendirme Türkçe kod sayfasındaysa emoji yüzünden çökmesin
    for _akis in (sys.stdout, sys.stderr):
        try:
            _akis.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def _yerel_ayar():
    """Telegram bilgileri: önce ortam değişkeni, yoksa telegram_ayar.json (git'e girmez)."""
    try:
        with open(os.path.join(KLASOR, "telegram_ayar.json"), encoding="utf-8") as fp:
            return json.load(fp)
    except (OSError, ValueError):
        return {}


_AYAR = _yerel_ayar()

# ================== AYARLAR ==================
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN") or _AYAR.get("token", "")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID") or str(_AYAR.get("chat_id", ""))
# Bildirim gidecek herkes: ana sohbet + "--abone-ekle" ile eklenen aile üyeleri
ALICILAR = list(dict.fromkeys(
    [c.strip() for c in TELEGRAM_CHAT_ID.split(",") if c.strip()]
    + [str(a["id"]) for a in _AYAR.get("aboneler", [])]))

# Takip ne zamana kadar sürsün? BITIS_SAATI doluysa o saatte durur (İstanbul saati);
# boşsa CALISMA_DAKIKA kadar çalışır (elle başlatmada kullanılır).
BITIS_SAATI = os.environ.get("BITIS_SAATI", "")            # örn. "10:00"
for _a in sys.argv:                                         # ya da: --bitis=10:00
    if _a.startswith("--bitis="):
        BITIS_SAATI = _a.split("=", 1)[1]
CALISMA_DAKIKA = int(os.environ.get("CALISMA_DAKIKA", "150") or "150")

HAT_KODU = "BM6"
YON = "D"                    # D = Haramidere -> Beylikdüzü, G = Beylikdüzü -> Haramidere
HEDEF_DURAK_KODU = "185301"  # BURGAZ SOKAK (D yönü, 29. durak)
DURAK_ADI = "Burgaz Sokak"

ILK_UYARI_DURAK = 6          # bu kadar durak kala ilk bildirim
SON_UYARI_DURAK = 2          # bu kadar durak kala "çık artık" bildirimi
DAKIKADA_METRE = 250         # süre tahmini için ortalama hız (~15 km/s, duraklar dahil)
KONTROL_ARALIGI = 30         # saniye; otobüs yakınken
UZAK_KONTROL_ARALIGI = 75    # saniye; yakında otobüs yokken (İETT sık sorguyu kısıtlıyor)
ESKI_KONUM_SN = 300         # bundan eski konum bilgisi dikkate alınmaz
# =============================================

TZ = ZoneInfo("Europe/Istanbul")
KONUM_URL = "https://api.ibb.gov.tr/iett/FiloDurum/SeferGerceklesme.asmx"
DURAK_URL = "https://api.ibb.gov.tr/iett/ibb/ibb.asmx"
DURAK_ONBELLEK = os.path.join(KLASOR, "durak_listesi.json")
KURU = "--kuru" in sys.argv


def simdi():
    return datetime.now(TZ)


def log(*a):
    print(simdi().strftime("%H:%M:%S"), *a, flush=True)


def soap(url, metot, govde_ic):
    govde = f"""<?xml version="1.0" encoding="utf-8"?>
<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/">
  <soap:Body>
    <{metot} xmlns="http://tempuri.org/">{govde_ic}</{metot}>
  </soap:Body>
</soap:Envelope>"""
    r = requests.post(url, data=govde.encode("utf-8"), timeout=20,
                      headers={"Content-Type": "text/xml; charset=utf-8",
                               "SOAPAction": f'"http://tempuri.org/{metot}"'})
    r.raise_for_status()
    return r.text


def otobus_konumlari():
    """Hattaki tüm araçların konumları. Servis hata verirse None, araç yoksa [] döner.
    Tek istek atılır: İETT çok sık sorgulanınca erişimi kısıtlıyor ("Policy Falsified")."""
    try:
        metin = soap(KONUM_URL, "GetHatOtoKonum_json", f"<HatKodu>{HAT_KODU}</HatKodu>")
        m = re.search(r"<GetHatOtoKonum_jsonResult>(.*?)</GetHatOtoKonum_jsonResult>", metin, re.S)
        return json.loads(m.group(1).strip()) if m and m.group(1).strip() else []
    except Exception as e:
        log("Konum servisi hatası:", str(e)[:120])
        return None


def tr_baslik(s):
    """'FATİH SULTAN MEHMET' -> 'Fatih Sultan Mehmet' (Türkçe İ/ı doğru)."""
    kucuk = s.strip().replace("İ", "i").replace("I", "ı").lower()
    return " ".join(k[:1].replace("i", "İ").replace("ı", "I").upper() + k[1:] for k in kucuk.split())


def durak_listesi():
    """Seçilen yöndeki durakları sırasıyla döndürür: [{kod, ad, enlem, boylam}, ...]"""
    try:
        metin = soap(DURAK_URL, "DurakDetay_GYY", f"<hat_kodu>{HAT_KODU}</hat_kodu>")
        satirlar = []
        for t in re.findall(r"<Table[^>]*>(.*?)</Table>", metin, re.S):
            f = dict(re.findall(r"<(\w+)>(.*?)</\1>", t, re.S))
            if f.get("YON") == YON:
                satirlar.append((int(f["SIRANO"]), {
                    "kod": f["DURAKKODU"].strip(), "ad": tr_baslik(f["DURAKADI"]),
                    "enlem": float(f["YKOORDINATI"]), "boylam": float(f["XKOORDINATI"])}))
        duraklar = [d for _, d in sorted(satirlar, key=lambda x: x[0])]
        if duraklar:
            with open(DURAK_ONBELLEK, "w", encoding="utf-8") as fp:
                json.dump(duraklar, fp, ensure_ascii=False, indent=1)
            return duraklar
    except Exception as e:
        log("Durak servisi hatası:", e)
    # Servis cevap vermezse son kaydedilen liste kullanılır
    with open(DURAK_ONBELLEK, encoding="utf-8") as fp:
        log("Durak listesi önbellekten okundu.")
        return json.load(fp)


def mesafe(lat1, lon1, lat2, lon2):
    R = 6371000
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R * math.asin(math.sqrt(a))


def telegram_gonder(mesaj):
    if KURU or not TELEGRAM_TOKEN:
        log("[TELEGRAM]", mesaj.replace("\n", " | "))
        return
    log("Gönderildi:", mesaj.replace("\n", " | "))
    for chat_id in ALICILAR:
        try:
            r = requests.post(f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage",
                              data={"chat_id": chat_id, "text": mesaj}, timeout=10)
            if not r.ok:
                log("Telegram reddetti:", chat_id, r.status_code, r.text[:200])
        except Exception as e:
            log("Telegram hatası:", chat_id, e)


def abone_ekle():
    """Bota son 24 saatte mesaj yazan (Başlat'a basan) kişileri alıcı listesine ekler."""
    ayar_yolu = os.path.join(KLASOR, "telegram_ayar.json")
    ayar = _yerel_ayar()
    if not ayar.get("token"):
        raise SystemExit("telegram_ayar.json okunamadı; önce Telegram kurulumunu yapın.")
    aboneler = ayar.setdefault("aboneler", [])
    bilinen = set(ALICILAR)
    r = requests.get(f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/getUpdates", timeout=15).json()
    yeni = []
    for u in r.get("result", []):
        sohbet = (u.get("message") or {}).get("chat") or {}
        if sohbet.get("type") != "private" or str(sohbet.get("id")) in bilinen:
            continue
        ad = f'{sohbet.get("first_name", "")} {sohbet.get("last_name", "")}'.strip()
        aboneler.append({"id": sohbet["id"], "ad": ad})
        bilinen.add(str(sohbet["id"]))
        yeni.append((sohbet["id"], ad))
    with open(ayar_yolu, "w", encoding="utf-8") as fp:
        json.dump(ayar, fp, ensure_ascii=False, indent=1)
    for chat_id, ad in yeni:
        requests.post(f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage", timeout=10,
                      data={"chat_id": chat_id, "text": f"✅ Merhaba {ad}! BM6 Burgaz Sokak bildirimleri artık sana da gelecek."})
    print("Eklenen:", ", ".join(a for _, a in yeni) if yeni else "yeni kişi yok (bota Başlat'a basıldı mı?)")
    print("Tüm alıcılar:", ", ".join(a["ad"] for a in aboneler) or "-", "+ ana sohbet")


class Hat:
    def __init__(self):
        self.duraklar = durak_listesi()
        self.sira = {d["kod"]: i for i, d in enumerate(self.duraklar)}
        if HEDEF_DURAK_KODU not in self.sira:
            raise SystemExit(f"Hedef durak {HEDEF_DURAK_KODU} {HAT_KODU} {YON} yönünde bulunamadı.")
        self.hedef = self.sira[HEDEF_DURAK_KODU]
        # Her duraktan hedefe güzergah boyunca kalan mesafe (durak arası kuş uçuşu toplamı)
        self.kalan_m = [0.0] * len(self.duraklar)
        for i in range(self.hedef - 1, -1, -1):
            a, b = self.duraklar[i], self.duraklar[i + 1]
            self.kalan_m[i] = self.kalan_m[i + 1] + mesafe(a["enlem"], a["boylam"], b["enlem"], b["boylam"])

    def konum_sirasi(self, arac):
        """Aracın bu yöndeki durak sırası; bulunamazsa None."""
        kod = str(arac.get("yakinDurakKodu", "")).strip()
        if kod in self.sira:
            return self.sira[kod]
        # Kod listede yoksa koordinata en yakın durak (yalnızca 300 m içindeyse)
        try:
            lat, lon = float(arac["enlem"]), float(arac["boylam"])
        except (KeyError, ValueError):
            return None
        en_iyi = min(range(len(self.duraklar)),
                     key=lambda i: mesafe(lat, lon, self.duraklar[i]["enlem"], self.duraklar[i]["boylam"]))
        d = self.duraklar[en_iyi]
        return en_iyi if mesafe(lat, lon, d["enlem"], d["boylam"]) < 300 else None


def dogru_yonde(arac):
    return str(arac.get("guzergahkodu", "")).startswith(f"{HAT_KODU}_{YON}")


def taze_mi(arac):
    try:
        t = datetime.strptime(arac["son_konum_zamani"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=TZ)
    except (KeyError, ValueError):
        return True  # zaman yoksa eleme
    return (simdi() - t).total_seconds() <= ESKI_KONUM_SN


def konumlari_listele():
    hat = Hat()
    print(f"{DURAK_ADI}: {YON} yönünde {hat.hedef + 1}. durak ({len(hat.duraklar)} durak)\n")
    for a in otobus_konumlari() or []:
        s = hat.konum_sirasi(a) if dogru_yonde(a) else None
        if s is None:
            durum = "karşı yönde" if not dogru_yonde(a) else "durağı bulunamadı"
        elif s > hat.hedef:
            durum = f"durağı geçti ({hat.duraklar[s]['ad']})"
        else:
            durum = f"{hat.hedef - s} durak kaldı, ~{hat.kalan_m[s]:.0f} m ({hat.duraklar[s]['ad']})"
        print(f'{a.get("kapino")}  {a.get("guzergahkodu")}  {a.get("son_konum_zamani", "")}  {durum}')


def bitis_zamani():
    if BITIS_SAATI:
        sa, dk = map(int, BITIS_SAATI.split(":"))
        b = simdi().replace(hour=sa, minute=dk, second=0, microsecond=0)
        if b > simdi():
            return b
        # Bilgisayar geç açıldıysa (örn. 10:30) boşuna bildirim gönderme
        log(f"Bitiş saati {BITIS_SAATI} geçmiş, takip başlatılmadı.")
        raise SystemExit(0)
    return simdi() + timedelta(minutes=CALISMA_DAKIKA)


def takip():
    hat = Hat()
    bitis = bitis_zamani()
    uyarilar = {}  # kapino -> bu seferde gönderilen uyarılar {"ilk", "son"}
    telegram_gonder(f"✅ {HAT_KODU} takibi başladı ({DURAK_ADI}, Haramidere → Beylikdüzü). "
                    f"Bitiş: {bitis.strftime('%H:%M')}")
    log("Takip başladı, bitiş", bitis.strftime("%H:%M"))
    hata_sayac = 0
    hata_bildirildi = False

    while simdi() < bitis:
        araclar = otobus_konumlari()
        if araclar is None:
            # Hata: giderek seyrelerek tekrar dene (1, 2, 4, 5, 5... dk); kısıtlamayı uzatmamak için
            hata_sayac += 1
            if hata_sayac == 4 and not hata_bildirildi:
                telegram_gonder("⚠️ İETT servisi şu an cevap vermiyor; takip arka planda denemeye devam ediyor.")
                hata_bildirildi = True
            time.sleep(min(300, 60 * 2 ** (hata_sayac - 1)))
            continue
        if hata_bildirildi:
            telegram_gonder("✅ İETT servisi yeniden cevap veriyor, takip sürüyor.")
        hata_sayac, hata_bildirildi = 0, False

        en_yakin = None  # durağa gelmekte olan en yakın otobüsün kalan durak sayısı
        for a in araclar:
            kapino = a.get("kapino")
            if not dogru_yonde(a) or not taze_mi(a):
                continue
            s = hat.konum_sirasi(a)
            if s is None:
                continue
            if s > hat.hedef:
                uyarilar.pop(kapino, None)  # durağı geçti; bir sonraki tur için sıfırla
                continue
            kalan = hat.hedef - s
            en_yakin = kalan if en_yakin is None else min(en_yakin, kalan)
            gonderilen = uyarilar.setdefault(kapino, set())
            m = hat.kalan_m[s]
            dk = max(1, round(m / DAKIKADA_METRE))
            simdiki = hat.duraklar[s]["ad"]

            if kalan <= SON_UYARI_DURAK and "son" not in gonderilen:
                telegram_gonder(f"🏃 {HAT_KODU} çok yakın! {DURAK_ADI}'a {kalan} durak (≈{dk} dk)\n"
                                f"Şu an: {simdiki} | Kapı no: {kapino}")
                gonderilen.update({"ilk", "son"})
            elif kalan <= ILK_UYARI_DURAK and "ilk" not in gonderilen:
                telegram_gonder(f"🚌 {HAT_KODU} geliyor! {DURAK_ADI}'a {kalan} durak, ~{m:.0f} m (≈{dk} dk)\n"
                                f"Şu an: {simdiki} | Kapı no: {kapino}")
                gonderilen.add("ilk")

        # Otobüs yakındaysa sık, uzaktaysa seyrek sor
        yakin = en_yakin is not None and en_yakin <= ILK_UYARI_DURAK + 4
        time.sleep(KONTROL_ARALIGI if yakin else UZAK_KONTROL_ARALIGI)

    telegram_gonder(f"⏹ {HAT_KODU} takibi bitti.")


if __name__ == "__main__":
    if "--konumlar" in sys.argv:
        konumlari_listele()
    elif "--abone-ekle" in sys.argv:
        abone_ekle()
    else:
        takip()
