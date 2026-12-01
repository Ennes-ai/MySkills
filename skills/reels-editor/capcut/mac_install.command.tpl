#!/bin/bash
# Bu klasördeki CapCut projesini Mac'teki CapCut'a kurar.
cd "$(dirname "$0")" || exit 1
NAME="__NAME__"

ROOT="$HOME/Movies/CapCut/User Data/Projects/com.lveditor.draft"
if [ ! -d "$ROOT" ]; then
  ROOT="$(find "$HOME/Movies" "$HOME/Library/Containers" -maxdepth 8 -type d -name com.lveditor.draft 2>/dev/null | head -1)"
fi
if [ -z "$ROOT" ] || [ ! -d "$ROOT" ]; then
  echo "CapCut proje klasörü bulunamadı."
  echo "CapCut'ı bir kez açıp boş bir proje oluştur, kapat, sonra bunu tekrar çalıştır."
  read -r -p "Kapatmak için Enter..." _
  exit 1
fi

echo "CapCut kapatılıyor (açıksa)..."
osascript -e 'quit app "CapCut"' 2>/dev/null
sleep 3

if [ -d "$ROOT/$NAME" ]; then
  mv "$ROOT/$NAME" "$ROOT/${NAME}_eski_$(date +%H%M%S)"
  echo "Aynı isimde eski proje vardı, yeniden adlandırıldı."
fi

cp -R "$NAME" "$ROOT/" || { echo "Kopyalama başarısız."; read -r _; exit 1; }
sed -i '' "s#__DRAFT_ROOT__#${ROOT}#g" "$ROOT/$NAME/draft_meta_info.json"
xattr -dr com.apple.quarantine "$ROOT/$NAME" 2>/dev/null

echo ""
echo "Tamam! CapCut'ı aç: Projeler listesinde '$NAME' olacak."
read -r -p "Kapatmak için Enter..." _
