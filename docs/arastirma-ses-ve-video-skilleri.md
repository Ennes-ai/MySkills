# Araştırma: Ses Algılama + Video Editleme Skill'leri

> Tarih: 2026-12-01 · Ortam: Windows 11, Python 3.13, FFmpeg 9, RTX 5060 (8 GB)

İki fikir var ve ikisi **aynı çekirdeğe** dayanıyor: sesi alıp sayısal ve duygusal olarak ölçmek.

1. **`voice-sense`**: Konuşurken sesinin şiddetini, perdesini, hızını ve duygusunu ajanın anlayacağı metne çeviren skill. *(Zamanla büyüyecek olan bu.)*
2. **`reels-editor`**: Instagram oyun videoları için sesi temizleyen, analiz eden ve videoyu CapCut'a hazır hale getiren video editleme ajanı. *(Daha sabit kalacak olan bu.)*

---

## 0. En önemli gerçek: Claude sesini hiç duymuyor

Masaüstü uygulamasında sesli konuştuğunda ses önce **metne çevriliyor**, Claude'a sadece metin gidiyor. Ses seviyesi, ton ve duygu bu çeviride tamamen kayboluyor. Claude'un "fark ettiği" şey yalnızca kelimeler.

**Sonuç:** Skill'in işi, sesi **kendisi kaydetmek veya almak**, ölçmek ve sonucu Claude'un okuyabileceği metne çevirmek. Bunu Python script'leri yapacak.

---

## 1. "30 desibel" meselesi: mutlak değil, göreli ölçmeliyiz

| Durum | Gerçek ses basıncı (dB SPL) |
|---|---|
| Fısıltı | ~30 dB |
| Normal konuşma | ~60 dB |
| Yüksek sesle konuşma | ~70 dB |
| Bağırma | ~80–90 dB |

Yani gerçek dünyada "30 dB" fısıltı demek. Ama asıl sorun şu: **mikrofon dB SPL ölçmez, dBFS ölçer.** dBFS dijital sinyal seviyesidir (0 = en yüksek, değerler eksi). Mikrofonun hassasiyetine ve gain ayarına göre aynı bağırış -30 dBFS de çıkabilir, -10 dBFS de. Bu ikisini birbirine dönüştürmenin tek yolu kalibrasyon: bilinen bir sesi çalıp, telefonda bir ses ölçer uygulamasıyla ölçüp aradaki farkı (offset) kaydetmek.

**Öneri:** Mutlak eşik yerine **senin normal konuşmana göre** ölçelim.
1. İlk kurulumda 20–30 saniye normal konuşursun. Bu senin baseline'ın olur.
2. Sonra her kelime "baseline'dan kaç dB yüksek veya düşük" diye ölçülür:
   - `+6 dB` → vurgulu veya yüksek
   - `+12 dB` → bağırıyor
   - `-8 dB` → kısık, fısıltıya yakın
3. İstersen sonradan telefonla tek seferlik bir kalibrasyon yapıp gerçek dB SPL de gösterebiliriz. Bu opsiyonel bir eklenti olur.

Bu yaklaşım mikrofon değişse bile doğru çalışır. "Sinirlendi mi?" sorusunu da zaten mutlak dB değil, **normalinden sapma** cevaplıyor.

---

## 2. `voice-sense`: ne ölçülebilir, hangi araçla?

| Özellik | Ne anlatıyor | Araç | Güvenilirlik |
|---|---|---|---|
| Şiddet (loudness) | Bağırma / fısıltı / vurgu | `numpy` RMS, A-weighting; `parselmouth` intensity | ✅ Çok yüksek |
| Perde (pitch, F0) | Heyecan, soru tonu, tatlı/sert konuşma | `parselmouth` (Praat) veya `librosa.pyin` | ✅ Yüksek |
| Konuşma hızı | Telaş, heyecan, sakinlik | Whisper kelime zamanları → hece/saniye | ✅ Yüksek |
| Kelime bazlı ölçüm | "**CLAUDE** diye bağırdı" | `faster-whisper` / `WhisperX` kelime zaman damgaları + yukarıdaki ölçümler | ⚠️ Türkçe hizalama test edilmeli |
| Uyarılmışlık (arousal) | Sakin ↔ heyecanlı/sinirli | Akustik özelliklerden kural tabanlı + SER modeli | ✅ İyi, dilden pek bağımsız |
| Duygu kategorisi | Sinirli / mutlu / üzgün / nötr | `emotion2vec` (açık kaynak SER) | ⚠️ Orta, Türkçede test gerekli |
| Olumlu/olumsuz (valence) | Tatlı mı, kızgın mı | Ses modelleri zayıf. **Claude metinden + akustikten birlikte çıkarır** | ⚠️ Orta |

