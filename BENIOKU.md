# BM6 Bildirim

BM6 otobüsü **Burgaz Sokak** durağına (Haramidere → Beylikdüzü yönü, 29. durak, kod 185301)
yaklaşınca Telegram'a mesaj atar.

- 6 durak kala: "🚌 BM6 geliyor! … ≈N dk"
- 2 durak kala: "🏃 BM6 çok yakın!"
- Karşı yöndeki (Beylikdüzü → Haramidere) otobüsler ve durağı geçmiş olanlar dikkate alınmaz.
- Hafta içi 07:30'da GitHub Actions ile başlar, 10:00'da biter.

## Dosyalar

| Dosya | Ne işe yarar |
|---|---|
| `bm6_bildirim.py` | Takip programı. Ayarlar dosyanın başında. |
| `durak_listesi.json` | Hattın durak sırası. İETT durak servisi cevap vermezse buradan okunur; her çalışmada yenilenir. |
| `.github/workflows/bm6.yml` | GitHub'ın her sabah çalıştırdığı iş. |

## Bilgisayarda deneme

```powershell
python bm6_bildirim.py --konumlar
```
Hattaki otobüsleri ve Burgaz Sokak'a kaç durak kaldığını gösterir.

```powershell
python bm6_bildirim.py --kuru
```
Takibi Telegram'a göndermeden, mesajları ekrana yazarak çalıştırır.

## GitHub kurulumu

1. GitHub'da yeni bir depo aç, bu klasördeki dosyaları (`.github` klasörü dahil) yükle.
2. Depo → Settings → Secrets and variables → Actions → **New repository secret**:
   - `TELEGRAM_TOKEN` — BotFather'ın verdiği bot anahtarı
   - `TELEGRAM_CHAT_ID` — mesajın gideceği sohbet numarası
3. Actions sekmesi → **BM6 Bildirim** → **Run workflow** (dakika: 10) ile bir kez dene.
   "✅ takibi başladı" mesajı gelmeli. "⚠️ veri alınamıyor" gelirse İETT GitHub sunucularını engelliyor demektir.

## Dikkat

- **Dakika kotası:** Gizli (private) depoda GitHub ayda 2.000 dakika bedava verir; günde ~150 dk × 22 iş günü ≈ 3.300 dk eder, kota ay ortasında biter.
  **Depoyu herkese açık (public) yapın**: açık depoda süre sınırı yok. Bot anahtarı Secrets'ta durduğu için açık depoda görünmez.
- **60 gün kuralı:** Depoda 60 gün hiç değişiklik olmazsa GitHub zamanlı işleri durdurur ve e-posta atar. E-postadaki bağlantıyla ya da Actions sekmesinden tekrar açılır.
- Ayarlar `bm6_bildirim.py` başında: `ILK_UYARI_DURAK`, `SON_UYARI_DURAK`, `DAKIKADA_METRE`.
