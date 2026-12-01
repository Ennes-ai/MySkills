# Ses Geometrisi: beş isimli grafiğin matematiği

voice-sense bir konuşma kaydından beş grafik üretir (`voice.py viz` veya `listen --viz`). Bu belge her birinin matematiksel olarak ne olduğunu ve nasıl okunacağını anlatır.

**Değişkenler.** Konuşmacının kalibre edilmiş "normal sesi" orijindir.

| Sembol | Anlamı | Birim |
|---|---|---|
| t | zaman | s |
| ΔL | ses seviyesi − normal seviye | dB |
| ΔP | perde, normal perdeye göre: 12·log₂(F0 / F0₀) | yarım ton (st) |
| B | parlaklık: spektral ağırlık merkezi Σf·|X(f)| / Σ|X(f)| | kHz |
| S(t, f) | t anında f frekansındaki enerji (STFT, en güçlü kutuya göre dB) | dB |

Neden logaritmik eksenler? Kulak hem şiddeti hem perdeyi logaritmik algılar: +6 dB her seviyede "belirgin şekilde daha yüksek", +12 st her perdede "bir oktav" duyulur. Bu yüzden ΔL ve ΔP ölçeği algıyla aynı biçimde büyür.

Örnek sayılar 27 saniyelik bir Türkçe kayıttan (sakin anlatım, heyecanlı bir bölüm, fısıltı, bir isimle seslenme).

---

## 1 · Ses Barkodu — iki fonksiyonun basamak grafiği

Her kelime w için iki sayı: ΔL(w) ve ΔP(w). Grafik bunları zaman ekseninde basamak fonksiyonu olarak çizer. **Okuma:** hangi kelimeler normalin dışında, ses mi perde mi. Ses ve perde iki ayrı panelde olduğu için ilişkileri görünmez; sonraki grafikler bunun için.

## 2 · Ses Yörüngesi — R³'te parametrik eğri

γ(t) = (t, ΔL(t), ΔP(t)), her kelime bir nokta.

x = t olduğu için bu aslında f(t) = (ΔL, ΔP) vektör fonksiyonunun **grafiği**; asıl bilgi (ΔL, ΔP) düzlemindeki izdüşümdedir: sesin **faz portresi**.

| Ölçü | Tanım | Örnek | Anlamı |
|---|---|---|---|
| Yay uzunluğu (ΔL, ΔP düzleminde) | Σ ‖f(wᵢ₊₁) − f(wᵢ)‖ | 228 | Toplam ifade hareketi; monoton konuşmada küçük |
| Orijine ortalama uzaklık | ortalama ‖f(w)‖ | 8.3 | Normal sesten tipik sapma |
| En uzak kelime | argmax ‖f(w)‖ | heyecan anındaki bir kelime | Kaydın uç noktası |
| Bölgelerde geçen pay | sevinç: ΔP ≥ 8 · sinir: ΔL ≥ 12, ΔP ≤ 7 | %7 · %10 | Uyarı aşağıda |

**Uyarı.** Kutular bir eğilimdir, duygu değildir. Aynı konuşmacıyla yapılan üçüncü bir testte desen tersine döndü: oynanan sinir hem ses (+19 dB) hem perde (+13.5 st) olarak yükseldi, sevinç ise çoğunlukla ses olarak yükseldi. Kutular iki testten çıkmıştır; kural değildir. Örnekteki "%10 sinir" tamamen bir isimle yüksek sesle seslenmekten geliyor; kayıtta sinir yok. Kutu "yüksek ama perdesi pek yükselmemiş" demektir, nedenini kelimeler söyler.

## 3 · Ses Dağları — gerçek bir yüzey: z = S(t, f)

S: R² → R, yani gerçek bir yüzey. Seviye eğrileri {(t, f) : S(t, f) = c} **eşit enerji konturlarıdır**.

Yüzeyin coğrafyası:
- **Sırtlar = harmonikler.** Sesli konuşmada enerji F0, 2F0, 3F0 … çizgilerinde toplanır. Grafikte k·F0 eğrileri (mavi noktalar) parlak sırtların tam üzerine oturur: ölçülen perde ile spektrumun yapısı birbirini doğrular. Perde yükselince sırtların hepsi birlikte yukarı kıvrılır ve aralarındaki boşluk açılır (aralık = F0).
- **Dikey kolonlar = sürtünmeli ünsüzler** (s, ş, f): harmonik yok, 2-4 kHz'e kadar gürültü. Perdeden bağımsızdır.
- **Bağırma:** sırtların üst katları da parlar, enerji yüksek frekanslara yayılır (spektral eğim düzleşir). Seslenilen isimde 4 kHz'e kadar uzanan parlak kolon bunu gösterir.
- **Fısıltı:** sırt yoktur (ses telleri titreşmez), sadece dağınık gürültü vardır.

| Ölçü | Örnek | Anlamı |
|---|---|---|
| Enerji ağırlık merkezi | 629 Hz | Enerjinin "ortalama yüksekliği"; erkek konuşmasında tipik olarak düşük |
| 1 kHz üstü enerji payı | %16 | Gerginlik veya çaba arttıkça artar |
| Medyan F0 | 115 Hz | Sırtların taban çizgisi |

