# Oda krokisi

Panel, bir odanın üstten krokisini gösterip cihazları üstünde dokunulabilir
düğmeler olarak çizer. Sunucu bunun için oda başına iki dosya okur:

    ev/<oda>/<oda>-plan.svg        üstten çizim; her cihaz <g id="cihaz-<id>">
    ev/<oda>/<oda>-cihazlar.json   oda adı, bölgeler, cihazlar (id / ad / tur / no / x / y)

Bu iki dosyayı elle yazmazsın: odayı bir **tarif** dosyasında anlatırsın,
çizici (`ev/arac/kroki_ciz.py`) ikisini üretir. Kod değişmez.

    ev/<oda>/<oda>-kroki-cihazlar.json   tarif: ölçüler, kapı, pencere, eşya, cihaz

`<oda>`, cihaz kaydındaki (`ev/cihazlar.json`) `"oda"` değerinin sade
hâlidir (küçük harf, Türkçe harfler ASCII, boşluk `_`, en çok 30 karakter):
`"Salon"` → `salon`, `"Çalışma odası"` → `calisma_odasi`.

Bu klasördeki `salon-kroki-cihazlar.ornek.json` uydurma bir salonun
tarifidir. Depoda kullanıcıya ait kroki yoktur: tarifin, üretilen iki dosya
ve önizleme çizimleri senindir, git'e girmez (`.gitignore`).

Adım adım İngilizce anlatım (bir kodlama ajanı için):
`skills/drawing-floor-plans/SKILL.md`.

## Hızlı başlangıç

Depo kökünden (sanal ortamın kurulumu: `ev/README.md` "Önce dene"):

    python -m ev.panel_demo        # sahte cihazlarla önizleme: salonun krokisi bu örnektir

