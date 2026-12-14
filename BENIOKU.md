# BM6 Bildirim

BM6 otobüsü **Burgaz Sokak** durağına (Haramidere → Beylikdüzü yönü, 29. durak, kod 185301)
yaklaşınca Telegram'a mesaj atar.

- 6 durak kala: "🚌 BM6 geliyor! … ≈N dk"
- 2 durak kala: "🏃 BM6 çok yakın!"
- Karşı yöndeki (Beylikdüzü → Haramidere) otobüsler ve durağı geçmiş olanlar dikkate alınmaz.

## Nerede çalışıyor?

**Bu bilgisayarda, Windows Görev Zamanlayıcı ile** (görev adı `BM6_Bildirim`):
- Hafta içi 07:30'da pencere açmadan başlar, 10:00'da biter.
- Bilgisayar uykudaysa uyandırır; kapalıysa açılınca başlar (10:00'dan sonra açılırsa hiç başlamaz).
- Çıktılar `bm6_gunluk.txt` dosyasına yazılır.
- Telegram bilgileri `telegram_ayar.json` dosyasında (git'e girmez).

GitHub Actions'ta **çalışmaz**: İETT yurt dışı bağlantıları engelliyor (14.12.2026'da denendi,
bağlantı zaman aşımı). GitHub'daki iş akışı bu yüzden kapalı; depo yalnızca kodun yedeği.

## Dosyalar

| Dosya | Ne işe yarar |
|---|---|
| `bm6_bildirim.py` | Takip programı. Ayarlar dosyanın başında. |
| `durak_listesi.json` | Hattın durak sırası. İETT durak servisi cevap vermezse buradan okunur; her çalışmada yenilenir. |
| `telegram_ayar.json` | Bot token'ı ve chat ID (yalnızca bu bilgisayarda). |
| `bm6_gunluk.txt` | Görev Zamanlayıcı ile yapılan çalışmaların kaydı. |

## Elle kullanım

```powershell
python bm6_bildirim.py --konumlar
```
Hattaki otobüsleri ve Burgaz Sokak'a kaç durak kaldığını gösterir.

```powershell
python bm6_bildirim.py --kuru
```
Takibi Telegram'a göndermeden, mesajları ekrana yazarak çalıştırır.

## Aileden birini ekleme

1. Kişi Telegram'da **@YOLLARADUSMEVAKTI_BOT** botunu açar (ya da https://t.me/YOLLARADUSMEVAKTI_BOT bağlantısına dokunur) ve **Başlat / Start**'a basar.
2. 24 saat içinde bu bilgisayarda:

```powershell
python bm6_bildirim.py --abone-ekle
```

Kişiye "✅ Merhaba …" mesajı gider; sonraki bildirimler ona da gelir. Alıcılar `telegram_ayar.json` içindeki `aboneler` listesinde durur; birini çıkarmak için oradan silmek yeterli.

## Görevi durdurma / açma

```powershell
Disable-ScheduledTask BM6_Bildirim
```

```powershell
Enable-ScheduledTask BM6_Bildirim
```

Ayarlar `bm6_bildirim.py` başında: `ILK_UYARI_DURAK`, `SON_UYARI_DURAK`, `DAKIKADA_METRE`.
