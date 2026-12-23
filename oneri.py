"""Öneri mantığı. Hem uygulama (app.py) hem Q4 ölçümü (karsilastirma.py) bu dosyayı kullanır."""

from math import ceil
from pathlib import Path

import pandas as pd

VERI = Path(__file__).parent / "veri"

YONTEMLER = {
    "apriori": "Apriori",
    "cf": "Ürün tabanlı İF",
    "icerik": "İçerik tabanlı",
    "ease": "EASEᴿ",
}

VARSAYILAN = {
    "destek": 0.002, "guven": 0.10, "lift": 1.2, "siralama": "lift",
    "olcu": "cosine", "min_ortak": 5, "min_sim": 0.05,
    "metin": "hiyerarsi", "min_metin": 0.10,
    "lambda": 1000, "min_ease": 0.001, "ease_ortak": 0,
    "hiyerarsi": True,
}


def iliskili(a: str, b: str) -> bool:
    """CPV kodlarından biri diğerinin üst kodu mu?"""
    if a == b:
        return False
    pa, pb = (c[: max(2, len(c.rstrip("0")))] for c in (a, b))
    return (len(pa) < 8 and b.startswith(pa)) or (len(pb) < 8 and a.startswith(pb))


def yukle() -> dict:
    """Her yöntem için {tohum: [satır, ...]} sözlükleri."""
    tip = {"src": str, "dst": str}
    ap = pd.read_csv(VERI / "apriori_kurallari.csv", dtype=tip, encoding="utf-8-sig")
    cf = pd.read_csv(VERI / "item_cf_komsular.csv.gz", dtype=tip)
    sutun = {
        "apriori": (ap, ["dst", "lift", "cooc", "confidence", "support"]),
        "cf": (cf, ["dst", "cosine", "cooc", "jaccard"]),
    }
    for ad in ("icerik", "icerik_ad", "ease", "ease_100", "ease_5000"):
        cols = ["dst", "similarity"] if ad.startswith("icerik") else ["dst", "score", "cooc"]
        sutun[ad] = (pd.read_csv(VERI / f"{ad}_komsular.csv.gz", dtype=tip), cols)
    tablo = {}
    for ad, (df, cols) in sutun.items():
        d: dict[str, list[tuple]] = {}
        for src, *satir in zip(df["src"], *(df[c] for c in cols)):
            d.setdefault(src, []).append(tuple(satir))
        tablo[ad] = d
    return tablo


def _satirlar(tablo: dict, yontem: str, tohum: str, a: dict) -> list[tuple]:
    """Seçili metin kaynağına ya da lambda'ya göre doğru komşu tablosu."""
    ad = yontem
    if yontem == "icerik" and a["metin"] == "ad":
        ad = "icerik_ad"
    if yontem == "ease" and a["lambda"] != 1000:
        ad = f"ease_{a['lambda']}"
    return tablo[ad].get(tohum, [])


def _skor(yontem: str, r: tuple, a: dict) -> float:
    """Sıralamada kullanılan ölçü."""
    if yontem == "apriori":
        return r[{"lift": 1, "guven": 3, "destek": 4}[a["siralama"]]]
    if yontem == "cf" and a["olcu"] == "jaccard":
        return r[3]
    return r[1]


def _gecer(yontem: str, r: tuple, a: dict) -> bool:
    if yontem == "apriori":
        return r[4] >= a["destek"] and r[3] >= a["guven"] and r[1] >= a["lift"]
    if yontem == "cf":
        return r[2] >= a["min_ortak"] and _skor(yontem, r, a) >= a["min_sim"]
    if yontem == "icerik":
        return r[1] >= a["min_metin"]
    return r[1] >= a["min_ease"] and r[2] >= a["ease_ortak"]


def oner(tablo: dict, yontem: str, tohumlar: list[str], a: dict, k: int = 10) -> list[dict]:
    """Tohumların ortalama skoruna göre ilk k öneri. Sıralı ve hiyerarşi kısıtlı."""
    skor: dict[str, dict] = {}
    for t in tohumlar:
        for r in _satirlar(tablo, yontem, t, a):
            if r[0] in tohumlar or not _gecer(yontem, r, a):
                continue
            s = skor.setdefault(r[0], {"cpv": r[0], "skor": 0.0, "ortak": 0, "guven": 0.0})
            katki = _skor(yontem, r, a) / len(tohumlar)
            s["skor"] += katki
            s["neden"] = max(s.get("neden", (0, "")), (katki, t))
            if yontem != "icerik":
                s["ortak"] = max(s["ortak"], int(r[2]))
            if yontem == "apriori":
                s["guven"] = max(s["guven"], float(r[3]))
    secilen: list[dict] = []
    for s in sorted(skor.values(), key=lambda s: (-s["skor"], -s["ortak"], s["cpv"])):
        if a["hiyerarsi"] and any(iliskili(s["cpv"], c) for c in (*tohumlar, *(x["cpv"] for x in secilen))):
            continue
        secilen.append(s)
        if len(secilen) >= k:
            break
    return secilen


def ortak_gorus(listeler: dict[str, list[dict]], a: dict, k: int = 5) -> list[dict]:
    """Skorlar farklı ölçekte olduğu için toplanmaz: önce öneren yöntem sayısı, sonra ortalama sıra."""
    ozet: dict[str, dict] = {}
    for y, liste in listeler.items():
        for sira, s in enumerate(liste, 1):
            o = ozet.setdefault(s["cpv"], {"cpv": s["cpv"], "yontemler": [], "siralar": []})
            o["yontemler"].append(y)
            o["siralar"].append(sira)
    secilen: list[dict] = []
    for o in sorted(ozet.values(), key=lambda o: (-len(o["yontemler"]), sum(o["siralar"]) / len(o["siralar"]), o["cpv"])):
        if a["hiyerarsi"] and any(iliskili(o["cpv"], x["cpv"]) for x in secilen):
            continue
        secilen.append(o)
        if len(secilen) >= k:
            break
    return secilen