**Önemli bulgular:**
- **Arousal (enerji) sesten kolay okunur, valence (olumlu/olumsuz) zor okunur.** Bağırmanın sinirden mi sevinçten mi geldiğini ayırmak için en iyi kaynak, Claude'un kelimeleri ve bağlamı yorumlaması. Bu yüzden skill ham sayıları ve kategorileri vermeli, son yorumu Claude yapmalı.
- **Lisans önemli, çünkü bunu public paylaşacaksın:**
  - audeering'in wav2vec2 boyutsal modeli **CC BY-NC-SA**, yani ticari kullanım yasak.
  - MERaLiON-SER **MIT** lisanslı ama İngilizce ve Güneydoğu Asya dillerine odaklı.
  - emotion2vec açık kaynak, lisansını kurulumda ayrıca doğrulayacağız.
  - Skill model ağırlıklarını repoya koymamalı, kullanıcının makinesinde indirmeli.
- **Whisper'ın kendi kelime zamanları birkaç saniye kayabiliyor.** WhisperX bunu wav2vec2 hizalamasıyla düzeltiyor. Türkçe hizalama modelini ilk prototipte test edeceğiz. Yoksa faster-whisper'ın `word_timestamps` özelliğiyle devam ederiz.

### Claude'a giden çıktı nasıl görünecek?

```
[ses analizi · baseline -24 dBFS · 4.2 sn]
"CLAUDE  bak  şuna"
 CLAUDE → +13 dB (bağırma), pitch +4 yarım ton, hızlı
 bak    → +2 dB, normal
 şuna   → +5 dB (vurgu), düşen ton
Genel: yüksek enerji (arousal 0.81), duygu tahmini: sinirli %58 / heyecanlı %31
```

Bu metin ile birlikte bir de JSON (ham sayılar) ve isteğe bağlı bir grafik (PNG) çıkacak. Claude PNG'yi görebiliyor.

### Entegrasyon seçenekleri (basitten gelişmişe)

| Seviye | Nasıl çalışır | Not |
|---|---|---|
| **v1: `/voice` skill'i** | Script mikrofonu dinler, sessizlik olunca durur, analiz eder. Claude sonucu okur. | En kolayı, hemen yapılabilir |
| **v2: dosya analizi** | Var olan bir ses veya video dosyasını analiz eder | Video skill'i de bunu kullanır |
| **v3: push-to-talk + hook** | Kısayol tuşuyla kaydedersin. Script hem metni hem ses analizini hazırlar. Bir `UserPromptSubmit` hook'u analizi mesajına otomatik ekler. | "Claude her mesajımda sesimi anlasın" hedefi bu |
| **v4: canlı izleme** | Arka planda sürekli dinleme, anlık duygu grafiği | İleride |

### Sinüs/kosinüs fikri: evet, yapılabilir ve işe yarar

Konuşmanın **enerji eğrisi** (zamana göre dB) ve **perde eğrisi** çıkarılır, sonra bir **hedef eğriyle** karşılaştırılır:
- Hedef eğriyi sen verirsin. Örnek: "hook'ta yüksek başla, ortada sakinleş, sonda tekrar yüksel."
- Script iki eğrinin uyumunu ölçer (korelasyon, DTW) ve nerede saptığını söyler: "3.–5. saniyede düz kalmışsın, burada yükselmen lazım."
- Bu, Reels anlatımı için gerçek bir **ses koçu** olur. İki skill'in birleştiği nokta da tam burası.

---

## 3. `reels-editor`: CapCut ve video ses işleme

