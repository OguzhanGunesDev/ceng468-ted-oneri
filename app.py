"""TED 2022 CPV öneri uygulaması. CENG468 projesi, Oğuzhan Güneş (23255025)."""

import json
from html import escape
from math import ceil

import altair as alt
import pandas as pd
import streamlit as st

import oneri
from oneri import VARSAYILAN, VERI, YONTEMLER

st.set_page_config(page_title="CPV öneri sistemi · TED 2022", page_icon=":material/hub:", layout="wide")

SEKTOR = {
    "03": "Tarım ve gıda hammaddesi", "09": "Yakıt ve enerji", "14": "Madencilik", "15": "Gıda ve içecek",
    "16": "Tarım makineleri", "18": "Giyim ve aksesuar", "19": "Deri, tekstil, plastik", "22": "Basılı malzeme",
    "24": "Kimyasallar", "30": "Bilgisayar ve ofis", "31": "Elektrik ekipmanı", "32": "Haberleşme ekipmanı",
    "33": "Tıbbi ürünler ve ilaç", "34": "Ulaşım araçları", "35": "Güvenlik ve savunma", "37": "Spor, müzik, oyun",
    "38": "Laboratuvar ve ölçüm", "39": "Mobilya ve ev eşyası", "41": "Su", "42": "Sanayi makineleri",
    "43": "Maden ve inşaat makineleri", "44": "Yapı malzemeleri", "45": "İnşaat işleri", "48": "Yazılım",
    "50": "Bakım ve onarım", "51": "Kurulum hizmetleri", "55": "Konaklama ve yemek", "60": "Taşımacılık",
    "63": "Taşımacılık desteği", "64": "Posta ve haberleşme", "65": "Altyapı hizmetleri", "66": "Finans ve sigorta",
    "70": "Gayrimenkul", "71": "Mimarlık ve mühendislik", "72": "BT hizmetleri", "73": "Ar-Ge",
    "75": "Kamu yönetimi", "76": "Petrol ve gaz hizmetleri", "77": "Tarım ve peyzaj hizmetleri",
    "79": "İş hizmetleri", "80": "Eğitim", "85": "Sağlık ve sosyal hizmet", "90": "Temizlik ve çevre",
    "92": "Kültür ve spor hizmetleri", "98": "Diğer hizmetler",
}
ORNEKLER = {
    "Kar temizleme": ["90620000"],
    "Süt ürünleri": ["15500000"],
    "Kanser ilaçları": ["33652100"],
    "BT hizmetleri": ["72000000"],
    "Elektrikli araç": ["34144900"],
    "Okul yemeği": ["55524000"],
    "Yol yapımı + peyzaj": ["45233140", "45112710"],
}


def veri_surumu() -> float:
    """Veri ya da öneri kodu değişince önbelleği yeniler; yoksa çalışan site eski tabloları kullanmayı sürdürür."""
    return max(p.stat().st_mtime for p in (*VERI.iterdir(), VERI.parent / "oneri.py"))


@st.cache_resource(show_spinner="Öneri tabloları açılıyor", max_entries=1)
def veri(surum: float):
    kat = pd.read_csv(VERI / "cpv_catalog.csv", dtype={"cpv": str}, encoding="utf-8-sig")
    kat = kat.sort_values(["train_notices", "cpv"], ascending=[False, True])
    oku = lambda ad: json.loads((VERI / ad).read_text(encoding="utf-8"))
    tarama = [pd.read_csv(VERI / f, encoding="utf-8-sig") for f in ("esik_taramasi.csv", "esik_ease_tarama.csv")]
    return kat, oneri.yukle(), oku("ozet_meta.json"), oku("yontem_karsilastirma.json"), *tarama


kat, tablo, meta, olcum, esik, ease = veri(veri_surumu())
AD = dict(zip(kat["cpv"], kat["label_en"].fillna("")))
ILAN = dict(zip(kat["cpv"], kat["train_notices"]))


def sektor(cpv: str) -> str:
    return SEKTOR.get(cpv[:2], "")


def sayi(x: float) -> str:
    return f"{x:,.0f}".replace(",", ".")


def yuzde(x: float) -> str:
    return "%" + f"{100 * x:.1f}".replace(".", ",")


def ondalik(x: float, n: int) -> str:
    return f"{x:.{n}f}".replace(".", ",")


def bolum(baslik: str, metin: str = "") -> None:
    st.html(f'<div class="bolum"><h2>{baslik}</h2><p>{metin}</p></div>')


# ----------------------------------------------------------------------------- Öneri al
def esikleri_sifirla() -> None:
    for k in [k for k in st.session_state if str(k).startswith("e_")]:
        del st.session_state[k]


