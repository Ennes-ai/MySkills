__NAME__ - CapCut projesi (Mac)
=================================

İçinde: video klipler, altyazılar, kod kartları, müzik ve ses efektleri.
Hepsi CapCut'ta ayrı ayrı düzenlenebilir.

BAŞLAMADAN
- CapCut güncel olsun (proje CapCut 9.9 ile yapıldı; eski sürüm
  "güncelle" diyebilir). CapCut > Güncellemeleri denetle.
- CapCut'ı en az bir kez açmış olman yeterli.

KURULUM (otomatik, önerilen)
1. Zip'i çift tıkla, açılsın. "__NAME___capcut" klasörü çıkar.
2. Klasörün içindeki "CapCut'a_kur.command" dosyasına SAĞ TIKLA -> "Aç".
   (Çift tıklarsan Mac "tanınmayan geliştirici" diyebilir; sağ tık -> Aç
   bunu bir kez geçer. Sorarsa yine "Aç" de.)
3. Terminal penceresi açılır, CapCut'ı kapatır, projeyi kopyalar,
   "Tamam!" yazar. Enter'a bas.
4. CapCut'ı aç. Projeler listesinde "__NAME__" olacak. Tıkla.

KURULUM (elle, script çalışmazsa)
1. CapCut'ı kapat.
2. Finder'da Cmd+Shift+G -> şunu yapıştır:
   ~/Movies/CapCut/User Data/Projects/com.lveditor.draft
3. "__NAME__" klasörünü oraya sürükle.
4. O klasörün içindeki "draft_meta_info.json" dosyasını TextEdit ile aç,
   "__DRAFT_ROOT__" yazan İKİ yeri şu yolla değiştir (kendi kullanıcı adınla):
   /Users/KULLANICI_ADIN/Movies/CapCut/User Data/Projects/com.lveditor.draft
   Kaydet.
5. CapCut'ı aç.

ZAMAN ÇİZELGESİNDE NE VAR
- Üst iz: altyazılar ve kod kartları (her biri ayrı PNG; sil, kaydır, uzat).
- Ana iz: video klipler (sert kesimler, müziğin vuruşlarında).
- Ses izi 1: müzik.  Ses izi 2: ses efektleri (boom, whoosh).

BİLİNEN FARKLAR (render edilen mp4'e göre)
- İlk klipteki yavaş yaklaşma (zoom) ve yazıların giriş/çıkış
  animasyonları CapCut'a geçmiyor: yazılar sabit duruyor. İstersen
  CapCut'ta Animasyon > Giriş ekleyebilirsin.
- Altyazıları değiştirmek için PNG'yi silip CapCut'ın Metin aracıyla
  yazabilirsin, ya da projeyi yapan kişiye söyle, yeni PNG'ler üretilir.
