# Agent Skills Rehberi

> Araştırma tarihi: 2026-12-01. Kaynaklar en altta. Claude Code'a özgü alanlar zamanla değişebilir; önemli bir şeye güvenmeden önce resmi dokümana bak.

## 1. Skill nedir?

Skill, bir AI ajanına **belirli bir işi nasıl yapacağını öğreten bir klasördür**. İçinde en az bir `SKILL.md` dosyası olur: üstte YAML frontmatter (isim + açıklama), altta Markdown talimatlar. İsteğe bağlı olarak script, referans dokümanı ve şablon dosyaları da içerebilir.

```
pdf-isleme/
├── SKILL.md          # zorunlu: frontmatter + talimatlar
├── scripts/          # çalıştırılacak kod (okunmaz, çalıştırılır)
├── references/       # gerektiğinde okunacak dokümanlar
└── assets/           # şablonlar, örnek dosyalar
```

- Anthropic Ekim 2025'te Claude özelliği olarak çıkardı, **18 Aralık 2025'te açık standart** olarak yayınladı ([agentskills.io](https://agentskills.io/specification)).
- Bugün aynı `SKILL.md` formatını Claude Code, claude.ai, Claude API, OpenAI Codex, Cursor, GitHub Copilot / VS Code, Gemini CLI ve daha birçok araç okuyor. Yani **bir kere yaz, her yerde kullan**.

## 2. Sistem nasıl çalışıyor? (Progressive disclosure)

Skill'lerin asıl gücü, bağlamı (context) gereksiz doldurmamaları. Üç katmanda yükleniyor:

| Katman | Ne yüklenir | Ne zaman | Maliyet |
|---|---|---|---|
| 1. Metadata | `name` + `description` | Oturum başında, her zaman | ~100 token / skill |
| 2. Talimatlar | `SKILL.md` gövdesi | İstek açıklamayla eşleşince | < 5000 token önerilir |
| 3. Kaynaklar | `references/`, `scripts/`, `assets/` | Sadece gerektiğinde | Script'ler çalıştırılır, okunmaz |

**Sonuç:** 100 skill yüklü olsa bile ajan başta sadece açıklamaları görür. Bu yüzden **`description` alanı skill'in en kritik parçası** — ajan skill'i açıp açmayacağına sadece ona bakarak karar verir.

## 3. Ne zaman skill, ne zaman başka bir şey?

| Araç | Ne için | Ne zaman yüklenir |
|---|---|---|
| **CLAUDE.md / AGENTS.md** | Projenin her zaman geçerli kuralları (kod stili, komutlar) | Her istekte, sürekli |
| **Skill** | Tekrar eden bir iş akışı / uzmanlık ("şunu şöyle yap") | Açıklama eşleşince |
| **MCP sunucusu** | Dış sisteme bağlantı (DB, API, Notion, Unity) | Araç olarak hep hazır |
| **Subagent** | İzole bağlam, farklı model/araç setiyle devredilen iş | Çağrıldığında |
| **Hook** | Ajandan bağımsız, her seferinde *kesin* çalışması gereken şey (lint, format) | Olay tetikleyince |
| **Plugin** | Yukarıdakilerin paketlenmiş, kurulabilir hali | Kurulunca |

**Karar kuralları:**
- Ajana aynı şeyi **3. kez anlatıyorsan** → skill yap.
- CLAUDE.md'deki bir bölüm **adım adım prosedüre** dönüştüyse → skill'e taşı (CLAUDE.md'yi < 200 satır tut).
- Bilgi **her istekte** lazımsa → CLAUDE.md. Sadece bazı işlerde lazımsa → skill.
- **Dış veri/araç** gerekiyorsa → MCP. "MCP aracı verir, skill oyun planını verir." İkisi birlikte iyi çalışır.
- Kural **asla atlanmamalıysa** → hook (skill'e ajan uymayabilir, hook'a uyulmak zorunda).

## 4. Frontmatter alanları

### Açık standart (her araçta geçerli)

| Alan | Zorunlu | Kural |
|---|---|---|
| `name` | Evet | Max 64 karakter, sadece küçük harf / rakam / `-`. `-` ile başlayamaz/bitemez, `--` içeremez. **Klasör adıyla aynı olmalı.** `anthropic` / `claude` kelimelerini içermemeli. |
| `description` | Evet | 1–1024 karakter. Ne yaptığı + ne zaman kullanılacağı. |
| `license` | Hayır | Kısa lisans adı |
| `compatibility` | Hayır | Max 500 karakter, ortam gereksinimleri |
| `metadata` | Hayır | string → string map (ör. `version`, `author`) |
| `allowed-tools` | Hayır | Deneysel. Ör. `Bash(git:*) Read` |

> **Taşınabilirlik için sadece bu 6 alanı kullan.** claude.ai'ye yüklenen veya API ile kullanılan skill'lerde başka alan **hata verir**.

### Claude Code'a özgü ek alanlar

| Alan | Ne yapar |
|---|---|
| `when_to_use` | Açıklamaya eklenen ek tetikleme metni |
| `disable-model-invocation: true` | Sadece `/skill-adi` ile elle çalışır, Claude kendiliğinden açmaz (deploy gibi riskli işler için) |
| `user-invocable: false` | `/` menüsünde görünmez, sadece Claude kullanır (arka plan bilgisi) |
| `argument-hint`, `arguments` | `/skill arg1 arg2` için argüman tanımı |
| `allowed-tools` / `disallowed-tools` | Skill çalışırken izin istemeden kullanılacak / yasaklanacak araçlar |
| `model`, `effort` | Bu skill için model ve düşünme seviyesi |
| `context: fork` + `agent` | Skill'i ayrı bir subagent'ta izole çalıştır |
| `paths` | Sadece belirli dosya glob'larında aktif ol |
| `hooks` | Skill çalışırken hook kaydet |
| `shell` | `bash` veya `powershell` |

Gövde içinde kullanılabilenler: `$ARGUMENTS`, `$0` `$1`..., `${CLAUDE_SKILL_DIR}`, `${CLAUDE_PROJECT_DIR}` ve `` !`komut` `` (komut çıktısı skill yüklenirken içeriğe gömülür).

## 5. Skill nasıl tasarlanır? (Best practices)

### 5.1 Açıklama (description) yazımı — en önemli kısım
- **Üçüncü şahıs** yaz: "Processes Excel files..." ✅ — "I can help you..." ❌
- **Ne + ne zaman** içersin, kullanıcının kullanacağı **anahtar kelimeleri** koy.
- ❌ `Helps with documents`
- ✅ `Extract text and tables from PDF files, fill forms, merge documents. Use when working with PDF files or when the user mentions PDFs, forms, or document extraction.`
- Not: Açıklamayı İngilizce yazmak genelde daha iyi tetiklenir; ama kullanıcı Türkçe konuşuyorsa Türkçe tetik kelimeleri de ekle ("PDF", "form doldur" gibi).

### 5.2 İsimlendirme
- Gerund (fiil+ing) önerilir: `processing-pdfs`, `testing-code`, `writing-documentation`.
- Kaçın: `helper`, `utils`, `tools`, `data`, `files` gibi belirsiz isimler.

### 5.3 Kısa ve öz ol
- "Claude zaten akıllı" varsay. Her paragrafa sor: *Buna gerçekten ihtiyacı var mı?*
- `SKILL.md` gövdesi **< 500 satır**. Uzarsa ayrı dosyalara böl.
- Referans dosyaları SKILL.md'den **sadece bir seviye derin** olsun (A → B → C zincirleri yarım okunur).
- 100 satırı aşan referans dosyalarının başına içindekiler koy.

### 5.4 Serbestlik derecesi
| Derece | Ne zaman | Nasıl |
|---|---|---|
| Yüksek | Birçok doğru yol var (kod review, tasarım) | Prensip / sezgi metni |
| Orta | Tercih edilen bir kalıp var | Pseudocode, parametreli script |
| Düşük | Kırılgan, sırası önemli iş (migration, deploy) | Tam script, "komutu değiştirme" |

### 5.5 İş akışları ve doğrulama
- Karmaşık işleri **numaralı adımlar + kopyalanabilir checklist** olarak yaz.
- **Geri besleme döngüsü** kur: çalıştır → doğrula → düzelt → tekrar. "Doğrulama geçmeden ilerleme."
- Riskli işlemlerde **planla → doğrula → uygula**.

### 5.6 Script'ler
- Hatayı ajana bırakma, script içinde çöz; anlamlı hata mesajı ver.
- Sihirli sayı kullanma (`TIMEOUT = 30  # neden 30`).
- Gerekli paketleri listele; kurulu olduğunu varsayma.
- Yollarda **her zaman `/`** kullan (Windows'ta bile `scripts/x.py`, `scripts\x.py` değil).

### 5.7 Önce test, sonra skill (eval-driven)
1. Ajanı **skill olmadan** gerçek bir görevde çalıştır, nerede hata yaptığını not et.
2. Bu hataları yakalayan **en az 3 test senaryosu** yaz.
3. Sadece o boşlukları kapatan **minimum** talimatı yaz.
4. Tekrar test et, iyileştir. ("Claude A yazar, Claude B gerçek işte dener.")
5. Kullanacağın tüm modellerle dene (Haiku daha fazla detay ister).

### 5.8 Kaçınılacaklar
Zamana bağlı bilgi ("2025'ten sonra..."), çok fazla seçenek sunmak (bir varsayılan + bir kaçış yolu ver), tutarsız terimler, derin dosya zincirleri, Windows yolları.

## 6. Nasıl entegre edilir?

### Claude Code'da konumlar
| Kapsam | Yol | Not |
|---|---|---|
| Kişisel (tüm projeler) | `~/.claude/skills/<isim>/SKILL.md` | Windows: `C:\Users\<sen>\.claude\skills\` |
| Proje (git'e commit) | `<proje>/.claude/skills/<isim>/SKILL.md` | Takımla paylaşılır |
| Plugin | `<plugin>/skills/<isim>/SKILL.md` | `/plugin-adi:skill-adi` |

Öncelik: enterprise > kişisel > proje.

### Diğer araçlar
- **Codex:** `.agents/skills/`, `~/.agents/skills/`
- **Cursor:** `.cursor/skills/`, `~/.agents/skills/`; ayrıca `.claude/skills/` okur
- **Copilot / VS Code:** `.github/skills/`; ayrıca `.claude/skills/` ve `.agents/skills/` okur

### Bu repodan projelere bağlama (önerilen yol)
Skill'leri burada tek yerde tut, projelere **symlink** ver; böylece burada güncellediğin her şey projelere anında yansır:

```powershell
# Proje bazlı (yönetici yetkisi veya Developer Mode gerekir)
New-Item -ItemType SymbolicLink -Path "D:\ProjeA\.claude\skills\skill-adi" -Target "D:\MySkills\skills\skill-adi"
```

Alternatifler: dosyayı kopyalamak (basit ama senkron kalmaz), ya da ileride repoyu bir **Claude Code plugin**'ine çevirip `/plugin install` ile kurmak (en temiz dağıtım yolu).

### Doğrulama
```powershell
npx skills-ref validate ./skills/skill-adi
```
(Referans validator: [github.com/agentskills/agentskills](https://github.com/agentskills/agentskills))

## 7. Yeni skill checklist'i
- [ ] `name` klasör adıyla aynı, küçük harf + tire
- [ ] `description`: üçüncü şahıs, ne + ne zaman, anahtar kelimeler
- [ ] `SKILL.md` < 500 satır, detaylar ayrı dosyada (1 seviye)
- [ ] İş akışı numaralı adımlar + doğrulama döngüsü
- [ ] Script'ler hatayı kendisi ele alıyor, bağımlılıklar yazılı
- [ ] Yollar `/` ile
- [ ] En az 3 gerçek senaryoda test edildi

## Kaynaklar
- [Agent Skills spesifikasyonu – agentskills.io](https://agentskills.io/specification)
- [Skill authoring best practices – Claude Platform Docs](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices)
- [Skills – Claude Code Docs](https://code.claude.com/docs/en/skills)
- [Features overview – Claude Code Docs](https://code.claude.com/docs/en/features-overview)
- [Skills explained – Claude blog](https://claude.com/blog/skills-explained)
- [Agent Skills as an Open Standard – paperclipped.de](https://www.paperclipped.de/en/blog/agent-skills-open-standard-interoperability/)
- [Agent Skills Ecosystem Report 2026 – agentman.ai](https://agentman.ai/blog/agent-skills-ecosystem-report-2026)