def ayarlar(a: dict) -> dict:
    """Her algoritmayı belirleyen bütün ayarlar. Değişince listeler hemen yenilenir. Sayaç yerlerini döndürür."""
    yer = {}
    for y, kol in zip(YONTEMLER, st.columns(4, gap="medium")):
        with kol:
            st.html(f'<div class="kbas">{YONTEMLER[y]}</div>')
            yer[y] = st.empty()
            if y == "apriori":
                a["siralama"] = st.selectbox("Sıralama ölçüsü", ["lift", "guven", "destek"], key="e_sira", format_func={
                    "lift": "Kaldıraç (lift)", "guven": "Güven (confidence)", "destek": "Destek (support)"}.get)
                a["destek"] = st.slider("Destek (support), %", 0.05, 0.40, 0.20, 0.01, key="e_destek",
                                        help="İki kategorinin birlikte geçtiği ilanların oranı") / 100
                a["guven"] = st.slider("Güven (confidence)", 0.10, 0.80, VARSAYILAN["guven"], 0.05, key="e_guven",
                                       help="A geçen ilanların ne kadarında B de var")
                a["lift"] = st.select_slider("Kaldıraç (lift)", [1.0, 1.2, 2.0, 5.0, 10.0, 20.0, 50.0, 100.0, 150.0, 200.0], VARSAYILAN["lift"], key="e_lift",
                                             format_func=lambda v: f"{v:g}".replace(".", ","),
                                      help="Birlikte görülme, tesadüfen beklenenin kaç katı")
            elif y == "cf":
                a["olcu"] = st.selectbox("Benzerlik ölçüsü", ["cosine", "jaccard"], key="e_olcu", format_func={
                    "cosine": "Kosinüs (cosine)", "jaccard": "Jaccard"}.get)
                a["min_ortak"] = st.slider("En az ortak ilan", 3, 30, VARSAYILAN["min_ortak"], key="e_ortak")
                # Jaccard değerleri kosinüsten küçüktür; her ölçünün kendi başlangıç eşiği var.
                a["min_sim"] = st.slider("En az benzerlik", 0.0, 0.6, 0.05 if a["olcu"] == "cosine" else 0.02, 0.01, key=f"e_sim_{a['olcu']}")
            elif y == "icerik":
                a["metin"] = st.selectbox("Karşılaştırılan metin", ["hiyerarsi", "ad"], key="e_kaynak", format_func={
                    "hiyerarsi": "Ad + üst kodlar", "ad": "Yalnız ad"}.get)
                a["min_metin"] = st.slider("En az TF-IDF benzerliği", 0.0, 1.0, VARSAYILAN["min_metin"], 0.05, key="e_metin")
            else:
                a["lambda"] = st.selectbox("Düzenlileştirme (λ)", [100, 1000, 5000], index=1, key="e_lambda",
                                           format_func=lambda v: f"λ = {sayi(v)}", help="Büyüdükçe model zayıf ilişkilere daha az güvenir")
                a["min_ease"] = st.slider("En az skor", 0.0, 0.1, VARSAYILAN["min_ease"], 0.001, format="%.3f", key="e_ease")
                a["ease_ortak"] = st.slider("En az ortak ilan", 0, 30, 0, key="e_ease_ortak")
    return yer


def kanit(y: str, s: dict) -> tuple[str, str]:
    """Kartta gösterilen kanıt ve skor."""
    ortak = f"{sayi(s['ortak'])} ortak ilan"
    if y == "apriori":
        olcu = st.session_state.get("e_sira", "lift")
        return ortak, {"lift": ondalik(s["skor"], 1) + " kat", "guven": "güven " + yuzde(s["skor"]),
                       "destek": "destek %" + ondalik(100 * s["skor"], 2)}[olcu]
    if y == "icerik":
        return "metin benzerliği", ondalik(s["skor"], 2)
    return ortak, ondalik(s["skor"], 2 if y == "cf" else 3)


def kart(y: str, liste: list[dict], neden: str, sira: int, n: int) -> str:
    aciklama = {
        "apriori": "Sık birlikte geçenler",
        "cf": "Benzer ilanlarda yer alanlar",
        "icerik": "Açıklaması benzeyenler",
        "ease": "Tüm ilişkileri birlikte tartan model",
    }[y]
    if liste:
        ust = max(s["skor"] for s in liste)
        ic = ""
        for i, s in enumerate(liste):
            k, v = kanit(y, s)
            ic += (f'<div class="satir c{s["cpv"]} gir" style="--i:{i + sira * 2}"><div class="ad">{escape(AD.get(s["cpv"], ""))}</div>'
                   f'<div class="alt"><span>{s["cpv"]} · {k}</span><b>{v}</b></div>'
                   f'<div class="bar"><i style="width:{max(3, 100 * s["skor"] / ust):.0f}%"></i></div></div>')
        if len(liste) < n:
            ic += f'<div class="alt az">Eşikleri geçen yalnız {len(liste)} öneri var.</div>'
    else:
        ic = f'<div class="bos gir" style="--i:{sira * 2}"><b>Öneri yok</b>{escape(neden)}</div>'
    return f'<section class="kart {"one" if y == "ease" else ""}"><h3>{YONTEMLER[y]}</h3><div class="alt">{aciklama}</div>{ic}</section>'


SUTUN = {
    "ortak": ("Ortak ilan", "%d", "İkisinin birlikte geçtiği ilan sayısı"),
    "ilan_b": ("Önerinin ilanı", "%d", "Önerilen kategorinin geçtiği toplam ilan"),
    "destek": ("Destek", "%.3f%%", "Ortak ilan / tüm ilanlar"),
    "guven": ("Güven", "%.1f%%", "Ortak ilan / seçtiğinin ilanı"),
    "lift": ("Kaldıraç", "%.1f", "Güven / önerinin genel görülme oranı. 1'den büyükse tesadüften sık"),
    "kosinus": ("Kosinüs", "%.3f", "Ortak ilan / √(A ilanı × B ilanı)"),
    "jaccard": ("Jaccard", "%.3f", "Ortak ilan / ikisinden en az birinin geçtiği ilanlar"),
    "tfidf": ("TF-IDF", "%.3f", "Kategori açıklamalarının metin benzerliği"),
    "ease": ("EASEᴿ skoru", "%.4f", "Öğrenilen ağırlık matrisindeki değer"),
}
BOS_NOT = "None: site her kategori için yalnız en yakın adayları saklar. Bu ikili o ölçünün en yakınları arasında değil."
GORUNUM = {
    "hepsi": list(SUTUN),
    "apriori": ["ortak", "destek", "guven", "lift", "ilan_b"],
    "cf": ["ortak", "kosinus", "jaccard", "ilan_b"],
    "icerik": ["tfidf", "ortak", "ilan_b"],
    "ease": ["ease", "ortak", "ilan_b"],
}