def neden_bos(tablo: dict, yontem: str, tohumlar: list[str], a: dict, ilan: dict, n_ilan: int) -> str:
    """Öneri çıkmadığında kullanıcıya gösterilecek gerekçe."""
    satirlar = [r for t in tohumlar for r in _satirlar(tablo, yontem, t, a) if r[0] not in tohumlar]
    gecen = [r for r in satirlar if _gecer(yontem, r, a)]
    if gecen:
        return f"Eşiği geçen {len(gecen)} aday var, ama hepsi seçtiğin kategorinin alt ya da üst kodu."
    en_cok = max((ilan.get(t, 0) for t in tohumlar), default=0)
    if yontem == "apriori":
        gerek = ceil(a["destek"] * n_ilan)
        if en_cok < gerek:
            return f"Bu kategori {en_cok} ilanda geçiyor. Seçili destek eşiği en az {gerek} ilan istiyor."
        return "Yeterince ilan var, ama destek, güven ve lift eşiklerinin hepsini geçen bir kural yok."
    if yontem == "cf":
        if not satirlar:
            return "Bu kategoriyle en az 3 ilanda birlikte görülen başka kategori yok."
        return (f"En yakın adayda {max(r[2] for r in satirlar)} ortak ilan ve {max(_skor(yontem, r, a) for r in satirlar):.2f} "
                "benzerlik var. Seçili eşikleri birlikte geçen aday yok.")
    if not satirlar:
        return ("Bu kategori eğitim döneminde hiç görülmedi." if yontem == "ease"
                else "Açıklaması bu kategoriye benzeyen başka kategori yok.")
    if yontem == "ease" and max(r[1] for r in satirlar) >= a["min_ease"]:
        return f"En çok {max(r[2] for r in satirlar)} ortak ilanı olan aday var. Skor ve ortak ilan eşiklerini birlikte geçen yok."
    return f"En yüksek skor {max(r[1] for r in satirlar):.3f}. Seçili eşiğin altında kalıyor."


def benzer_kurumlar(cift: pd.DataFrame, sepet: list[str], min_ortak: int, n: int = 50) -> pd.DataFrame:
    """Kullanıcı tabanlı İF: sepete 0/1 kosinüsle en çok benzeyen n kurum. cift: kurum, cpv."""
    boy = cift.groupby("kurum").size()
    ortak = cift[cift["cpv"].isin(sepet)].groupby("kurum").size()
    ortak = ortak[ortak >= min_ortak]
    kategori = boy.reindex(ortak.index)
    k = pd.DataFrame({"benzerlik": ortak / (len(sepet) * kategori) ** 0.5, "ortak": ortak, "kategori": kategori})
    return k.sort_values(["benzerlik", "ortak"], ascending=False, kind="stable").head(n)


def komsudan_oner(cift: pd.DataFrame, komsu: pd.DataFrame, sepet: list[str], k: int, min_komsu: int = 3) -> list[dict]:
    """Komşuların aldığı kategoriler, komşu benzerliğiyle ağırlıklı oranla sıralanır."""
    c = cift[cift["kurum"].isin(komsu.index) & ~cift["cpv"].isin(sepet)]
    g = c.assign(b=c["kurum"].map(komsu["benzerlik"])).groupby("cpv")["b"].agg(["sum", "size"]).reset_index()
    g = g[g["size"] >= min_komsu].sort_values(["sum", "size", "cpv"], ascending=[False, False, True])
    secilen: list[dict] = []
    for cpv, toplam, adet in g.itertuples(index=False):
        if any(iliskili(cpv, x) for x in (*sepet, *(s["cpv"] for s in secilen))):
            continue
        secilen.append({"cpv": cpv, "skor": toplam / komsu["benzerlik"].sum(), "ortak": int(adet)})
        if len(secilen) >= k:
            break
    return secilen


def olculer(tablo: dict, a: dict, ilan: dict, n_ilan: int, tohum: str, cpv: str) -> dict:
    """Bir (seçilen, önerilen) ikilisinin bütün ölçüleri. Birlikte görülme sayısı saklı değilse None kalır."""
    bul = lambda satirlar: next((r for r in satirlar if r[0] == cpv), None)
    ea, cf, ic = bul(_satirlar(tablo, "ease", tohum, a)), bul(tablo["cf"].get(tohum, [])), bul(_satirlar(tablo, "icerik", tohum, a))
    ortak = int(cf[2]) if cf else int(ea[2]) if ea else None
    na, nb = ilan.get(tohum, 0), ilan.get(cpv, 0)
    d = {"ortak": ortak, "ilan_a": na, "ilan_b": nb, "destek": None, "guven": None, "lift": None, "kosinus": None, "jaccard": None,
         "tfidf": ic[1] if ic else None, "ease": ea[1] if ea else None}
    if ortak is not None and na and nb:
        d |= {"destek": ortak / n_ilan, "guven": ortak / na, "lift": ortak * n_ilan / (na * nb),
              "kosinus": ortak / (na * nb) ** 0.5, "jaccard": ortak / (na + nb - ortak)}
    return d
