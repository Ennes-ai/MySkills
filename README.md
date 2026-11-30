# MySkills

AI ile geliştirdiğim **Agent Skill**'lerin deposu. Her skill kendi klasöründe, bir `SKILL.md` dosyası ve isteğe bağlı yardımcı dosyalarla (scripts, references, assets) birlikte duruyor.

## Yapı

```
MySkills/
├── skills/          # Her skill bir klasör: skills/<skill-adi>/SKILL.md
└── docs/            # Araştırma notları ve tasarım rehberi
```

## Kullanım

Bir skill'i bir projede kullanmak için klasörünü projenin `.claude/skills/` dizinine (sadece o proje) ya da `~/.claude/skills/` dizinine (tüm projeler) kopyala veya link'le.