def deger_tablosu(kodlar: list[str], secim: list[str], a: dict, sutunlar: list[str], oneren: dict | None = None, adla=AD.get) -> None:
    """Önerilerin ham ölçüleri. Birden çok seçim varsa her (seçilen, önerilen) ikilisi ayrı satırdır."""
    satirlar = []
    for sira, c in enumerate(kodlar, 1):
        for t in secim:
            o = oneri.olculer(tablo, a, ILAN, meta["train_notices"], t, c)
            if len(secim) > 1 and all(o[k] is None for k in ("ortak", "tfidf", "ease")):
                continue
            satir = {"#": sira, "Öneri": adla(c), "CPV": c}
            if len(secim) > 1:
                satir["Seçtiğin"] = adla(t)
            if oneren is not None:
                satir["Öneren"] = f"{len(oneren[c])} / 4"
            for k in sutunlar:
                satir[SUTUN[k][0]] = o[k] * 100 if k in ("destek", "guven") and o[k] is not None else o[k]
            satirlar.append(satir)
    ayar = {ad: st.column_config.NumberColumn(format=f, help=y) for ad, f, y in (SUTUN[k] for k in sutunlar)}
    ayar |= {"#": st.column_config.NumberColumn(width=40), "Öneri": st.column_config.TextColumn(width="medium")}
    st.dataframe(pd.DataFrame(satirlar), hide_index=True, width="stretch", column_config=ayar,
                 height=min(38 + 35 * len(satirlar), 610))


def hesap(t: str, c: str, a: dict) -> None:
    """Seçilen ikilinin ölçülerini gerçek sayılarla açar."""
    o = oneri.olculer(tablo, a, ILAN, meta["train_notices"], t, c)
    if not o["ortak"]:
        st.info("Bu ikilinin birlikte görülme sayısı saklanan adaylar arasında yok ya da sıfır, bu yüzden hesap açılamıyor.")
        return
    n, x, na, nb = (sayi(v) for v in (meta["train_notices"], o["ortak"], o["ilan_a"], o["ilan_b"]))
    kutu = [
        ("Destek", f"{x} / {n}", "%" + ondalik(100 * o["destek"], 3), "Tüm ilanların bu kadarında ikisi birlikte."),
        ("Güven", f"{x} / {na}", yuzde(o["guven"]), "Seçtiğin kategori geçen ilanların bu kadarında öneri de var."),
        ("Kaldıraç", f"{yuzde(o['guven'])} / %{ondalik(100 * o['ilan_b'] / meta['train_notices'], 2)}", ondalik(o["lift"], 1), "Birlikte görülme, tesadüfün bu kadar katı."),
        ("Kosinüs", f"{x} / √({na} × {nb})", ondalik(o["kosinus"], 3), "0 hiç örtüşmüyor, 1 tamamen aynı ilanlar."),
        ("Jaccard", f"{x} / ({na} + {nb} − {x})", ondalik(o["jaccard"], 3), "En az birinin geçtiği ilanlarda ortak payı."),
    ]
    st.html('<div class="hesap">' + "".join(
        f'<div class="gir" style="--i:{i}"><span>{ad}</span><b>{v}</b><code>{f}</code><p>{acik}</p></div>' for i, (ad, f, v, acik) in enumerate(kutu)) + "</div>")


def ornek_sec() -> None:
    if st.session_state.ornek:
        st.session_state.secim = ORNEKLER[st.session_state.ornek]


def elle_sec() -> None:
    st.session_state.ornek = next((k for k, v in ORNEKLER.items() if v == st.session_state.secim), None)