### CapCut'ın gerçek durumu
- **CapCut'ın resmi bir API'si yok.** Mevcut tüm "CapCut API"ler topluluk projesi ve proje dosyasını (`draft_content.json`) doğrudan yazıyor.
- **CapCut International'ın draft'ları düz JSON**, yani okunabilir ve yazılabilir. Çince sürüm JianYing 6.0+ ise şifreli. Senin kullandığın International olmalı. Bunu ilk adımda kontrol ederiz.
- Topluluk araçları:
  - **pyCapCut**: Python ile CapCut draft'ı üretir. Taşınma süreci devam ediyor, bazı özellikleri eksik. **Lisansı belirtilmemiş**, bu public bir proje için risk. Draft'ı dışa aktarmak için Windows'ta CapCut gerekiyor (sende zaten var).
  - **VectCutAPI**: HTTP servisi. Draft üretir, sonra CapCut'ta açıp ince ayar yapılır.
  - **capcut-cli**: Node tabanlı. Draft JSON'unu düzenler ve format/şifreleme dokümanları içerir.
- **Risk:** CapCut her güncellemede draft formatını değiştirebilir. Bazı CapCut 8.x ve 9.x sürümlerinin eski şablonlardan üretilmiş draft'ları reddettiği raporlanmış.

### Önerilen mimari: ağır işi Python yapar, CapCut son dokunuş için kalır

```
ham video
  │
  ├─ 1. Sesi çıkar ve ölç (FFmpeg)
  ├─ 2. Ses analizi (voice-sense çekirdeği): dB eğrisi, sessizlikler, vurgu/duygu, enerji grafiği
  ├─ 3. Ses temizleme:
  │     • gürültü → DeepFilterNet (hafif, konuşmaya özel)
  │     • müzik/oyun sesi ile konuşmayı ayırma → Demucs
  │     • loudness → -14 LUFS, true peak -1 dBTP (Reels için yaygın hedef)
  ├─ 4. Transkript + altyazı (faster-whisper)
  ├─ 5. Kurgu kararı: sessizlik/tekrar kesme, hook kontrolü, ses koçu raporu
  │
  └─ ÇIKTI (ikisinden biri veya ikisi):
        a) Hazır MP4 (FFmpeg ile render)
        b) CapCut draft'ı (pyCapCut ile) → Sude CapCut'ta açıp yaratıcı son dokunuşu yapar
```

Bu yapıda CapCut formatı değişse bile kırılan tek şey (b) çıktısı olur. Sesi düzeltme ve analiz etme kısmı çalışmaya devam eder.

### Claude videoyu nasıl "izleyecek"
Claude videoyu doğrudan izleyemez, sadece kareleri görür. Doğru yöntem, **browser-use/video-use** projesinin kullandığı yöntem: video bir **metin raporuna** çevrilir. Raporda transkript, zaman çizgisi, ses ve enerji analizi ve birkaç seçilmiş kare olur. Böylece 45 milyon token yerine yaklaşık 12 KB metinle bütün video anlaşılır. Bizim ses analizimiz tam olarak Claude'un "kulağı" olacak.

### Mevcut referans projeler (tekerleği yeniden icat etmeyelim)
| Proje | Ne işe yarar | Bizim için |
|---|---|---|
| **browser-use/video-use** | Claude Code / Codex için hazır **video editleme skill'i**: transkript → EDL → render → kendi kendini kontrol | **En iyi referans.** Mimarisini incele, lisans uygunsa üstüne kur |
| **MakeMyClip/editor** (MIT) | Sessizlik ve tekrar kesme, altyazı, FFmpeg üzerine MCP | Sessizlik kesme mantığı |
| **DaVinci Resolve MCP'leri** | Resolve'u Python API'siyle yönetir | Resmi API'si olan alternatif, ama Studio (ücretli) gerektiriyor |
| **pyCapCut / VectCutAPI** | CapCut draft üretimi | CapCut çıktısı için |

---

## 4. İki skill'in ortak mimarisi

İki skill de aynı ses çekirdeğini kullanacağı için repo şöyle olmalı:

```
MySkills/
├── skills/
│   ├── voice-sense/
│   │   ├── SKILL.md
│   │   ├── scripts/        # record.py, analyze.py, plot.py, compare_contour.py
│   │   └── references/     # eşikler, duygu modeli notları
│   └── reels-editor/
│       ├── SKILL.md
│       ├── scripts/        # extract.py, clean_audio.py, loudnorm.py, captions.py, capcut_export.py
│       └── references/     # stüdyo tarzı, Reels kuralları, CapCut notları
└── packages/
    └── audiocore/          # ortak Python paketi: ölçüm, pitch, kelime hizalama, SER
```