## 4 · Ses Parmak İzi — olasılık yoğunluğu: z = ρ(ΔL, ΔP)

Sesli her 10 ms'lik kare (ΔL, ΔP) düzleminde bir nokta. Gauss çekirdek yoğunluk tahmini ρ ≥ 0 ve ∬ρ = 1 olan bir yüzey verir: sesin bu düzlemde **zamanını nerede geçirdiği**.

**Seviye eğrileri = en yüksek yoğunluk bölgeleri (HDR).** {ρ ≥ c₀.₅} kümesi zamanın %50'sini içeren en küçük bölgedir; %80 ve %95 için de aynı şekilde.

| Ölçü | Örnek | Anlamı |
|---|---|---|
| Mod (en yüksek tepe) | (+2.6 dB, −0.2 st) | En sık bulunulan durum |
| Ağırlık merkezi μ | (+1.9, +1.8) | Ortalama durum; modun üstünde çünkü yüksek perdeli bir kuyruk var |
| Standart sapmalar | σ_L = 6.6 dB, σ_P = 3.7 st | Ses, perdeden çok daha fazla oynuyor |
| Korelasyon r | +0.28 | Ses yükselince perde de biraz yükselme eğiliminde, ama zayıf |
| Regresyon eğimi | +0.16 st/dB | Ses 10 dB artınca perde ortalama 1.6 st artıyor |
| Ana eksen açısı, eksen oranı | 12°, 1.9 | Bulut ses ekseni boyunca uzamış ve hafifçe yukarı eğik bir elips |
| HDR alanları | %50: 65 · %80: 174 · %95: 436 (dB·st) | Aşağıda |

**Kuyruklar.** İki boyutlu bir Gauss dağılımında %95 bölgesinin alanı %50 bölgesininkinin ln(20)/ln(2) ≈ **4.3** katıdır. Örnekte oran 436/65 ≈ **6.7**. Kuyruklar Gauss'tan ağır: ses zaman zaman "normal bulutun" çok dışına çıkıyor. %95 konturunun **ayrı adacıklara** bölünmesi (yüksek perdede ayrı halkalar) yoğunluğun **çok modlu** olduğunu gösterir. Heyecan anları ana tepeden kopuk ikinci bir durumdur, ana tepenin kuyruğu değildir.

**Parmak izi karşılaştırması.** Aynı kişinin sakin bir kaydının ρ₁ ve heyecanlı bir kaydının ρ₂ yüzeyleri üst üste konulduğunda fark ρ₂ − ρ₁ duygunun sesi **hangi yöne taşıdığını** gösterir. Bu karşılaştırma sayısal olarak da yapılabilir: ortalama vektör farkı, ya da Kullback-Leibler ıraksaması.

## 5 · Ses Uçuşu (R⁴) — R³ × zaman

Her kare bir nokta: x(t) = (ΔL, ΔP, B) ∈ R³. Zaman dördüncü boyut, iki şekilde gösterilir: **renk** (koyu → açık) ve **animasyon** (nokta bu uzayda uçar, 1.5 s'lik bir iz bırakır). Kelime sınırlarında çizgi kopar; her kelime kendi küçük eğrisidir.

**Neden parlaklık?** Yeni bir eksen ancak mevcut eksenlerden bağımsız bilgi taşıyorsa bir boyut ekler. Örnekteki korelasyonlar:

| | r |
|---|---|
| ΔL – ΔP | +0.28 |
| ΔL – B | −0.13 |
| ΔP – B | +0.03 |

B neredeyse bağımsız, yani bulut gerçekten üç boyutlu ve düzleme çökmüyor. Ama dikkat: parlaklık en çok **ünsüzlerden** etkilenir (s, ş → yüksek B). Bu yüzden duygudan çok ses yapısını (fonetik) yansıtır. Duygu için sesli harflerin parlaklığına bakmak gerekir; bu bir sonraki adım olabilir.

**Hız.** Her eksen kendi standart sapmasına bölünerek (birimler eşitlenir) ‖dx/dt‖ hesaplanır. Örnekte medyan 17.9 σ/s. En hızlı geçişler ünsüz-ünlü sınırlarında olur ("sesimi": s → e).

**İzdüşümler.** R³'ü okumanın en güvenilir yolu üç ikili izdüşümdür (ΔL×ΔP, ΔL×B, ΔP×B). PNG bunları renk = zaman olacak şekilde gösterir.

---

## Sırada ne var (fikirler)

- **Parmak izi farkı:** sakin ve heyecanlı kayıtların ρ farkı, KL ıraksaması.
- **Eğrilik ve burulma** κ(t), τ(t): sesin R³'teki yolu ne kadar keskin dönüyor.
- **Sadece sesli harflerde parlaklık:** fonetik gürültüyü ayıklamak.
- **Hedef eğri karşılaştırması:** konuşmanın γ(t) eğrisini istenen bir eğriyle (örneğin Reels anlatımı için) DTW mesafesiyle kıyaslamak.