def sayfa_oneri() -> None:
    st.html('<div class="kahraman"><h1>İhalende eksik kalan ne?</h1>'
            '<p>İlanındaki kategoriyi seç. Dört algoritma, benzer ilanlarda yanında ne istendiğini söylesin.</p></div>')
    # Sayfa değişince Streamlit widget durumunu siler; seçimi ayrı anahtarda sakla.
    if "secim" not in st.session_state:
        st.session_state.secim = st.session_state.get("son_secim", ORNEKLER["Kar temizleme"])
        elle_sec()

    a = dict(VARSAYILAN)
    with st.container(key="secici"):
        sol, orta = st.columns([5, 2], vertical_alignment="top", gap="medium")
        secim = sol.multiselect(
            "İlanındaki kategoriler", list(kat["cpv"]), key="secim", on_change=elle_sec, max_selections=8,
            format_func=lambda c: f"{AD.get(c, '')} · {sektor(c)} · {c}",
            placeholder="Ara: temizlik, yazılım, road, 9062…")
        n = orta.slider("Kaç öneri?", 3, 15, 5, key="e_n")
        st.pills("Hazır örnekler", list(ORNEKLER), key="ornek", on_change=ornek_sec, label_visibility="collapsed")
        yer = ayarlar(a)
        with st.container(horizontal=True, vertical_alignment="center", key="altsira"):
            st.caption("**Dene:** Süt ürünleri'ni seç, desteği %0,20'den %0,10'a çek. Apriori susarken konuşmaya başlar.")
            a["hiyerarsi"] = st.toggle("Alt ve üst kodları gizle", True, key="e_hiyerarsi",
                                       help="Bir kategorinin kendi alt ya da üst kodu yeni bir bilgi vermez.")
            st.button("Sıfırla", icon=":material/restart_alt:", on_click=esikleri_sifirla)
    st.session_state.son_secim = secim
    if not secim:
        st.info("Başlamak için bir kategori ara ya da hazır örneklerden birine dokun.")
        return

    listeler = {y: oneri.oner(tablo, y, secim, a, max(n, 10)) for y in YONTEMLER}
    ortak = oneri.ortak_gorus({y: l[:10] for y, l in listeler.items()}, a, 5)
    for y, kutu in yer.items():
        ilk = len(oneri.oner(tablo, y, secim, VARSAYILAN, n))
        simdi = len(listeler[y][:n])
        fark = "" if simdi == ilk else f" (başlangıçta {ilk})"
        ek = f" · en az {ceil(a['destek'] * meta['train_notices'])} ilan" if y == "apriori" else ""
        kutu.html(f'<div class="sayac {"yok" if not simdi else ""}"><b>{simdi}</b> öneri{fark}{ek}</div>')

    if len(secim) == 1:
        c = secim[0]
        bilgi = f"{escape(AD[c])}, ocak–eylül 2022 arasında {sayi(ILAN.get(c, 0))} ilanda geçti."
    else:
        bilgi = f"{len(secim)} kategorinin ortalama skoruna göre sıralandı."
    if len(secim) == 1:
        k = kat[kat["cpv"] == secim[0]].iloc[0]
        tur = {"S": "Hizmet", "U": "Mal", "W": "Yapım"}.get(k["primary_contract"], "–")
        st.html('<div class="ozet">' + "".join(f"<div><span>{e}</span><b>{v}</b></div>" for e, v in (
            ("Seçilen CPV", secim[0]), ("Geçtiği ilan", sayi(k["train_notices"])), ("Alan kurum", sayi(k["train_buyers"])),
            ("Tüm ilanlardaki payı", "%" + ondalik(100 * k["train_notices"] / meta["train_notices"], 2)), ("Sözleşme türü", tur))) + "</div>")
    bolum("Birlikte düşünülmesi gerekenler", bilgi + " En çok algoritmanın önerdiği kategori en üstte.")
    if not ortak:
        st.info("Hiçbir algoritma bu eşiklerle öneri üretemedi. Eşikleri gevşetmeyi dene.")
    satir = ""
    for i, o in enumerate(ortak):
        rozet = "".join(f'<span class="{"var" if y in o["yontemler"] else ""}">{ad}</span>' for y, ad in YONTEMLER.items())
        satir += (f'<div class="gir {"ilk" if i == 0 else ""}" style="--i:{i}"><div class="no">{i + 1}</div>'
                  f'<div><div class="ad">{escape(AD.get(o["cpv"], ""))}</div><div class="alt">{sektor(o["cpv"])} · {o["cpv"]}</div></div>'
                  f'<div class="rozet">{rozet}</div></div>')
    st.html(f'<div class="ortak">{satir}</div>')

    bolum("Her algoritma ne dedi?",
          "Bir önerinin üstüne gel, diğer listelerdeki yeri de işaretlensin. Skorlar farklı ölçeklerde olduğu için "
          "yalnız kendi sütununda karşılaştırılır.")
    kartlar = "".join(
        kart(y, listeler[y][:n], "" if listeler[y] else oneri.neden_bos(tablo, y, secim, a, ILAN, meta["train_notices"]), i, n)
        for i, y in enumerate(YONTEMLER))
    kodlar = {s["cpv"] for l in listeler.values() for s in l[:n]}
    vurgu = "".join(f".izgara:has(.c{c}:hover) .c{c}{{background:#ffe3d0}}" for c in sorted(kodlar))
    st.html(f'<div class="izgara">{kartlar}</div><style>{vurgu}</style>')

    if not kodlar:
        return
    bolum("Değerler", "Yukarıdaki önerilerin ham ölçüleri. Sütun başlığına tıklayınca o ölçüye göre sıralanır, üstüne gelince tanımı çıkar.")
    gor = st.segmented_control("Tablo", list(GORUNUM), default="hepsi", required=True, key="gorunum", label_visibility="collapsed",
                               format_func=lambda y: YONTEMLER.get(y, "Hepsi bir arada"))
    if gor == "hepsi":
        oneren = {c: [y for y in YONTEMLER if c in {s["cpv"] for s in listeler[y][:n]}] for c in kodlar}
        sira = {c: min(i for l in listeler.values() for i, s in enumerate(l[:n]) if s["cpv"] == c) for c in kodlar}
        gosterilen = sorted(kodlar, key=lambda c: (-len(oneren[c]), sira[c], c))
        deger_tablosu(gosterilen, secim, a, GORUNUM[gor], oneren)
        st.caption(BOS_NOT)
    else:
        gosterilen = [s["cpv"] for s in listeler[gor][:n]]
        if gosterilen:
            deger_tablosu(gosterilen, secim, a, GORUNUM[gor])
        else:
            st.info(oneri.neden_bos(tablo, gor, secim, a, ILAN, meta["train_notices"]))
    if gosterilen:
        bolum("Bu sayılar nasıl çıktı?", "Bir öneri seç, hesabı gerçek ilan sayılarıyla gör.")
        k1, k2 = st.columns(2)
        t = k1.selectbox("Seçtiğin", secim, format_func=AD.get) if len(secim) > 1 else secim[0]
        c = (k2 if len(secim) > 1 else k1).selectbox("Öneri", gosterilen, format_func=lambda c: f"{AD.get(c)} · {c}")
        hesap(t, c, a)