Önizleme açılışta örnek tarifi gerçek çiziciyle geçici bir klasöre çizer ve
salonun krokisi olarak gösterir (README'deki ekran görüntülerinin odası).
Örnek tarifteki cihaz kimlikleri önizlemenin sahte cihazlarıyla eşleşir,
yani düğmeler çalışır; `oyun_konsolu` bilerek bağsızdır ("henüz bağlı
değil" görünür). Önizleme yalnız 127.0.0.1'de açılır, gerçek cihaza
dokunmaz. Örneğin ölçülü, yazılı önizleme çizimini görmek için:

    python -m ev.arac.kroki_ciz ev/salon/salon-kroki-cihazlar.ornek.json --cikti /tmp/kroki-ornek --oda salon --onizleme

Örnek bilerek geçici bir klasöre çizilir: `ev/salon/` kendi salonunun
klasörüdür, örnek oraya yazılsa gerçek sunucunun salon krokisi olurdu.

Kendi odan için:

    python -m ev.arac.kroki_ciz --yeni "Misafir odası" --olcu 380x320
    # ev/misafir_odasi/misafir_odasi-kroki-cihazlar.json'u düzenle, sonra:
    python -m ev.arac.kroki_ciz ev/misafir_odasi/misafir_odasi-kroki-cihazlar.json --onizleme
    python -m ev.panel_demo --salon ev/misafir_odasi   # sahte panelde, kendi adıyla

`--salon KLASOR` klasördeki çizimi (`<oda>-cihazlar.json` +
`<oda>-plan.svg`) kendi odasının adıyla gösterir; önizlemenin salonu o
zaman krokisiz kalır (klasör `salon` ya da `mutfak` ise önizlemenin aynı
odasına oturur). "Yatak odası" (`yatak_odasi`) ve "Çalışma odası"
(`calisma_odasi`) önizlemenin `yatak` / `calisma` odalarından farklı
kimliktir: aynı adlı iki sekme görünür. Düğmeler orada "henüz bağlı değil"
görünür:
önizlemenin sahte cihazları senin kimliklerini bilmez. Çizimi görmek için
yeterlidir.

Gerçek sunucu dosyaları her istekte yeniden okur: çizdikten sonra sayfayı
yenilemek yeter.

## Tarif

Ölçüler **santimetre**, iç ölçü; `x` sağa, `y` aşağı (üstten bakış), köşe
`[0, 0]` odanın sol üst köşesi.

| Anahtar | Ne |
|---|---|
| `oda.ad` | Odanın görünen adı |
| `oda.en`, `oda.boy` | Dikdörtgen oda |
| `oda.koseler` | Çokgen oda (L, girintili…): duvar boyunca sırayla `[[x, y], …]`; `en`/`boy` yerine |
| `oda.duvar` | Duvar kalınlığı (varsayılan 12). Duvar ölçünün **dışına** çizilir |
| `kapilar[]` | `bas`, `son`: aynı duvarın üstünde iki uç `[x, y]`. `tur`: `kapi` (kanatlı, varsayılan), `surgulu` (camlı / balkon), `aciklik` (kanatsız geçit). `mentese`: `bas` \| `son`. `acilis`: `ic` \| `dis` |
| `pencereler[]` | `bas`, `son` |
| `esyalar[]` | `tur`, `x`, `y` (sol üst köşe), `en`, `boy`. Türler: `kutu`, `kanepe`, `koltuk`, `yatak`, `masa`, `sandalye`, `dolap`, `hali`, `bitki` |
| `esyalar[].sirt` | Arkası hangi kenarda: `ust`, `alt`, `sol`, `sag` (kanepe, koltuk, yatak başı, sandalye) |
| `esyalar[].sekil` | `yuvarlak` (yalnız `kutu`, `masa`, `hali`) |
| `esyalar[].aci` | Derece; eşya ortası etrafında döner |
| `esyalar[].ton`, `renk` | `acik` \| `orta` \| `koyu`; `ahsap`, `sari`, `yesil`, `mavi`, `kirmizi` |
| `esyalar[].ad` | Yalnız `--onizleme` çiziminde yazar; panele gitmez |
| `bolgeler[]` | `id`, `ad`, `cihazlar` (kroki kimlikleri). İsteğe bağlı; panel şimdilik göstermez |
| `cihazlar[]` | `id` (`A-Z a-z 0-9 _`, en çok 40), `ad`, `tur`, `x`, `y`. `tur`: `isik`, `tv`, `ses`, `soundbar`, `oyun`, `klima`, `temizleyici`, `supurge`, `kahve`, `kamera`, `diger` |
| `cihazlar[].ozel` | `true`: misafir görünümünde krokiden tümüyle çıkar (kamera gibi) |
| `not`, `_…` | Her yerde serbest not; çıktı dosyalarına girmez |

Çizici bozuk tarifte **hiçbir dosya yazmaz** ve bütün hataları tarifteki
anahtar yoluyla söyler (`esyalar[2].en: …`). Uyarılar (odanın dışında kalan
cihaz, taşan eşya, eşyaya çarpan kapı kanadı) çizimi durdurmaz.

## Cihazları bağlamak: "kroki" alanı

Krokideki kimlikler kayıt kimliği değildir. Eşleşme `ev/cihazlar.json`'daki
`"kroki"` alanıyla kurulur; kimlikler aynı olsa da yazılmalıdır:

```json
"sol_lambader": {
  "ad": "Sol lambader", "oda": "Salon", "tur": "isik",
  "surucu": "wiz", "adres": "…", "kroki": "tv_sol_lamba"
}
```

Çizici, `ev/cihazlar.json` varsa her çizimden sonra eşleşme raporu basar:
hangi işaret hangi kayda bağlı, hangisi bağsız, bu odadaki hangi kayıtta
`"kroki"` yok. Kayıtta karşılığı olmayan işaret panelde "henüz bağlı değil"
görünür; krokide olmayan kayıt cihazı listede kalır.

## Panelin kuralları (çizici bunlara uyar)

- Renk geçmez, **ton** geçer: sunucu her dolguyu/çizgiyi 0 (kâğıt) .. 5
  (mürekkep) tonuna ve kaba bir renk ipucuna çevirir, panel temasına göre
  boyar. Ton 0 görünmez; dolgusu yazılmamış şekil en koyu tonla dolar.
- Panel **yazıyı göstermez**, ama sunucu yollar: taban çizimde yazı yoktur.
- Panel çizimi boyanan şekillere göre kırpar; kenar boşluğu etkisizdir.
- Işık havuzları 70–170 çizim birimi yarıçaplıdır: birim santimetre olmalı.
- Sınırlar (`ev/kroki.py`): SVG 512 KB, 3000 öğe, 12 iç içe düzey, özellik
  başına 4000 karakter; JSON 256 KB, 80 cihaz, 24 bölge. Aşan ya da bozuk
  dosyada sunucu **sessizce** krokisiz kalır (oda yalnız liste olur); çizici
  bu yüzden yazdığını sunucunun okuyucusundan geçirir.

SVG'yi başka bir yolla da üretebilirsin (sunucu çiziciye bağlı değildir):
izinli etiketler `g rect circle ellipse line polyline polygon path text
tspan`; her cihaz üst düzeyde, dönüşümsüz `<g id="cihaz-<id>">`; `ozel`
cihazın adı çizime yazılmaz.

## Dosyalar

| Dosya | Ne |
|---|---|
| `salon-kroki-cihazlar.ornek.json` | Örnek tarif (uydurma oda); sunucu okumaz |
| `<oda>-kroki-cihazlar.json` | Senin tarifin (git'e girmez) |
| `<oda>-plan.svg`, `<oda>-cihazlar.json` | Çizicinin ürettiği, sunucunun okuduğu dosyalar (git'e girmez; elle düzenleme) |
| `<oda>-ustten.svg` / `.png` | `--onizleme`: ölçülü, yazılı, lejantlı çizim (PNG için Chrome / Chromium) |