- **Dağıtım:** Repo ileride bir **Claude Code plugin**'ine çevrilir. Plugin'ler ortak kodu paylaşabilir. Public paylaşımda kurulum tek komut olur (`/plugin install`).
- **Model ağırlıkları** repoya girmez, ilk çalıştırmada indirilir.
- **Lisans:** Repo için MIT öneririm. Bağımlılıkların lisansları README'de listelenir.

## 5. Önerilen yol haritası

| Adım | Ne | Çıktı |
|---|---|---|
| 1 | `audiocore`: dosyadan dB eğrisi, pitch, sessizlik, faster-whisper kelime zamanları | Bir ses dosyasından kelime bazlı rapor |
| 2 | `voice-sense` v1: mikrofondan kayıt + baseline + `/voice` | "CLAUDE diye bağırdın, +13 dB" seviyesi |
| 3 | Duygu katmanı: emotion2vec + arousal kuralları, Türkçe test | Duygu tahmini |
| 4 | `reels-editor` v1: ses temizleme + -14 LUFS + altyazı + ses raporu → MP4 | Gerçek bir Reels videosunda deneme |
| 5 | Hedef eğri karşılaştırma (sinüs/kosinüs fikri) + grafik | Ses koçu |
| 6 | CapCut draft çıktısı (pyCapCut, lisans netleşince) | Sude'ye CapCut'ta açılır proje |
| 7 | `voice-sense` v3: push-to-talk + hook | Her mesajda ses algısı |

## Kaynaklar
- [emotion2vec (arXiv)](https://arxiv.org/pdf/2312.15185) · [MERaLiON-SER (arXiv)](https://arxiv.org/pdf/2511.04914) · [audeering w2v2-how-to](https://github.com/audeering/w2v2-how-to) · [Akustik vs LLM duygu analizi (arXiv 2605.22732)](https://arxiv.org/abs/2605.22732)
- [Parselmouth & Praat](https://lingualab.github.io/speechmetryflow/audio/parselmouth) · [pitch/loudness örneği (HF)](https://huggingface.co/spaces/kevinwang676/NeuCoSVC-demo/raw/main/utils/pitch_ld_extraction.py) · [WhisperX](https://github.com/m-bain/whisperx) · [Whisper Turkish (arXiv)](https://arxiv.org/html/2303.00747v2)
- [dBFS → dB SPL (JUCE forum)](https://forum.juce.com/t/how-to-convert-decibels-dbfs-to-real-db-spl/36856) · [psiaudio kalibrasyon](https://psiexperiment.github.io/psiaudio/_sources/gallery/calibration-basics.rst.txt)
- [pyCapCut](https://github.com/GuanYixuan/pyCapCut) · [pyJianYingDraft](https://github.com/GuanYixuan/pyJianYingDraft) · [VectCutAPI](https://github.com/sun-guannan/VectCutAPI) · [capcut-cli şifreleme notları](https://github.com/renezander030/capcut-cli/blob/master/docs/jianying-encryption.md) · [CapCut API 2026 (wireflow)](https://www.wireflow.ai/blog/capcut-api) · [CapCut & AI (Voyager)](https://voyager.so/resources/apps/capcut)
- [browser-use/video-use](https://github.com/browser-use/video-use) · [MakeMyClip/editor](https://github.com/MakeMyClip/editor) · [Video MCP karşılaştırması](https://github.com/a1adams/mcp-servers-for-video-editing) · [Tella: video MCP'leri](https://www.tella.com/blog/best-mcp-servers-for-video-editing)
- [DeepFilterNet (arXiv)](https://arxiv.org/pdf/2110.05588) · [Demucs + DeepFilterNet Cadenza raporu](https://arxiv.org/pdf/2404.11116)
- [LUFS hedefleri 2026 (forasoft)](https://www.forasoft.com/learn/audio-for-video/articles-audio/lufs-targets-per-platform-2026) · [-14 LUFS standardı (DEV)](https://dev.to/arthurvalle1_a2586dd2b4bc/mastering-for-reels-tiktok-and-youtube-shorts-the-lufs-14-standard-2ck5)