# ----------------------------------------------------------------------------- Sepetini kur
HAVUZ = {
    "90910000": "Temizlik hizmeti", "90511000": "Çöp toplama", "79710000": "Güvenlik hizmeti", "30200000": "Bilgisayar",
    "39130000": "Ofis mobilyası", "15500000": "Süt ürünleri", "33140000": "Tıbbi sarf malzemesi", "34110000": "Otomobil",
    "45310000": "Elektrik tesisatı", "66510000": "Sigorta",
    "90620000": "Kar temizleme", "77310000": "Peyzaj ve yeşil alan", "48000000": "Yazılım", "32420000": "Ağ ekipmanı",
    "15300000": "Meyve ve sebze", "15100000": "Et ürünleri", "45442100": "Boya işleri", "45330000": "Su tesisatı",
    "33600000": "İlaç", "09310000": "Elektrik enerjisi",
    "55523100": "Okul yemeği", "39160000": "Okul mobilyası", "72000000": "BT hizmeti", "64200000": "Telekomünikasyon",
    "45233140": "Yol yapımı", "45111200": "Saha hazırlığı", "33696500": "Laboratuvar kimyasalı", "39830000": "Temizlik ürünleri",
    "79340000": "Reklam ve tanıtım", "50110000": "Araç bakımı",
}
ULKE = {
    "AT": "Avusturya", "BE": "Belçika", "BG": "Bulgaristan", "CH": "İsviçre", "CY": "Kıbrıs", "CZ": "Çekya", "DE": "Almanya",
    "DK": "Danimarka", "EE": "Estonya", "ES": "İspanya", "FI": "Finlandiya", "FR": "Fransa", "GR": "Yunanistan", "HR": "Hırvatistan",
    "HU": "Macaristan", "IE": "İrlanda", "IS": "İzlanda", "IT": "İtalya", "LI": "Lihtenştayn", "LT": "Litvanya", "LU": "Lüksemburg",
    "LV": "Letonya", "MK": "Kuzey Makedonya", "MT": "Malta", "NL": "Hollanda", "NO": "Norveç", "PL": "Polonya", "PT": "Portekiz",
    "RO": "Romanya", "SE": "İsveç", "SI": "Slovenya", "SK": "Slovakya", "UK": "Birleşik Krallık",
}


@st.cache_resource(show_spinner="Kurumlar açılıyor", max_entries=1)
def kurum_veri(surum: float):
    c = pd.read_csv(VERI / "kurum_kategori.csv.gz", dtype={"cpv": str})
    return c, pd.read_csv(VERI / "kurumlar.csv.gz", keep_default_na=False)


def tr_ad(c: str) -> str:
    return HAVUZ.get(c) or AD.get(c, c)


def sepet_yaz(liste: list[str]) -> None:
    st.session_state.sepet = liste
    st.session_state.sepet_w = liste


def sepet_degistir(c: str) -> None:
    b = st.session_state.sepet
    sepet_yaz([x for x in b if x != c] if c in b else [*b, c])


def sayfa_sepet() -> None:
    st.html('<div class="kahraman"><h1>Bunu aldıysan, şunu da ekle</h1>'
            '<p>Aldıklarına dokun. Sepetini tamamlayacak 10 öneri hemen gelsin.</p></div>')
    if "sepet" not in st.session_state:
        st.session_state.sepet = ["90910000", "90511000"]
    if "sepet_w" not in st.session_state:
        st.session_state.sepet_w = st.session_state.sepet
    sayfa_no = st.session_state.get("havuz_no", 0)
    with st.container(key="havuz"):
        bas, dug = st.columns([4, 1], vertical_alignment="center")
        bas.html('<div class="kbas" style="margin:0">Kurumun bunlardan hangilerini aldı?</div>')
        dug.button("Başka 10 göster", icon=":material/shuffle:", width="stretch",
                   on_click=lambda: st.session_state.update(havuz_no=(sayfa_no + 1) % 3))
        kollar = st.columns(5)
        for i, c in enumerate(list(HAVUZ)[sayfa_no * 10: sayfa_no * 10 + 10]):
            var = c in st.session_state.sepet
            kollar[i % 5].button(HAVUZ[c], key=f"h_{c}", type="primary" if var else "secondary", width="stretch",
                                 icon=":material/check:" if var else ":material/add:", on_click=sepet_degistir, args=(c,))
        st.multiselect("Sepetin", list(kat["cpv"]), key="sepet_w", format_func=lambda c: f"{tr_ad(c)} · {c}",
                       on_change=lambda: st.session_state.update(sepet=st.session_state.sepet_w),
                       placeholder="Boş. Yukarıdan seç ya da burada ara.")
    sepet = st.session_state.sepet
    if not sepet:
        st.info("Sepetin boş. Yukarıdan aldığın bir şeye dokun.")
        return

    kaynak = st.segmented_control("Öneri nereden gelsin?", ["ilan", "kurum"], default="ilan", required=True, key="kaynak", format_func={
        "ilan": "Benzer ilanlar (EASEᴿ)", "kurum": "Benzer kurumlar (kullanıcı tabanlı İF)"}.get)
    komsu = None
    if kaynak == "ilan":
        liste = oneri.oner(tablo, "ease", sepet, VARSAYILAN, 10)
    else:
        cift, kurum = kurum_veri(veri_surumu())
        komsu = oneri.benzer_kurumlar(cift, sepet, min(2, len(sepet)))
        liste = oneri.komsudan_oner(cift, komsu, sepet, 10) if len(komsu) else []
    bolum("Bunları da ekle", "Sepetindekilerle aynı ilanlarda en çok birlikte istenenler." if kaynak == "ilan" else
          f"Sepetine en çok benzeyen {len(komsu)} kurumun aldıkları.")
    if not liste:
        st.warning("Bu sepetten bir öneri çıkmadı. " + (
            "Seçtiklerini birlikte alan yeterince kurum yok. Bir seçimi çıkar ya da benzer ilanlara geç." if kaynak == "kurum"
            else oneri.neden_bos(tablo, "ease", sepet, VARSAYILAN, ILAN, meta["train_notices"])))
        return
    ust = liste[0]["skor"]
    for i, o in enumerate(liste):
        if i % 2 == 0:  # telefonda da 1, 2, 3 sırası korunsun
            kollar = st.columns(2, gap="large")
        if kaynak == "ilan":
            neden = f"{tr_ad(o['neden'][1])} aldığın için · {sayi(o['ortak'])} ortak ilan"
        else:
            neden = f"Benzer {len(komsu)} kurumdan {o['ortak']} tanesi aldı"
        with kollar[i % 2].container(key=f"oneri_{i}"):
            m, d = st.columns([5, 1.5], vertical_alignment="center")
            ad2 = f'{AD.get(o["cpv"], "")} · ' if o["cpv"] in HAVUZ else ""
            m.html(f'<div class="satir one gir" style="--i:{i}"><div class="ad">{i + 1}. {escape(tr_ad(o["cpv"]))}</div>'
                   f'<div class="alt"><span>{escape(neden)}</span></div>'
                   f'<div class="alt" style="margin-top:-4px"><span>{escape(ad2)}{sektor(o["cpv"])} · {o["cpv"]}</span></div>'
                   f'<div class="bar"><i style="width:{max(3, 100 * o["skor"] / ust):.0f}%"></i></div></div>')
            d.button("Ekle", key=f"ekle_{o['cpv']}", icon=":material/add:", width="stretch", on_click=sepet_degistir, args=(o["cpv"],))
    bolum("Değerler", "Her öneri, sepetindeki kategorilerle ayrı ayrı.")
    deger_tablosu([o["cpv"] for o in liste], sepet, VARSAYILAN, GORUNUM["hepsi"], adla=tr_ad)
    st.caption(BOS_NOT)
    if komsu is not None:
        with st.expander("Bu kurumlar kim?"):
            st.dataframe(pd.DataFrame({
                "Kurum": [kurum.at[k, "ad"].title() for k in komsu.index], "Ülke": [ULKE.get(kurum.at[k, "ulke"], kurum.at[k, "ulke"]) for k in komsu.index],
                "Ortak kategori": komsu["ortak"].to_numpy(), "Toplam kategori": komsu["kategori"].to_numpy(),
                "Kosinüs benzerliği": komsu["benzerlik"].to_numpy()}), hide_index=True, width="stretch",
                column_config={"Kosinüs benzerliği": st.column_config.ProgressColumn(format="%.2f", min_value=0, max_value=1)})
    st.caption("Veride puan yok: bir kategori ya alınmış ya alınmamış (0/1). Bu yüzden puan sormuyoruz, seçim yeterli.")


