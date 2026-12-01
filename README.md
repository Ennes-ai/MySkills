# MySkills

AI ile geliştirdiğim **Agent Skill**'lerin deposu. Her skill kendi klasöründe, bir `SKILL.md` dosyası ve isteğe bağlı yardımcı dosyalarla (scripts, references, assets) birlikte duruyor.

## Yapı

```
MySkills/
├── skills/          # Her skill bir klasör: skills/<skill-adi>/SKILL.md
├── packages/
│   └── audiocore/   # Ortak ses analiz paketi (kelime bazlı dB, perde, hız)
├── templates/       # Yeni skill başlatmak için şablon
└── docs/            # Araştırma notları ve tasarım rehberi
```

Detaylı rehber: [docs/agent-skills-rehberi.md](docs/agent-skills-rehberi.md)

## Skill'ler

| Skill | Ne yapar | Durum |
|---|---|---|
| [voice-sense](skills/voice-sense/SKILL.md) | Ajanın sesini *nasıl* konuştuğunu duymasını sağlar: kelime bazlı bağırma/fısıltı, perde, tonlama, hız | v0.1 |
| [reels-editor](skills/reels-editor/SKILL.md) | Ham çekimden kurgu planıyla bitmiş 9:16 video yapar (kadraj, altyazı, meme/kod kartı, -14 LUFS) ve Reels/TikTok/Shorts videolarını editör gözüyle inceler: LUFS, geçişlerdeki ses sıçramaları ve sert kesimler, konuşma-müzik dengesi, vuruş uyumu, cümle-görüntü uyumu ve altyazılar | v0.2 (ham çekimden video yapma: plan.json → render → QA; kesim noktaları; inceleme) |

## Kurulum (voice-sense)

```powershell
git clone https://github.com/Ennes-ai/MySkills.git
cd MySkills
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e "packages/audiocore[all]"
python skills\voice-sense\scripts\voice.py setup --python .venv\Scripts\python.exe

# Skill'i Claude Code'a bağla (tüm projeler):
New-Item -ItemType Junction -Path "$env:USERPROFILE\.claude\skills\voice-sense" -Target "$PWD\skills\voice-sense"
```

Sonra Claude Code'da: `/voice-sense` ya da "sesimi dinle". İlk seferde ~20 saniyelik normal konuşmayla kalibrasyon önerilir.

reels-editor aynı kurulumu kullanır, sadece bağlantısı ayrı:

```powershell
New-Item -ItemType Junction -Path "$env:USERPROFILE\.claude\skills\reels-editor" -Target "$PWD\skills\reels-editor"
```

Sonra: `/reels-editor` ya da "bu videoyu incele" + video yolu.

## Lisans

[MIT](LICENSE). Kullanılan üçüncü taraf kütüphaneler ve lisansları: [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md)

## Kullanım

Bir skill'i bir projede kullanmak için klasörünü projenin `.claude/skills/` dizinine (sadece o proje) ya da `~/.claude/skills/` dizinine (tüm projeler) kopyala veya link'le.
