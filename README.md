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

## Lisans

[MIT](LICENSE). Kullanılan üçüncü taraf kütüphaneler ve lisansları: [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md)

## Kullanım

Bir skill'i bir projede kullanmak için klasörünü projenin `.claude/skills/` dizinine (sadece o proje) ya da `~/.claude/skills/` dizinine (tüm projeler) kopyala veya link'le.