# ----------------------------------------------------------------------------- Karşılaştır
def esik_grafigi(df: pd.DataFrame, x: str, baslik: str, secili: float, etiket: str) -> alt.LayerChart:
    uzun = df.melt(x, ["Öneri verilen ilan", "Hit@10"], "Ölçü", "Oran")
    renk = alt.Color("Ölçü:N", scale=alt.Scale(domain=["Öneri verilen ilan", "Hit@10"], range=["#6E6E73", "#F56300"]),
                     legend=alt.Legend(orient="top", title=None, labelFontSize=14, symbolStrokeWidth=3))
    taban = alt.Chart(uzun).encode(
        x=alt.X(f"{x}:Q", title=baslik, scale=alt.Scale(nice=False, padding=16),
                axis=alt.Axis(values=sorted(df[x].unique()), grid=False, labelOverlap="greedy", labelExpr="replace(format(datum.value, '~g'), '.', ',')")),
        y=alt.Y("Oran:Q", title=None, scale=alt.Scale(domain=[0, 112]),
                axis=alt.Axis(labelExpr="'%' + datum.value", gridColor="#ECECF0", values=[0, 20, 40, 60, 80, 100], domain=False, ticks=False)),
        color=renk)
    ipucu = [alt.Tooltip(f"{x}:Q", title=baslik), "Ölçü:N", alt.Tooltip("Oran:Q", format=".1f", title="Oran (%)")]
    cizgi = taban.mark_line(strokeWidth=2.5) + taban.mark_circle(size=90, opacity=1).encode(tooltip=ipucu)
    isaret = alt.Chart(pd.DataFrame({x: [secili], "t": [etiket]})).encode(x=f"{x}:Q")
    kural = isaret.mark_rule(strokeDash=[4, 4], color="#1D1D1F") + isaret.mark_text(
        align="left", dx=6, fontSize=13, color="#1D1D1F").encode(y=alt.value(7), text="t")
    return (kural + cizgi).properties(height=330).configure_axis(labelFontSize=13, titleFontSize=14, titleFontWeight=500,
                                                                 labelColor="#6E6E73", titleColor="#1D1D1F").configure_view(stroke=None)


def sayfa_karsilastir() -> None:
    st.html('<div class="kahraman"><h1>Hangisi daha iyi tahmin ediyor?</h1>'
            f'<p>Algoritmalar eylül sonuna kadarki ilanlardan öğrendi. Sonra ekim–aralık döneminin {sayi(olcum["test_ilan"])} '
            'ilanında yalnız ana kategoriyi görüp gerisini tahmin etti.</p></div>')
    with st.container(horizontal_alignment="center"):
        kol = st.segmented_control("Öneri türü", ["temiz", "ham"], default="temiz", required=True, label_visibility="collapsed",
                                   format_func={"temiz": "Yalnız farklı kategoriler", "ham": "Alt ve üst kodlar dahil"}.get)
    m = olcum["metrik"][kol]
    en = max(YONTEMLER, key=lambda y: m[y]["hit_at_10"])
    sirali = sorted(YONTEMLER, key=lambda y: -m[y]["hit_at_10"])
    ikinci = sirali[1]
    barlar = "".join(
        f'<div class="olc {"one" if y == en else ""}" style="--i:{i * 2}"><span>{YONTEMLER[y]}</span>'
        f'<div class="bar"><i style="width:{100 * m[y]["hit_at_10"]:.1f}%"></i></div><b>{yuzde(m[y]["hit_at_10"])}</b></div>'
        for i, y in enumerate(sirali))
    st.html(f'<div class="sonuc"><div><div class="dev gir">{yuzde(m[en]["hit_at_10"])}</div>'
            f'<div class="soz gir" style="--i:3">İlanların bu kadarında {YONTEMLER[en]} algoritmasının ilk 10 önerisinden en az biri tuttu. '
            f'En yakın rakibi {YONTEMLER[ikinci]}: {yuzde(m[ikinci]["hit_at_10"])}.</div></div>'
            f'<div>{barlar}<div class="alt">Hit@10: ilk 10 öneriden en az birinin tuttuğu ilanların oranı</div></div></div>')

    bolum("Bütün ölçüler", "Kapsam, algoritmanın en az bir öneri verebildiği ilanların oranı. Çeşitlilik, önerilerde kataloğun ne kadarının göründüğü.")
    govde = "".join(
        f'<tr class="{"one" if y == en else ""}"><td>{ad}</td>' + "".join(
            f"<td>{yuzde(m[y][k])}</td>" for k in ("hit_at_10", "recall_at_10", "precision_at_10", "ndcg_at_10", "kapsam", "coverage_at_10")) + "</tr>"
        for y, ad in {**YONTEMLER, "ortak": "Dördünün ortak görüşü"}.items())
    st.html('<div class="kaydir"><table class="tablo"><thead><tr><th>Algoritma</th><th>Hit@10</th><th>Recall@10</th><th>Precision@10</th>'
            f'<th>NDCG@10</th><th>Kapsam</th><th>Çeşitlilik</th></tr></thead><tbody>{govde}</tbody></table></div>')

    bolum("Aynı şeyi mi öneriyorlar?", "İki listenin ortak öneri oranı. Yalnız ikisinin de öneri verebildiği başlangıç kategorileri sayılır.")
    ort = "".join(
        f'<div class="olc cift" style="--i:{i}"><span>{YONTEMLER[p]} ve {YONTEMLER[q]}</span>'
        f'<div class="bar"><i style="width:{100 * v["oran"]:.0f}%"></i></div><b>{yuzde(v["oran"])}</b><span class="alt">{sayi(v["tohum"])} kategori</span></div>'
        for i, ((p, q), v) in enumerate(sorted(((k.split("|"), v) for k, v in olcum["ortusme"][kol].items()), key=lambda t: -t[1]["oran"])))
    st.html(ort)

    bolum("Hangi seçenek daha iyi?", "Her algoritmanın ayar kutusundaki seçenekler aynı ilanlarda ölçüldü. Turuncu olan başlangıçta seçili gelen. Ölçü Hit@10, alt ve üst kodlar hariç.")
    kutular = ""
    for y in ("cf", "icerik", "ease"):
        ic = "".join(f'<div class="olc cift2 {"one" if v["secili"] else ""}"><span>{v["secenek"]}</span><div class="bar"><i style="width:{250 * v["hit_at_10"]:.0f}%"></i></div>'
                     f'<b>{yuzde(v["hit_at_10"])}</b></div>' for v in olcum["secenek"] if v["yontem"] == y)
        kutular += f'<section class="kart"><h3>{YONTEMLER[y]}</h3>{ic}</section>'
    st.html(f'<div class="izgara uc">{kutular}</div>')

    bolum("Eşikler neden bu değerde?", "Eşik sıkılaştıkça öneriler güvenilirleşir, ama daha çok ilan önerisiz kalır.")
    sec = st.segmented_control("Algoritma", list(YONTEMLER), default="ease", required=True, format_func=YONTEMLER.get,
                               label_visibility="collapsed", key="esik_y")
    t = esik[esik["yontem"] == sec].assign(x=lambda t: t["esik"], k=lambda t: t["kapsam"] * 100)
    if sec == "apriori":
        t["x"], bas, s = t["esik"] * 100, "En az destek (%)", 0.2
        neden = ("Kategorilerin yarısı en çok 12 ilanda geçiyor. %0,2 destek ise 406 ilan demek, bunu aşan kural çok az. "
                 "Eşik dörtte bire inse bile ilanların yaklaşık dörtte üçü önerisiz kalıyor.")
    elif sec == "cf":
        bas, s = "En az ortak ilan", 5
        u, b = (t[t["esik"] == e].iloc[0] for e in (3, 5))
        neden = (f"3 ortak ilan biraz daha yüksek sonuç veriyor, ama üç ilanlık bir tesadüfe dayanabilir. 5'e çıkınca kapsam "
                 f"{ondalik(u['k'] - b['k'], 1)}, Hit@10 {ondalik(100 * (u['hit_at_10'] - b['hit_at_10']), 1)} puan düşüyor. "
                 "Karşılığında her öneri en az 5 ilana dayanıyor.")
    elif sec == "icerik":
        bas, s = "En az metin benzerliği", 0.1
        neden = "0,1 en ilgisiz metinleri eliyor, Hit@10 yalnız 0,3 puan düşüyor. Eşik yükseldikçe isabet de kapsam da azalıyor."
    else:
        en_l = int(ease.loc[ease[ease["hierarchy_filter"] & (ease["min_skor"] == 0)]["ndcg_at_10"].idxmax(), "lambda"])
        t = ease[ease["hierarchy_filter"] & (ease["lambda"] == en_l)].assign(x=lambda t: t["min_skor"], k=lambda t: t["covered_notices_pct"])
        bas, s = "En az skor", VARSAYILAN["min_ease"]
        neden = (f"λ ve skor eşiği eylül ilanlarında seçildi, ekim–aralık testine bakılmadı. En iyi λ {sayi(en_l)} çıktı; "
                 "500 ile 2.000 arasında sonuç neredeyse değişmiyor. 0,001 skor eşiği kapsamı 1 puandan az düşürüyor.")
    d = pd.DataFrame({"x": t["x"], "Öneri verilen ilan": t["k"], "Hit@10": t["hit_at_10"] * 100})
    d = d.sort_values("x").reset_index(drop=True)
    goster = lambda v: f"{v:g}".replace(".", ",")
    g, n = st.columns([7, 4], vertical_alignment="center", gap="large")
    noktalar = [round(float(v), 4) for v in d["x"]]
    cek = n.select_slider(f"{bas}: çek ve gör", noktalar, value=min(noktalar, key=lambda v: abs(v - s)), format_func=goster, key=f"cek_{sec}")
    su, ilk = d.iloc[noktalar.index(cek)], d.iloc[noktalar.index(min(noktalar, key=lambda v: abs(v - s)))]
    m1, m2 = n.columns(2)
    for kutu, ad in ((m1, "Hit@10"), (m2, "Öneri verilen ilan")):
        f = su[ad] - ilk[ad]
        kutu.metric(ad, "%" + ondalik(su[ad], 1), None if abs(f) < 0.05 else f"{f:+.1f} puan".replace(".", ","))
    g.altair_chart(esik_grafigi(d, "x", bas, cek, "seçtiğimiz değer" if su["x"] == ilk["x"] else goster(cek)), width="stretch", theme=None)
    n.markdown(neden)
    n.caption(("Eylül 2022 doğrulama ilanlarında ölçüldü." if sec == "ease" else "Ekim–aralık 2022 ilanlarında ölçüldü.")
              + " Alt ve üst kodlar hariç.")
    with st.expander("Eşik taramasının tablosu"):
        st.dataframe(d.rename(columns={"x": bas}), hide_index=True, width="stretch", column_config={
            k: st.column_config.NumberColumn(format="%.1f%%") for k in ("Öneri verilen ilan", "Hit@10")})


# ----------------------------------------------------------------------------- Nasıl çalışır
def sayfa_nasil() -> None:
    st.html('<div class="kahraman"><h1>Aynı soruya dört farklı bakış</h1>'
            '<p>Hepsi şunu yanıtlıyor: ana kategorisi belli bir ilana hangi ek kategoriler önerilmeli?</p></div>')
    m = olcum["metrik"]["temiz"]
    metin = {
        "apriori": ("Hangi kategoriler sık sık birlikte geçiyor?",
                    "İlanları alışveriş sepeti gibi görür. Yeterince sık tekrarlanan ikilileri “A varsa B de var” kuralına çevirir.", "",
                    "Kuralı herkes okuyup anlayabilir.", "Nadir kategorilerde susar; bu veride kategorilerin çoğu nadir."),
        "cf": ("Hangi kategoriler benzer ilanlarda yer alıyor?",
               "Her kategoriyi, geçtiği ilanların listesi olarak görür. İki listenin örtüşmesini kosinüs benzerliğiyle ölçer.", "",
               "Nadir kategorilerde de birkaç ortak ilanla öneri üretir.",
               "Her ikiliye ayrı bakar. Her şeyle birlikte geçen popüler kategoriler benzerliği şişirebilir."),
        "icerik": ("Hangi kategorilerin açıklaması benziyor?",
                   "Kategori adlarını ve üst kodlarını TF-IDF ile sayılara çevirir, metinleri karşılaştırır. İlan geçmişine hiç bakmaz.", "",
                   "Hiç ilanı olmayan yeni kategoriye bile öneri verir.",
                   "Benzeyeni bulur, tamamlayanı değil: kar temizlemenin yanına plaj temizliğini önerir."),
        "ease": ("Diğer her şey hesaba katılınca hangi ilişki kalıyor?",
                 "Bir ilandaki her kategoriyi diğerlerinden tahmin eden tek bir ağırlık matrisi öğrenir. Bir kategorinin kendini "
                 "tahmin etmesi yasaktır. Çözüm tek adımda, formülle bulunur.",
                 "P = (XᵀX + λI)⁻¹ &nbsp;&nbsp; B<sub>ij</sub> = −P<sub>ij</sub> / P<sub>jj</sub> &nbsp;&nbsp; B<sub>ii</sub> = 0",
                 "Dolaylı ilişkileri ayıklar ve bu veride en isabetli sonucu verir.",
                 "Skoru benzerlik kadar kolay yorumlanmaz. Eğitimde görülmeyen kategoriye öneri veremez."),
    }
    html = ""
    for i, (y, (soru, nasil, formul, arti, eksi)) in enumerate(metin.items()):
        o = oneri.oner(tablo, y, ["90620000"], VARSAYILAN, 3)
        ornek = ", ".join(escape(AD[s["cpv"]]) for s in o)
        html += (f'<section class="yontem gir" style="--i:{i * 2}"><div><h3>{YONTEMLER[y]}</h3>'
                 f'<div class="alt">Hit@10 {yuzde(m[y]["hit_at_10"])} · kapsam {yuzde(m[y]["kapsam"])}</div></div>'
                 f'<div><div class="soru">{soru}</div><p>{nasil}</p>{f"<div class=formul>{formul}</div>" if formul else ""}'
                 f'<dl><dt>Güçlü yanı</dt><dd>{arti}</dd><dt>Zayıf yanı</dt><dd>{eksi}</dd><dt>Kar temizleme</dt><dd>{ornek}</dd></dl></div></section>')
    st.html(html)
    bolum("Veri", f"TED 2022, Avrupa Birliği kamu ihale ilanları. Eğitimde {sayi(meta['train_notices'])} ilan ve {sayi(meta['catalog_cpvs'])} "
          "CPV kategorisi var. EASEᴿ: Steck, 2019, “Embarrassingly Shallow Autoencoders for Sparse Data”.")
    st.caption("CENG468 Veri Madenciliği · Oğuzhan Güneş · 23255025")


SAYFALAR = {"Öneri al": sayfa_oneri, "Sepetini kur": sayfa_sepet, "Karşılaştır": sayfa_karsilastir, "Nasıl çalışır": sayfa_nasil}
st.html(f"<style>{(VERI.parent / 'stil.css').read_text(encoding='utf-8')}</style>")
with st.container(key="nav", horizontal_alignment="center"):
    sayfa = st.segmented_control("Sayfa", list(SAYFALAR), default="Öneri al", required=True, label_visibility="collapsed", key="sayfa")
SAYFALAR[sayfa]()
